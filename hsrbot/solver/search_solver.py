# -*- coding: utf-8 -*-
"""Stage 3 exact search (DFS + memo on canonical state hash) and independent brute-force cross-check.

Only legal actions from ActionGenerator are tried; all state transitions go through BattleSimulator.
"""
from __future__ import annotations
import time
from dataclasses import dataclass
from .battle_sim import BattleSimulator, ActionRejected
from .action_generator import ActionGenerator
from .schema import SolverResult, SearchInfo, finalize_status, ObjectiveSpec


class BudgetExceeded(RuntimeError):
    pass


def state_score(sim):
    return float(sim._damage_cumulative)


def value_tuple(sim):
    """Lexicographic tie-break: total damage -> earlier final AV -> higher remaining SP."""
    return (round(float(sim._damage_cumulative), 6), -round(float(sim.state.now_av), 6), round(float(sim.state.skill_points), 6))


def _has_possible_proc(sim):
    for u in sim.state.units:
        cfg = sim.unit_configs.get(u.unit_id)
        eid = int(cfg.eidolon or 0) if cfg else 0
        for passive in sim._all_passives(u):
            if int(passive.get("eidolon_min") or 0) > eid:
                continue
            for op in passive.get("effects") or []:
                if op.get("op") == "proc":
                    return True
    return False


class ExactSearch:
    def __init__(self, sim, window, max_nodes=100000, time_limit_ms=10000):
        self.root = sim
        sim.search_mode = True
        self.window = float(window)
        self.max_nodes = int(max_nodes)
        self.deadline = time.monotonic() + max(0.001, float(time_limit_ms) / 1000.0)
        self.memo = {}
        self.cache_hits = 0
        self.nodes_expanded = 0
        self.nodes_generated = 0
        self.candidate_total = 0
        self.actions_rejected = 0
        self.nodes_by_depth = {}
        self.timing = {"clone_ms": 0.0, "execute_ms": 0.0, "hash_ms": 0.0, "candidate_ms": 0.0}
        self.unmodeled = set(sim.unmodeled_effects)
        self.stop_reason = "complete"
        self.budget_exceeded = False

    def _tick(self):
        if self.nodes_generated >= self.max_nodes or time.monotonic() > self.deadline:
            self.budget_exceeded = True
            raise BudgetExceeded()

    def profile(self):
        return {"nodes_by_depth": {str(k): v for k, v in sorted(self.nodes_by_depth.items())}, "candidate_total": self.candidate_total,
                "actions_rejected": self.actions_rejected, "cache_hits": self.cache_hits,
                "average_branch_factor": (self.candidate_total / self.nodes_expanded) if self.nodes_expanded else 0.0,
                "timing_ms": dict(self.timing)}

    def value(self, sim, depth=0):
        _th = time.perf_counter()
        key = (sim.state.state_hash(), round(float(sim._damage_cumulative), 6))
        self.timing["hash_ms"] += (time.perf_counter() - _th) * 1000.0
        if key in self.memo:
            self.cache_hits += 1
            return self.memo[key]
        self.nodes_expanded += 1
        self.nodes_by_depth[depth] = self.nodes_by_depth.get(depth, 0) + 1
        best_value = value_tuple(sim)
        best_path = ()
        had_child = False
        _tc = time.perf_counter()
        _cands = ActionGenerator.candidates(sim)
        self.timing["candidate_ms"] += (time.perf_counter() - _tc) * 1000.0
        for act in _cands:
            self.candidate_total += 1
            _t0 = time.perf_counter()
            child = sim.clone()
            _t1 = time.perf_counter()
            self.timing["clone_ms"] += (_t1 - _t0) * 1000.0
            try:
                child.execute_action(act)
            except ActionRejected:
                self.timing["execute_ms"] += (time.perf_counter() - _t1) * 1000.0
                self.actions_rejected += 1
                continue
            self.timing["execute_ms"] += (time.perf_counter() - _t1) * 1000.0
            if child.state.now_av > self.window + 1e-9:
                continue
            self._tick()
            self.nodes_generated += 1
            had_child = True
            self.unmodeled.update(child.unmodeled_effects)
            future_score, future_path = self.value(child, depth + 1)
            if future_score > best_value:
                best_value = future_score
                best_path = (act,) + future_path
        if not had_child:
            best_value = value_tuple(sim)
            best_path = ()
        self.memo[key] = (best_value, best_path)
        return self.memo[key]

    def run(self):
        try:
            score, path = self.value(self.root)
        except BudgetExceeded:
            self.stop_reason = "budget_exhausted"
            return None, (), self.budget_exceeded
        return score, path, self.budget_exceeded


