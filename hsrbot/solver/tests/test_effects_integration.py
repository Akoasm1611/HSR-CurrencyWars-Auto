# -*- coding: utf-8 -*-
import copy
import unittest

from hsrbot.solver.battle_sim import BattleSimulator, SimAction
from hsrbot.solver.data_loader import DataStore, request_from_account
from hsrbot.solver.schema import InitialState, ObjectiveSpec, RandomSpec
from hsrbot.solver.state import EnemyState, StatusState


def account(store, cid, *, speed=200.0, light_cone=None, relic_sets=None, crit_rate="50.0%", crit_damage="100.0%", eidolon=0):
    c = store.get_character(cid)
    skills = [{"type": "普攻", "level": 6}, {"type": "战技", "level": 10}, {"type": "终结技", "level": 10}, {"type": "天赋", "level": 10}]
    return {
        "id": cid, "name": c["name"], "level": 80, "rank": eidolon, "path": c["path"], "element": c["element"], "skills": skills,
        "stats": [
            {"name": "生命值", "display": "3000"}, {"name": "攻击力", "display": "2000"},
            {"name": "速度", "display": str(speed)}, {"name": "暴击率", "display": crit_rate},
            {"name": "暴击伤害", "display": crit_damage}, {"name": "能量恢复效率", "display": "100.0%"},
        ],
        "light_cone": light_cone or None, "relic_sets": relic_sets or [],
    }


def build(store, accounts, *, energy=None, skill_points=3.0, random_spec=None):
    profile = {"characters": accounts}
    req, missing = request_from_account(profile, list(range(len(accounts))), store, objective=ObjectiveSpec(av_window=150.0),
                                        initial_state=InitialState(skill_points=skill_points, energy=energy or {}),
                                        random=random_spec or RandomSpec())
    assert not missing, [(m.path, m.reason) for m in missing]
    return BattleSimulator.from_request(req, store)


class EffectInterpreterIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = DataStore()

    def test_himeko_basic_skill_ultimate_damage_and_cumulative_action_record(self):
        acct = account(self.store, "1003", speed=200.0, light_cone={"name": "银河铁道之夜", "rank": 1, "level": 80},
                       relic_sets=[{"name": "毁烬焚骨的大公", "count": 4}, {"name": "停转的萨尔索图", "count": 2}])
        sim = build(self.store, [acct])
        u = sim.state.units[0]
        hp0 = sim.state.enemies[0].hp
        hash0 = sim.state.state_hash()
        r_basic = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        self.assertGreater(r_basic.damage_delta, 0.0)
        self.assertAlmostEqual(r_basic.damage_delta, r_basic.damage_cumulative)
        self.assertGreater(len(r_basic.effect_log), 0)
        damage_events = [e for e in r_basic.effect_log if e.get("op") == "damage"]
        self.assertEqual(len(damage_events), 1)
        self.assertGreater(damage_events[0]["damage"], 0.0)
        self.assertLess(sim.state.enemies[0].hp, hp0)
        self.assertNotEqual(hash0, sim.state.state_hash(), "damage event must change state hash")
        self.assertEqual(r_basic.state_after_hash, sim.state.state_hash())
        # give energy to test ultimate insertion at the current AV (does not advance queue)
        u.energy = 120.0
        av_before = sim.state.now_av
        r_ult = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        self.assertEqual(r_ult.action_type, "ultimate")
        self.assertEqual(r_ult.av, av_before)
        self.assertGreater(r_ult.damage_delta, 0.0)
        self.assertAlmostEqual(r_ult.damage_cumulative, r_basic.damage_delta + r_ult.damage_delta)
        self.assertEqual(r_ult.energy_before["1003"], 120.0)
        self.assertAlmostEqual(r_ult.energy_after["1003"], 5.0)
        self.assertGreaterEqual(len(r_ult.effect_log), 1)
        # next actor is still Himeko at AV 100 (speed 200), skill is executable with SP.
        sp_before = sim.state.skill_points
        r_skill = sim.execute_action(SimAction("1003", "skill", ("training_v1",)))
        self.assertEqual(r_skill.action_type, "skill")
        self.assertAlmostEqual(r_skill.damage_cumulative, r_ult.damage_cumulative + r_skill.damage_delta)
        self.assertEqual(sim.state.skill_points, sp_before - 1)
        self.assertGreater(r_skill.damage_delta, 0.0)
        self.assertEqual(sum(1 for e in r_skill.effect_log if e.get("op") == "damage"), 1)
        self.assertEqual(r_skill.state_before_hash, r_ult.state_after_hash)
        self.assertTrue(sim.timeline[-1].state_after)

    def test_four_milestone_characters_can_execute_basic_skill_ultimate(self):
        for cid in ("1003", "1202", "1101", "1105"):
            c = self.store.get_character(cid)
            for action_type in ("basic", "skill", "ultimate"):
                with self.subTest(character=c["name"], action=action_type):
                    main_acct = account(self.store, cid, speed=200.0)
                    accounts = [main_acct]
                    if cid == "1101":
                        # Bronya skill targets a selected ally; add slower Himeko as ally.
                        accounts.append(account(self.store, "1003", speed=100.0))
                    energy = {cid: float(c["max_energy"])} if action_type == "ultimate" else {}
                    sim = build(self.store, accounts, energy=energy)
                    if action_type == "basic":
                        targets = ("training_v1",)
                    elif action_type == "skill":
                        if cid == "1003":
                            targets = ("training_v1",)
                        elif cid == "1101":
                            targets = ("1003",)
                        else:
                            targets = (cid,)  # Tingyun/Natasha target self ally
                    else:  # ultimate
                        if cid == "1003":
                            targets = ("training_v1",)
                        elif cid == "1202":
                            targets = (cid,)  # energy restore/dmg buff target ally
                        else:
                            targets = ()
                    rec = sim.execute_action(SimAction(cid, action_type, targets))
                    self.assertEqual(rec.action_type, action_type)
                    self.assertGreaterEqual(len(rec.effect_log), 1, f"{action_type} produced no effect log")
                    self.assertTrue(any(e.get("op") in ("damage", "heal", "status_applied", "energy_restore", "action_advance") for e in rec.effect_log))
                    self.assertEqual(rec.av, sim.state.now_av)
                    if action_type == "basic":
                        self.assertGreater(rec.damage_delta, 0.0)
                    if cid == "1003" and action_type in ("skill", "ultimate"):
                        self.assertGreater(rec.damage_delta, 0.0)
                    if cid == "1101" and action_type == "skill":
                        # core action_advance on selected ally is logged and target AP > 0
                        self.assertTrue(any(e.get("op") == "action_advance" and e.get("target_id") == "1003" for e in rec.effect_log))
                        self.assertGreater(sim.state.units[1].action_points, 0.0)

    def test_dance_dance_dance_passive_chain_triggers_on_tingyun_ultimate(self):
        acct = account(self.store, "1202", speed=120.0, light_cone={"name": "舞！舞！舞！", "rank": 4, "level": 80})
        sim = build(self.store, [acct], energy={"1202": 130.0})
        rec = sim.execute_action(SimAction("1202", "ultimate", ("1202",)))
        self.assertEqual(rec.action_type, "ultimate")
        # DDD S4 = 22% action advance to all allies, from data light_cone_ranks params[3]
        advances = [e for e in rec.effect_log if e.get("op") == "action_advance"]
        self.assertEqual(len(advances), 1)
        self.assertEqual(advances[0]["target_id"], "1202")
        self.assertAlmostEqual(advances[0]["percent"], 0.22)
        self.assertAlmostEqual(sim.state.units[0].action_points, 2200.0)
        self.assertAlmostEqual(rec.damage_delta, 0.0)
        self.assertTrue(rec.state_after["units"][0]["statuses"], "Tingyun ult also applies its damage-bonus status")
        self.assertGreater(rec.energy_after["1202"], 0.0)
        self.assertAlmostEqual(rec.energy_after["1202"], 55.0)

    def test_natasha_skill_heals_and_heal_is_logged(self):
        acct = account(self.store, "1105", speed=120.0)
        sim = build(self.store, [acct])
        sim.state.units[0].hp = 100.0
        rec = sim.execute_action(SimAction("1105", "skill", ("1105",)))
        self.assertGreater(sim.state.units[0].hp, 100.0)
        self.assertTrue(any(e.get("op") == "heal" and e["healed"] > 0 for e in rec.effect_log))
        self.assertEqual(rec.damage_delta, 0.0)

    def test_multi_target_ultimate_applies_damage_to_all_enemies(self):
        acct = account(self.store, "1003", speed=200.0)
        sim = build(self.store, [acct], energy={"1003": 120.0})
        sim.state.enemies.append(EnemyState(enemy_id="e2", name="副目标", hp=100000.0, max_hp=100000.0, defense=1000.0, level=80,
                                            resistances={"fire": 0.0, "ice": 0.0}, weakness=["fire"], toughness=100.0, toughness_max=100.0, speed=100.0))
        rec = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        damages = [e for e in rec.effect_log if e.get("op") == "damage"]
        self.assertEqual({e["target_id"] for e in damages}, {"training_v1", "e2"})
        self.assertAlmostEqual(rec.damage_delta, sum(e["damage"] for e in damages))
        self.assertLess(sim.state.enemies[0].hp, sim.state.enemies[0].max_hp)
        self.assertLess(sim.state.enemies[1].hp, sim.state.enemies[1].max_hp)

    def test_unmodeled_effect_is_recorded_and_never_silently_applied(self):
        acct = account(self.store, "1003", speed=200.0)
        sim = build(self.store, [acct])
        sim.state.units[0].energy = 120.0
        # Append an unsupported op to the already-loaded skill data in this test instance only.
        skill = sim.unit_defs["1003"]["variant"]["skills"]["100303"]
        skill["effects"] = list(skill["effects"]) + [{"op": "shield", "target": "self", "amount": 100.0}]
        rec = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        self.assertTrue(any(e.get("status") == "unmodeled" and e.get("op") == "shield" for e in rec.effect_log))
        self.assertTrue(any("shield" in u for u in sim.unmodeled_effects))


if __name__ == "__main__":
    unittest.main()
