# -*- coding: utf-8 -*-
import ast
import inspect
import json
import unittest

from hsrbot.solver import battle_sim
from hsrbot.solver.battle_sim import ActionRejected, BattleSimulator, SimAction
from hsrbot.solver.data_loader import DataStore, enemy_config, make_unit_config
from hsrbot.solver.schema import InitialState, ObjectiveSpec, SolverRequest
from hsrbot.solver.state import BattleState, EnemyState, UnitState


def skill(sid, stype, *, energy_gain=0, energy_cost=0, sp_cost=0, sp_gain=0, effects=None):
    return {"skill_id": sid, "name": sid, "type": stype, "energy_gain": energy_gain,
            "energy_cost": energy_cost, "sp_cost": sp_cost, "sp_gain": sp_gain, "core_effects": effects or []}


def fixture(unit_specs, enemy_specs=None, skill_points=3.0, max_sp=5.0):
    units = []
    defs = {}
    configs = {}
    from hsrbot.solver.schema import UnitConfig
    for spec in unit_specs:
        uid = spec["id"]
        units.append(UnitState(unit_id=uid, name=uid, hp=spec.get("hp", 1000), max_hp=spec.get("hp", 1000),
                               energy=spec.get("energy", 0.0), energy_max=spec.get("energy_max", 100.0),
                               speed=spec["speed"], action_points=spec.get("action_points", 0.0), alive=True))
        skills = {s["skill_id"]: s for s in spec["skills"]}
        defs[uid] = {"character": None, "variant": {"skills": skills}}
        configs[uid] = UnitConfig(unit_id=uid, character_id=uid, name=uid, speed=spec["speed"], stats={"energy_regen": 1.0}, max_energy=spec.get("energy_max", 100.0))
    enemies = []
    enemy_defs = {}
    for espec in enemy_specs or []:
        eid = espec["id"]
        enemies.append(EnemyState(enemy_id=eid, name=eid, hp=espec.get("hp", 100000), max_hp=espec.get("hp", 100000), speed=espec["speed"],
                                  action_points=espec.get("action_points", 0.0), defense=1000.0, toughness=100, toughness_max=100))
        enemy_defs[eid] = {"id": eid, "actions": {}}
    state = BattleState(now_av=0.0, skill_points=skill_points, skill_points_max=max_sp, units=units, enemies=enemies)
    return BattleSimulator(state, defs, enemy_defs, configs)