def brute_force(sim, window, max_nodes=200000):
    """Independent exhaustive DFS without memoization or pruning (same legal transitions)."""
    state = {"nodes": 0, "unmodeled": set(sim.unmodeled_effects)}
    def rec(s):
        state["nodes"] += 1
        if state["nodes"] > max_nodes:
            raise BudgetExceeded()
        best_value = value_tuple(s)
        best_path = ()
        for act in ActionGenerator.candidates(s):
            child = s.clone()
            try:
                child.execute_action(act)
            except ActionRejected:
                continue
            if child.state.now_av > window + 1e-9:
                continue
            state["unmodeled"].update(child.unmodeled_effects)
            score, path = rec(child)
            if score > best_value:
                best_value = score
                best_path = (act,) + path
        return best_value, best_path
    score, path = rec(sim)
    return score, path, state["nodes"], state["unmodeled"]


def solve_exact(request, store, *, max_nodes=100000, time_limit_ms=10000) -> SolverResult:
    start = time.monotonic()
    sim = BattleSimulator.from_request(request, store)
    window = request.objective.av_window
    if window is None:
        result = SolverResult(status="insufficient_info", objective={"type": request.objective.type, "av_window": None})
        return finalize_status(result)
    searcher = ExactSearch(sim, window, max_nodes=max_nodes, time_limit_ms=time_limit_ms)
    score, path, budget = searcher.run()
    elapsed = (time.monotonic() - start) * 1000.0
    proc_possible = _has_possible_proc(sim)
    if score is None:
        # best-so-far not retained in this conservative implementation: report budget_exhausted, not optimal.
        result = SolverResult(status="budget_exhausted", search=SearchInfo(mode="exact", proven_optimal=False, nodes_expanded=searcher.nodes_expanded, nodes_generated=searcher.nodes_generated, cache_hits=searcher.cache_hits, elapsed_ms=elapsed, max_nodes=max_nodes, stop_reason="budget_exhausted", pruning_stats=searcher.profile()), objective={"type": request.objective.type, "av_window": window})
        result.unmodeled_for_request = sorted(searcher.unmodeled)
        return finalize_status(result)
    replay = BattleSimulator.from_request(request, store)
    for act in path:
        replay.execute_action(act)
    unmodeled = sorted(searcher.unmodeled)
    if proc_possible:
        status = "approx"
    elif unmodeled:
        status = "insufficient_info"
    else:
        status = "optimal"
    result = SolverResult(
        status=status,
        search=SearchInfo(mode="exact", proven_optimal=(not budget and not proc_possible), nodes_expanded=searcher.nodes_expanded,
                          nodes_generated=searcher.nodes_generated, cache_hits=searcher.cache_hits, elapsed_ms=elapsed, max_nodes=max_nodes, stop_reason="complete", pruning_stats=searcher.profile()),
        objective={"type": request.objective.type, "av_window": window, "total_damage": score[0], "final_av": -score[1], "remaining_sp": score[2], "tie_breakers": ["total_damage", "earlier_av", "higher_end_sp"], "damage_cumulative": replay._damage_cumulative},
        timeline=list(replay.timeline), unmodeled_for_request=unmodeled,
    )
    result.assumptions = list(request.assumptions) if hasattr(request, "assumptions") and request.assumptions else list(result.assumptions)
    return finalize_status(result)
