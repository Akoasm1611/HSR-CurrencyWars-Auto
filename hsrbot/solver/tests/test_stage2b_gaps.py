# -*- coding: utf-8 -*-
import unittest

from hsrbot.solver.battle_sim import SimAction
from hsrbot.solver.data_loader import DataStore
from hsrbot.solver.schema import RandomSpec
from hsrbot.solver.state import EnemyState
from hsrbot.solver.tests.test_effects_integration import account, build


def extra_enemy(eid, hp=100000.0):
    return EnemyState(enemy_id=eid, name="测试敌", hp=hp, max_hp=100000.0, defense=1000.0, level=80,
                      resistances={"fire": 0.0, "lightning": 0.0, "wind": 0.0, "physical": 0.0}, weakness=[],
                      toughness=120.0, toughness_max=120.0, speed=100.0)


def advance_to_unit(sim, uid, limit=20):
    for _ in range(limit):
        nxt = sim.next_actor()
        if nxt.actor_type == "unit" and nxt.actor_id == uid:
            return
        if nxt.actor_type == "enemy":
            sim.execute_action(SimAction(nxt.actor_id, "enemy_action"))
        else:
            sim.execute_action(SimAction(nxt.actor_id, "wait"))
    raise AssertionError(f"could not advance to {uid}")


