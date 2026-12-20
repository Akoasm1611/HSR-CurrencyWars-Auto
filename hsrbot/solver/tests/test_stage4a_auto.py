# -*- coding: utf-8 -*-
import copy
import unittest
from hsrbot.solver.data_loader import DataStore
from hsrbot.solver.slice_config import load_slice, build_request
from hsrbot.solver.auto_baseline import run_auto_baseline, diff_points, AUTO_POLICY_VERSION
from hsrbot.solver.search_solver import solve_exact
from hsrbot.solver.battle_sim import BattleSimulator, SimAction

class AutoBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store=DataStore()
        cfg=copy.deepcopy(load_slice()); cfg["characters"]=[cfg["characters"][0]]; cfg["initial_state"]["energy"]={"1003":120.0}
        cls.req,_=build_request(cfg,cls.store,av_window=260.0)
    def test_auto_baseline_reproducible_replayable_and_diff_explainable(self):
        a=run_auto_baseline(self.req,self.store); b=run_auto_baseline(self.req,self.store)
        self.assertEqual(a["status"],"auto_baseline"); self.assertEqual(a["policy_version"],AUTO_POLICY_VERSION)
        self.assertEqual(a["total_damage"],b["total_damage"]); self.assertEqual(a["final_state_hash"],b["final_state_hash"])
        self.assertEqual([(x.actor_id,x.action_type,x.target_ids) for x in a["timeline"]],[(x.actor_id,x.action_type,x.target_ids) for x in b["timeline"]])
        self.assertTrue(a["decisions"]); self.assertTrue(all("reason" in d and d["reason"] for d in a["decisions"]))
        # replay same fixed policy timeline
        sim=BattleSimulator.from_request(self.req,self.store)
        for rec in a["timeline"]:
            sim.execute_action(SimAction(rec.actor_id,rec.action_type,tuple(rec.target_ids)))
        self.assertEqual(sim.state.state_hash(),a["final_state_hash"])
        self.assertAlmostEqual(sim._damage_cumulative,a["total_damage"])
        r=solve_exact(self.req,self.store,max_nodes=100000,time_limit_ms=5000)
        self.assertEqual(r.status,"optimal")
        diffs=diff_points(a,r)
        self.assertGreaterEqual(len(diffs),3)
        required={"step","av","actor","auto_action","solver_action","state_before_hash","damage_delta","damage_delta_auto","damage_delta_solver","category","reason"}
        for d in diffs:
            self.assertTrue(required.issubset(d))
            self.assertIn(d["category"],{"buff 覆盖","SP 分配","终结技时机","行动次数"})
        self.assertLess(a["total_damage"],r.objective["total_damage"])  # baseline is not falsely claimed optimal

if __name__=="__main__": unittest.main()
