# -*- coding: utf-8 -*-
import copy, unittest
from hsrbot.solver.data_loader import DataStore
from hsrbot.solver.slice_config import load_slice, build_request
from hsrbot.solver.beam_solver import beam_search
from hsrbot.solver.search_solver import solve_exact
from hsrbot.solver.battle_sim import BattleSimulator, SimAction

class BeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.store=DataStore()
    def test_beam64_four_char_slice_within_5s_is_approx_and_replayable(self):
        req, missing = build_request(load_slice(), self.store, av_window=260.0)
        self.assertEqual(missing, [])
        r = beam_search(req, self.store, beam_width=64, max_depth=80, time_limit_ms=10000)
        self.assertEqual(r.status, "approx"); self.assertFalse(r.search.proven_optimal); self.assertEqual(r.search.mode, "approx")
        self.assertEqual(r.search.beam_width, 64)
        self.assertGreater(r.search.nodes_generated, 0); self.assertLess(r.search.elapsed_ms, 5000.0)
        self.assertEqual(r.unmodeled_for_request, [])
        self.assertGreater(r.objective["total_damage"], 0.0); self.assertTrue(r.timeline)
        replay = BattleSimulator.from_request(req, self.store)
        for rec in r.timeline:
            replay.execute_action(SimAction(rec.actor_id, rec.action_type, tuple(rec.target_ids)))
        self.assertEqual(replay.state.state_hash(), r.timeline[-1].state_after_hash)
        self.assertAlmostEqual(replay._damage_cumulative, r.objective["total_damage"], places=6)
    def test_beam_never_exceeds_exact_on_small_single_char_slice(self):
        cfg=copy.deepcopy(load_slice()); cfg["characters"]=[cfg["characters"][0]]; cfg["initial_state"]["energy"]={"1003":120.0}
        req,_=build_request(cfg,self.store,av_window=260.0)
        exact=solve_exact(req,self.store,max_nodes=100000,time_limit_ms=5000)
        self.assertEqual(exact.status,"optimal")
        beam=beam_search(req,self.store,beam_width=8,max_depth=40,time_limit_ms=3000)
        self.assertEqual(beam.status,"approx"); self.assertFalse(beam.search.proven_optimal)
        self.assertLessEqual(beam.objective["total_damage"], exact.objective["total_damage"]+1e-6)

if __name__=="__main__": unittest.main()
