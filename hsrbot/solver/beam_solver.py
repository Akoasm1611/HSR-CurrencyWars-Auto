# -*- coding: utf-8 -*-
"""Stage 4b beam/approx search using the same BattleSimulator and value_tuple tie-break as exact."""
from __future__ import annotations
import time
from .battle_sim import BattleSimulator, ActionRejected
from .action_generator import ActionGenerator
from .search_solver import value_tuple, _has_possible_proc
from .schema import SolverResult, SearchInfo, finalize_status


def beam_search(request, store, *, beam_width=64, max_depth=80, time_limit_ms=10000, max_nodes=200000):
    start = time.monotonic(); deadline = start + time_limit_ms / 1000.0
    root = BattleSimulator.from_request(request, store); root.search_mode = True
    window = float(request.objective.av_window or 0.0)
    frontier = [(root, ())]
    best_value = value_tuple(root); best_path = ()
    nodes_generated = 0; nodes_expanded = 0; cache_hits = 0  # no memo cache in beam
    unmodeled = set(root.unmodeled_effects); proc_seen = False
    stop_reason = "completed_depth"; truncated = False
    for depth in range(max_depth):
        candidates = []
        for state, path in frontier:
            nodes_expanded += 1
            for act in ActionGenerator.candidates(state):
                if nodes_generated >= max_nodes or time.monotonic() >= deadline:
                    truncated = True; stop_reason = "budget_exhausted"; break
                child = state.clone()
                try:
                    child.execute_action(act)
                except ActionRejected:
                    continue
                if child.state.now_av > window + 1e-9:
                    continue
                nodes_generated += 1
                unmodeled.update(child.unmodeled_effects)
                if child.state.global_resources.get("proc_history"):
                    proc_seen = True
                v = value_tuple(child)
                if v > best_value:
                    best_value = v; best_path = path + (act,)
                candidates.append((v, child, path + (act,)))
            if truncated:
                break
        if truncated or not candidates:
            if not candidates and not truncated:
                stop_reason = "no_candidates_within_window"
            break
        candidates.sort(key=lambda x: x[0], reverse=True)
        frontier = [(c[1], c[2]) for c in candidates[:max(1, int(beam_width))]]
    elapsed = (time.monotonic() - start) * 1000.0
    # replay best path in normal mode to materialize full timeline/snapshots
    replay = BattleSimulator.from_request(request, store)
    for act in best_path:
        replay.execute_action(act)
    proc_possible = _has_possible_proc(BattleSimulator.from_request(request, store)) or proc_seen
    status = "approx"
    unmodeled_list = sorted(unmodeled)
    result = SolverResult(status=status, search=SearchInfo(
        mode="approx", proven_optimal=False, beam_width=int(beam_width), nodes_expanded=nodes_expanded,
        nodes_generated=nodes_generated, cache_hits=cache_hits, elapsed_ms=elapsed, max_nodes=max_nodes,
        stop_reason=stop_reason,
        pruning_stats={"frontier": len(frontier), "depth": depth + 1, "proc_possible": proc_possible, "truncated": truncated},
    ), objective={"type": request.objective.type, "av_window": window, "total_damage": best_value[0],
                  "final_av": -best_value[1], "remaining_sp": best_value[2], "tie_breakers": ["total_damage", "earlier_av", "higher_end_sp"],
                  "damage_cumulative": replay._damage_cumulative, "beam_width": int(beam_width)},
        timeline=list(replay.timeline), unmodeled_for_request=unmodeled_list)
    return finalize_status(result)