class Stage2bGapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = DataStore()

    def test_pending_multi_source_consumed_but_ultimate_insert_does_not_consume(self):
        sim = build(self.store, [account(self.store, "1003", speed=200.0)], energy={"1003": 120.0})
        sim.state.global_resources["pending_next_ally"] = {
            "A": {"source": "A", "bonus": 0.3}, "B": {"source": "B", "bonus": 0.2},
        }
        ru = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        self.assertEqual(set(sim.state.global_resources["pending_next_ally"]), {"A", "B"},
                         "ultimate insertion must not consume pending next-ally")
        sim.state.global_resources.pop("proc_placeholder", None)
        # Himeko acts normally next at 50 AV; both pending instances must be consumed without clobbering.
        r = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        consumed = [e for e in r.effect_log if e.get("op") == "pending_next_ally_consumed"]
        self.assertEqual({e["source"] for e in consumed}, {"A", "B"})
        self.assertNotIn("pending_next_ally", sim.state.global_resources)
        self.assertEqual({e["bonus"] for e in consumed}, {0.3, 0.2})

    def test_proc_history_keeps_only_successful_state_affecting_proc(self):
        outcomes = {}
        for seed in range(1, 80):
            sim = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)],
                        random_spec=RandomSpec(crit_model="expected", seed=seed))
            r = sim.execute_action(SimAction("1101", "skill", ("1003",)))
            proc = next(e for e in r.effect_log if e.get("op") == "proc")
            outcomes.setdefault(bool(proc["success"]), (seed, sim, proc))
            if len(outcomes) == 2:
                break
        self.assertEqual(set(outcomes), {True, False})
        success_seed, sim_ok, proc_ok = outcomes[True]
        fail_seed, sim_bad, proc_bad = outcomes[False]
        self.assertEqual(len(sim_ok.state.global_resources.get("proc_history", [])), 1)
        self.assertEqual(sim_bad.state.global_resources.get("proc_history", []), [])
        self.assertIn("roll", proc_bad)
        self.assertIn("roll", proc_ok)
        # failures must not create a hash split merely due to roll; state should equal a re-run with another failed seed if outcomes same
        # (skip if cooldown/SP differ; key assertion above covers normalization)
        self.assertTrue(proc_ok["success"])

    def test_tingyun_e2_same_turn_second_kill_blocked_and_next_turn_reset(self):
        sim = build(self.store, [account(self.store, "1202", speed=200.0, eidolon=2), account(self.store, "1003", speed=100.0)])
        sim.execute_action(SimAction("1202", "skill", ("1003",)))
        advance_to_unit(sim, "1003")
        sim.state.enemies[0].hp = 1.0
        r1 = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        self.assertFalse(sim.state.enemies[0].alive)
        self.assertTrue(any(e.get("op") == "energy_restore" and e.get("target_id") == "1003" and abs(e.get("amount", 0) - 5.0) < 1e-9 for e in r1.effect_log))
        count_key = "trigger:1202:120202:e2"
        self.assertIn(count_key, sim.state.units[0].resources)
        sim.state.enemies.append(extra_enemy("e2", hp=1.0))
        sim.state.units[1].energy = 120.0
        r2 = sim.execute_action(SimAction("1003", "ultimate", ("e2",)))
        self.assertFalse(sim.state.enemies[1].alive)
        self.assertTrue(any(e.get("op") == "trigger_limit_skipped" and e.get("passive_id") == "120202:e2" for e in r2.effect_log))
        # Ult itself gives 5 base + 5 own-kill energy = 10; E2 must not add another energy_restore record.
        self.assertFalse(any(e.get("op") == "energy_restore" and e.get("target_id") == "1003" for e in r2.effect_log))
        self.assertAlmostEqual(r2.energy_after["1003"], 10.0, places=5)
        # Next Tingyun normal turns reset her trigger counters; after reset a later Himeko kill grants again.
        advance_to_unit(sim, "1202"); sim.execute_action(SimAction("1202", "wait"))
        advance_to_unit(sim, "1202"); sim.execute_action(SimAction("1202", "wait"))
        advance_to_unit(sim, "1003")
        sim.state.enemies.append(extra_enemy("e3", hp=1.0))
        before = r2.energy_after["1003"]
        r3 = sim.execute_action(SimAction("1003", "basic", ("e3",)))
        self.assertTrue(any(e.get("op") == "energy_restore" and e.get("target_id") == "1003" and abs(e.get("amount", 0) - 5.0) < 1e-9 for e in r3.effect_log))
        self.assertAlmostEqual(r3.energy_after["1003"], before + 20.0 + 5.0, places=5)

    def test_himeko_lightcone_aoe_mid_kill_reduces_later_hit_attack(self):
        sim = build(self.store, [account(self.store, "1003", speed=200.0, light_cone={"name": "银河铁道之夜", "rank": 1, "level": 80})], energy={"1003": 120.0})
        sim.state.enemies[0].hp = 1.0
        sim.state.enemies.append(extra_enemy("e2"))
        r = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        dmg = [e for e in r.effect_log if e.get("op") == "damage"]
        self.assertEqual(len(dmg), 2)
        self.assertEqual(dmg[0]["target_id"], "training_v1")
        self.assertFalse(sim.state.enemies[0].alive)
        self.assertAlmostEqual(dmg[0]["packet"]["attack_stat_value"] / dmg[1]["packet"]["attack_stat_value"], 1.6 / 1.3, places=5)


    def test_window_end_clears_pending_and_followup_flush_does_not_consume(self):
        sim = build(self.store, [account(self.store, "1003", speed=200.0)])
        sim.state.global_resources["pending_next_ally"] = {"A": {"source": "A", "bonus": 0.3}}
        sim._flush_pending_followups()  # no pending triggered follow-up; must not touch next-ally pending
        self.assertIn("pending_next_ally", sim.state.global_resources)
        sim.end_window()
        self.assertNotIn("pending_next_ally", sim.state.global_resources)


    def test_proc_cooldown_one_turn_and_sp_cap(self):
        # find a deterministic success seed for Bronya E1
        seed = None
        for sd in range(1, 80):
            sim = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=sd))
            r = sim.execute_action(SimAction("1101", "skill", ("1003",)))
            p = next((e for e in r.effect_log if e.get("op") == "proc"), None)
            if p and p["success"]:
                seed = sd; break
        self.assertIsNotNone(seed)
        sim = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed))
        r1 = sim.execute_action(SimAction("1101", "skill", ("1003",)))
        self.assertTrue(any(e.get("op") == "sp_restore" for e in r1.effect_log))
        self.assertGreater(sim.state.units[0].cooldowns.get("bronya_e1", 0.0), 0.0)
        advance_to_unit(sim, "1101")
        r2 = sim.execute_action(SimAction("1101", "skill", ("1003",)))
        self.assertTrue(any(e.get("op") == "cooldown_skipped" and e.get("cooldown_id") == "bronya_e1" for e in r2.effect_log))
        self.assertFalse(any(e.get("op") == "proc" for e in r2.effect_log))
        # after the cooldown turn, next Bronya turn can roll proc again (1 turn cooldown = skipped only one next turn)
        advance_to_unit(sim, "1101")
        r_resume = sim.execute_action(SimAction("1101", "skill", ("1003",)))
        self.assertFalse(any(e.get("op") == "cooldown_skipped" for e in r_resume.effect_log))
        self.assertTrue(any(e.get("op") == "proc" for e in r_resume.effect_log))
        # SP cap: skill cost then proc refund must clamp to max, not exceed
        sim2 = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed), skill_points=5.0)
        r3 = sim2.execute_action(SimAction("1101", "skill", ("1003",)))
        self.assertTrue(any(e.get("op") == "sp_restore" and e.get("amount") == 1.0 for e in r3.effect_log))
        self.assertAlmostEqual(sim2.state.skill_points, 5.0, places=6)
        self.assertLessEqual(sim2.state.skill_points, sim2.state.skill_points_max)
        # genuine full-SP trigger: SP already 5, proc fires generic sp_restore; must clamp, log 0 actual gain,
        # consume cooldown/proc history, and not raise.
        sim3 = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed))
        sim3.state.skill_points = 5.0
        before_hist = len(sim3.state.global_resources.get("proc_history", []))
        out = sim3._run_trigger_passives("after_skill_self", sim3.state.units[0])
        self.assertTrue(any(e.get("op") == "proc" and e.get("success") for e in out["log"]))
        self.assertTrue(any(e.get("op") == "sp_restore" and e.get("amount") == 0.0 for e in out["log"]))
        self.assertAlmostEqual(sim3.state.skill_points, 5.0, places=6)
        self.assertGreater(sim3.state.units[0].cooldowns.get("bronya_e1", 0.0), 0.0)
        self.assertEqual(len(sim3.state.global_resources.get("proc_history", [])), before_hist + 1)


if __name__ == "__main__":
    unittest.main()