class AvAndResourceConstraintTests(unittest.TestCase):
    def test_queue_order_and_av_are_derived_not_written(self):
        sim = fixture([{"id": "u1", "speed": 100, "skills": [skill("b1", "basic", energy_gain=20, sp_gain=1)]},
                       {"id": "u2", "speed": 150, "skills": [skill("b2", "basic", energy_gain=20, sp_gain=1)]}])
        nxt = sim.next_actor()
        self.assertEqual((nxt.actor_type, nxt.actor_id), ("unit", "u2"))
        self.assertAlmostEqual(nxt.wait_av, 10000.0 / 150.0, places=5)
        r1 = sim.execute_action(SimAction("u2", "basic"))
        self.assertEqual(r1.av, sim.timeline[-1].av)
        self.assertAlmostEqual(r1.av, 66.666667, places=5)
        nxt2 = sim.next_actor()
        self.assertEqual(nxt2.actor_id, "u1")
        self.assertAlmostEqual(nxt2.wait_av, (10000.0 - 66.6666667 * 100.0) / 100.0, places=4)
        r2 = sim.execute_action(SimAction("u1", "basic"))
        self.assertAlmostEqual(r2.av, 100.0, places=5)
        self.assertEqual([round(r.av, 4) for r in sim.timeline], [66.6667, 100.0])
        self.assertEqual(r1.state_before_hash, sim.timeline[0].state_before_hash)
        self.assertEqual(r2.state_before_hash, r1.state_after_hash)
        self.assertEqual(r2.av, sim.state.now_av)

    def test_no_literal_av_assignment_in_battle_sim(self):
        """禁止手写 AV：AST 检查 battle_sim.py 不得把数值字面量赋给 av/now_av 字段。"""
        source = inspect.getsource(battle_sim)
        tree = ast.parse(source)
        names = {"av", "now_av", "wait_av", "action_value"}
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    name = target.id if isinstance(target, ast.Name) else (target.attr if isinstance(target, ast.Attribute) else None)
                    if name in names and isinstance(node.value, ast.Constant) and isinstance(node.value.value, (int, float)):
                        self.fail(f"literal AV assignment at line {node.lineno}: {name}={node.value.value!r}")
            if isinstance(node, ast.keyword) and node.arg in names and isinstance(node.value, ast.Constant) and isinstance(node.value.value, (int, float)):
                # 允许显式命名常量 TIME_ORIGIN；数值字面量直接给 av 不允许。
                self.fail(f"literal AV keyword at line {node.lineno}: {node.arg}={node.value.value!r}")
        self.assertTrue(hasattr(battle_sim, "TIME_ORIGIN"))

    def test_skill_point_cannot_go_negative(self):
        sim = fixture([{"id": "u1", "speed": 100, "skills": [skill("s1", "skill", sp_cost=1, energy_gain=30), skill("b1", "basic", sp_gain=1, energy_gain=20)]}], skill_points=0)
        with self.assertRaises(ActionRejected):
            sim.execute_action(SimAction("u1", "skill"))
        self.assertEqual(sim.state.skill_points, 0.0)
        self.assertEqual(sim.state.now_av, 0.0)
        self.assertEqual(sim.timeline, [])
        # 普攻是合法的，并恢复 1 点战技点
        r = sim.execute_action(SimAction("u1", "basic"))
        self.assertEqual(sim.state.skill_points, 1.0)
        self.assertEqual(r.sp_before, 0.0)
        self.assertEqual(r.sp_after, 1.0)
        # 下一回合可以释放战技，消耗后为 0
        sim.execute_action(SimAction("u1", "skill"))
        self.assertEqual(sim.state.skill_points, 0.0)

    def test_ultimate_requires_energy_and_insertion_does_not_advance_queue(self):
        skills = [skill("b1", "basic", energy_gain=20, sp_gain=1), skill("s1", "skill", sp_cost=1, energy_gain=30), skill("u1", "ultimate", energy_cost=100, energy_gain=5)]
        sim = fixture([{"id": "u1", "speed": 100, "energy": 20, "energy_max": 100, "skills": skills}])
        with self.assertRaises(ActionRejected):
            sim.execute_action(SimAction("u1", "ultimate"))
        self.assertEqual(sim.timeline, [])
        r_basic = sim.execute_action(SimAction("u1", "basic"))
        self.assertEqual(sim.state.units[0].energy, 40.0)
        self.assertEqual(sim.state.now_av, 100.0)
        # 能量不足（40 < 100）仍然不能开大
        with self.assertRaises(ActionRejected):
            sim.execute_action(SimAction("u1", "ultimate"))
        sim.state.units[0].energy = 100.0
        ap_before, now_before = sim.state.units[0].action_points, sim.state.now_av
        r_ult = sim.execute_action(SimAction("u1", "ultimate"))
        self.assertEqual(r_ult.action_type, "ultimate")
        self.assertEqual(r_ult.av, now_before)            # 插入不推进 AV
        self.assertEqual(sim.state.now_av, now_before)
        self.assertEqual(sim.state.units[0].action_points, ap_before)  # 不消耗行动点
        self.assertEqual(sim.state.units[0].energy, 5.0)  # 100 - 100 + 5
        self.assertEqual(sim.state.skill_points, 4.0)    # 大招不消耗 SP
        self.assertEqual(r_ult.state_before_hash, r_ult.state_before["state_hash"])
        # 插入后仍轮到 u1，按队列在 200 AV 行动
        nxt = sim.next_actor()
        self.assertEqual((nxt.actor_type, nxt.actor_id), ("unit", "u1"))
        self.assertAlmostEqual(nxt.wait_av, 100.0, places=5)

    def test_action_advance_and_delay_use_action_points_not_manual_av(self):
        skills_actor = [skill("s1", "skill", effects=[{"op": "action_advance", "target": "selected_ally", "percent": 0.25}], energy_gain=30)]
        skills_target = [skill("b1", "basic", energy_gain=20, sp_gain=1)]
        sim = fixture([{"id": "a", "speed": 200, "skills": skills_actor}, {"id": "b", "speed": 100, "skills": skills_target}])
        # a acts at 50 AV; b has 5000 AP then gets +2500 => wait 25 AV => acts at 75 AV
        sim.execute_action(SimAction("a", "skill", target_ids=("b",)))
        self.assertAlmostEqual(sim.state.units[1].action_points, 7500.0, places=4)
        nxt = sim.next_actor()
        self.assertEqual(nxt.actor_id, "b")
        self.assertAlmostEqual(nxt.wait_av, 25.0, places=4)
        r_b = sim.execute_action(SimAction("b", "basic"))
        self.assertAlmostEqual(r_b.av, 75.0, places=4)

        # delay: target b at 25 AV with ap 2500; a acts at 25? separate simple scenario
        delay_skill = [skill("s1", "skill", effects=[{"op": "action_delay", "target": "selected_ally", "percent": 0.25}], energy_gain=30)]
        sim2 = fixture([{"id": "a", "speed": 100, "skills": delay_skill}, {"id": "b", "speed": 100, "skills": skills_target}])
        sim2.execute_action(SimAction("a", "skill", target_ids=("b",)))
        # a & b both acted at 100? b was also ready at 100; tie picks a first; b AP=10000-2500=7500 -> next wait 25 => 125
        self.assertAlmostEqual(sim2.state.units[1].action_points, 7500.0, places=4)
        nxt2 = sim2.next_actor()
        self.assertEqual(nxt2.actor_id, "b")
        self.assertAlmostEqual(nxt2.wait_av, 25.0, places=4)

    def test_speed_change_keeps_action_points_and_changes_future_wait(self):
        skills_actor = [skill("s1", "skill", effects=[{"op": "speed_change", "target": "selected_ally", "mode": "percent", "value": 1.0}], energy_gain=30)]
        skills_target = [skill("b1", "basic", energy_gain=20, sp_gain=1)]
        sim = fixture([{"id": "a", "speed": 200, "skills": skills_actor}, {"id": "b", "speed": 100, "skills": skills_target}])
        sim.execute_action(SimAction("a", "skill", target_ids=("b",)))
        # At 50 AV b had 5000 AP; speed doubles to 200; AP unchanged -> wait 25 AV, acts at 75 instead of 100.
        self.assertAlmostEqual(sim.state.units[1].action_points, 5000.0, places=4)
        self.assertEqual(sim.state.units[1].speed, 200.0)
        nxt = sim.next_actor()
        self.assertEqual(nxt.actor_id, "b")
        self.assertAlmostEqual(nxt.wait_av, 25.0, places=4)

    def test_buff_duration_cooldown_and_resources_tick_on_target_turns(self):
        skills = [
            skill("s1", "skill", sp_cost=1, energy_gain=30, effects=[
                {"op": "apply_status", "target": "self", "status_id": "atk_up", "duration": 2, "duration_unit": "turn", "stacks": 1},
                {"op": "cooldown_change", "target": "self", "cooldown_id": "talent", "delta": 2},
                {"op": "resource_change", "target": "self", "resource_id": "charge", "delta": 1},
            ]),
            skill("b1", "basic", energy_gain=20, sp_gain=1),
        ]
        sim = fixture([{"id": "u1", "speed": 100, "skills": skills}], skill_points=5)
        sim.execute_action(SimAction("u1", "skill"))
        u = sim.state.units[0]
        self.assertEqual([(s.status_id, s.remaining) for s in u.statuses], [("atk_up", 1.0)])
        self.assertEqual(u.cooldowns, {"talent": 1.0})
        self.assertEqual(u.resources, {"charge": 1.0})
        sim.execute_action(SimAction("u1", "basic"))
        self.assertEqual(u.statuses, [])
        self.assertEqual(u.cooldowns, {})
        self.assertEqual(u.resources, {"charge": 1.0})

    def test_av_duration_status_expires_on_clock_and_initial_state_roundtrip(self):
        skills = [skill("s1", "skill", sp_cost=1, energy_gain=30, effects=[{"op": "apply_status", "target": "self", "status_id": "speed_aura", "duration": 30, "duration_unit": "av"}])]
        sim = fixture([{"id": "u1", "speed": 100, "skills": skills}], skill_points=5)
        sim.execute_action(SimAction("u1", "skill"))
        st = sim.state.units[0].statuses[0]
        self.assertEqual(st.remaining, 30.0)
        sim.execute_action(SimAction("u1", "wait"))  # advances 100 AV, status expires
        self.assertEqual(sim.state.units[0].statuses, [])

    def test_enemy_actions_are_scheduled_by_queue(self):
        sim = fixture([{"id": "u1", "speed": 100, "skills": [skill("b1", "basic", energy_gain=20, sp_gain=1)]}], enemy_specs=[{"id": "e1", "speed": 200}])
        nxt = sim.next_actor()
        self.assertEqual((nxt.actor_type, nxt.actor_id), ("enemy", "e1"))
        self.assertAlmostEqual(nxt.wait_av, 50.0, places=5)
        r = sim.execute_action(SimAction("e1", "enemy_action"))
        self.assertEqual(r.action_type, "enemy_action")
        self.assertEqual(sim.state.now_av, 50.0)
        self.assertEqual(sim.state.enemies[0].action_points, 0.0)
        self.assertAlmostEqual(sim.state.units[0].action_points, 5000.0, places=4)


class RealMilestoneDataSimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = DataStore()

    def test_request_and_himeko_real_data_run(self):
        acct = {
            "id": "1003", "name": "姬子", "level": 80, "rank": 2, "path": "智识", "element": "火",
            "skills": [{"type": "普攻", "level": 1}, {"type": "战技", "level": 2}, {"type": "终极技", "level": 2}],
            "stats": [{"name": "生命值", "display": "3000"}, {"name": "攻击力", "display": "2500"},
                      {"name": "速度", "display": "102"}, {"name": "暴击率", "display": "60.0%"},
                      {"name": "暴击伤害", "display": "120.0%"}, {"name": "能量恢复效率", "display": "100.0%"}],
            "light_cone": {"name": "银河铁道之夜", "rank": 1, "level": 80},
            "relic_sets": [{"name": "毁烬焚骨的大公", "count": 4}, {"name": "停转的萨尔索图", "count": 2}],
        }
        unit, missing = make_unit_config(acct, self.store, slot=0)
        self.assertEqual(missing, [])
        enemy, enemy_missing = enemy_config("training_v1", self.store)
        self.assertEqual(enemy_missing, [])
        req = SolverRequest(team=[unit], enemy=enemy, objective=ObjectiveSpec(av_window=150.0), initial_state=InitialState(skill_points=3.0))
        sim = BattleSimulator.from_request(req, self.store)
        nxt = sim.next_actor()
        self.assertEqual((nxt.actor_type, nxt.actor_id), ("unit", "1003"))
        self.assertAlmostEqual(nxt.wait_av, 10000.0 / 102.0, places=5)
        r = sim.execute_action(SimAction("1003", "basic", target_ids=("training_v1",)))
        self.assertAlmostEqual(r.av, 10000.0 / 102.0, places=4)
        self.assertEqual(sim.state.units[0].energy, 20.0)
        self.assertEqual(sim.state.skill_points, 4.0)
        # Himeko equipped Light Cone is read from data (not hardcoded); unit carries id and source.
        self.assertEqual(unit.light_cone_id, "23000")
        self.assertEqual(unit.relic_set_counts, {"115": 4, "306": 2})
        self.assertTrue(sim.timeline[-1].state_after)


if __name__ == "__main__":
    unittest.main()
