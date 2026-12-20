# -*- coding: utf-8 -*-
import copy
import unittest
from hsrbot.solver.data_loader import DataStore
from hsrbot.solver.slice_config import load_slice, build_request
from hsrbot.solver.search_solver import solve_exact, brute_force
from hsrbot.solver.battle_sim import BattleSimulator, SimAction
from hsrbot.solver.action_generator import ActionGenerator


class Stage3ExactSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = DataStore()

    def _small_cfg(self, window=260.0):
        cfg = copy.deepcopy(load_slice())
        cfg["characters"] = [cfg["characters"][0]]  # Himeko only for a fast exact/brute proof
        cfg["initial_state"]["energy"] = {"1003": 120.0}
        return cfg

    def test_exact_search_matches_independent_brute_force_on_slice(self):
        cfg = self._small_cfg()
        req, missing = build_request(cfg, self.store, av_window=260.0)
        self.assertEqual(missing, [])
        sim = BattleSimulator.from_request(req, self.store)
        self.assertTrue(len(ActionGenerator.candidates(sim)) >= 2)
        result = solve_exact(req, self.store, max_nodes=100000, time_limit_ms=8000)
        self.assertEqual(result.status, "optimal")
        self.assertTrue(result.search.proven_optimal)
        self.assertEqual(result.search.mode, "exact")
        self.assertEqual(result.unmodeled_for_request, [])
        self.assertGreater(result.objective["total_damage"], 0.0)
        self.assertGreater(len(result.timeline), 1)
        self.assertGreater(result.search.nodes_generated, 10)
        brute_score, brute_path, brute_nodes, brute_unmodeled = brute_force(BattleSimulator.from_request(req, self.store), 260.0, max_nodes=300000)
        self.assertAlmostEqual(brute_score[0], result.objective["total_damage"], places=6)
        self.assertAlmostEqual(-brute_score[1], result.objective["final_av"], places=6)
        self.assertAlmostEqual(brute_score[2], result.objective["remaining_sp"], places=6)
        self.assertEqual(brute_unmodeled, set())
        self.assertGreater(brute_nodes, 0)
        # replay timeline reproduces cumulative damage and state hash
        replay = BattleSimulator.from_request(req, self.store)
        for rec in result.timeline:
            replay.execute_action(SimAction(rec.actor_id, rec.action_type, tuple(rec.target_ids)))
        self.assertEqual(replay.state.state_hash(), result.timeline[-1].state_after_hash)
        self.assertAlmostEqual(replay._damage_cumulative, result.objective["total_damage"], places=6)

    def test_finalize_gate_blocks_optimal_with_request_unmodeled_but_not_capability_gaps(self):
        cfg = self._small_cfg()
        req, _ = build_request(cfg, self.store, av_window=120.0)
        result = solve_exact(req, self.store, max_nodes=30000, time_limit_ms=3000)
        self.assertEqual(result.status, "optimal")
        self.assertTrue(result.capability_gaps)
        self.assertEqual(result.unmodeled_for_request, [])
        result.unmodeled_for_request = ["actually triggered unmodeled"]
        from hsrbot.solver.schema import finalize_status
        self.assertNotEqual(finalize_status(result).status, "optimal")


    def test_proc_configuration_search_is_approx_and_proc_sequences_not_merged(self):
        from hsrbot.solver.schema import RandomSpec, finalize_status
        from hsrbot.solver.tests.test_effects_integration import account, build
        from hsrbot.solver.battle_sim import SimAction
        # search-level: enabling Bronya E1 makes the slice probabilistic -> approx, never optimal
        cfg = copy.deepcopy(load_slice())
        bronya = copy.deepcopy(next(c for c in cfg["characters"] if c["id"] == "1101"))
        bronya["eidolon"] = 1
        cfg["characters"] = [bronya]
        cfg["initial_state"]["energy"] = {"1101": 0}
        cfg["random"] = {"crit_model": "expected", "seed": 7}
        req, missing = build_request(cfg, self.store, av_window=150.0)
        self.assertEqual(missing, [])
        result = solve_exact(req, self.store, max_nodes=30000, time_limit_ms=5000)
        self.assertEqual(result.status, "approx")
        self.assertFalse(result.search.proven_optimal)
        # different proc outcomes must create different canonical states (proc_history participates in hash)
        hashes = set()
        for seed in range(1, 60):
            sim = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed))
            rec = sim.execute_action(SimAction("1101", "skill", ("1003",)))
            proc = next((e for e in rec.effect_log if e.get("op") == "proc"), None)
            if proc:
                hashes.add((bool(proc["success"]), sim.state.state_hash()))
            if len({h[0] for h in hashes}) == 2:
                break
        self.assertEqual(len({h[0] for h in hashes}), 2)
        self.assertEqual(len({h[1] for h in hashes}), 2, "success/failure proc sequences must not merge to same state hash")


if __name__ == "__main__":
    unittest.main()
