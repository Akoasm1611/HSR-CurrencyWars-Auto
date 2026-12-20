# -*- coding: utf-8 -*-
import copy
import unittest

from hsrbot.solver.state import BattleState, EnemyState, StatusState, SummonState, UnitState
from hsrbot.solver.schema import STATE_SNAPSHOT_VERSION


def make_state():
    return BattleState(
        now_av=100.0, skill_points=3.0, skill_points_max=5.0,
        units=[
            UnitState(
                unit_id="u1", name="测试甲", hp=1000.0, max_hp=1000.0, energy=30.0, energy_max=100.0,
                speed=120.0, action_points=6000.0, alive=True,
                statuses=[
                    StatusState("atk_up", "skill:1", stacks=2, remaining=2.0, duration_unit="turn", tick_target_id="u1"),
                    StatusState("av_buff", "skill:2", stacks=1, remaining=3.0, duration_unit="av", tick_target_id="u1"),
                ],
                cooldowns={"skill_a": 2.0}, resources={"charge": 1.0},
            ),
            UnitState(
                unit_id="u2", name="测试乙", hp=800.0, max_hp=800.0, energy=50.0, energy_max=120.0,
                speed=100.0, action_points=2500.0, alive=True,
            ),
        ],
        enemies=[EnemyState(
            enemy_id="e1", name="木桩", hp=5000.0, max_hp=5000.0, defense=1000.0,
            resistances={"fire": 0.0, "ice": 0.2}, weakness=["fire"], toughness=80.0, toughness_max=120.0,
            speed=90.0, action_points=1000.0, phase="phase1",
        )],
        summons=[SummonState(summon_id="s1", owner_id="u1", name="测试召唤物", hp=200.0, max_hp=200.0, speed=80.0, active=True)],
        global_resources={"omen": 2.0},
    )


class StateHashEquivalenceTests(unittest.TestCase):
    def test_semantically_same_state_different_internal_representation_hashes_equal(self):
        """Equivalent game state must hash equal regardless of container order/int-float/split stacks."""
        a = make_state()
        b = make_state()
        # 1) reverse list/dict insertion orders (semantically identical)
        b.units.reverse()
        b.enemies[0].resistances = {"ice": 0.2, "fire": 0.0}
        b.enemies[0].weakness = ["fire"]
        b.global_resources = {"omen": 2}
        # 2) integer-valued fields represented as ints instead of floats
        b.skill_points = 3
        b.now_av = 100
        b_u1 = next(u for u in b.units if u.unit_id == "u1")
        b_u1.energy = 30
        b_u1.statuses.reverse()
        # 3) split stacks into two entries; canonicalizer must merge them
        for u in b.units:
            if u.unit_id == "u1":
                u.statuses = [s for s in u.statuses if s.status_id != "atk_up"]
                u.statuses.append(StatusState("atk_up", "skill:1", stacks=1, remaining=2, duration_unit="turn", tick_target_id="u1"))
                u.statuses.append(StatusState("atk_up", "skill:1", stacks=1, remaining=2.0, duration_unit="turn", tick_target_id="u1"))
                # absent cooldown / zero resource should equal no cooldown / zero entries
                u.cooldowns = {"skill_a": 2.0}
                u.resources["zero_resource"] = 0.0
        self.assertEqual(a.state_hash(), b.state_hash())
        self.assertEqual(a.canonical_payload(), b.canonical_payload())

    def test_seemingly_similar_but_actually_different_states_hash_differently(self):
        base = make_state()

        def mutated(**kw):
            s = copy.deepcopy(base)
            for path, value in kw.items():
                scope, field = path.split(".", 1)
                if scope == "state":
                    setattr(s, field, value)
                elif scope == "u1":
                    setattr(s.units[0], field, value)
                elif scope == "e1":
                    setattr(s.enemies[0], field, value)
            return s

        cases = {
            "buff remaining duration": mutated(**{"u1.statuses": [StatusState("atk_up", "skill:1", 1, 1.0, "turn", "u1"), StatusState("av_buff", "skill:2", 1, 3.0, "av", "u1")]}),
            "buff stacks": mutated(**{"u1.statuses": [StatusState("atk_up", "skill:1", 3, 2.0, "turn", "u1"), StatusState("av_buff", "skill:2", 1, 3.0, "av", "u1")]}),
            "buff source": mutated(**{"u1.statuses": [StatusState("atk_up", "skill:OTHER", 1, 2.0, "turn", "u1"), StatusState("av_buff", "skill:2", 1, 3.0, "av", "u1")]}),
            "energy": mutated(**{"u1.energy": 31.0}),
            "speed": mutated(**{"u1.speed": 121.0}),
            "action_points": mutated(**{"u1.action_points": 6001.0}),
            "cooldown": mutated(**{"u1.cooldowns": {"skill_a": 1.0}}),
            "resource/charge": mutated(**{"u1.resources": {"charge": 2.0}}),
            "enemy toughness": mutated(**{"e1.toughness": 79.0}),
            "enemy phase": mutated(**{"e1.phase": "phase2"}),
            "enemy resistance": mutated(**{"e1.resistances": {"fire": 0.1, "ice": 0.2}}),
            "ally extra HP": mutated(**{"u1.hp": 999.0}),
            "summon active flag": mutated(**{"state.summons": [SummonState(summon_id="s1", owner_id="u1", name="测试召唤物", hp=200.0, max_hp=200.0, speed=80.0, active=False)]}),
        }
        base_hash = base.state_hash()
        for label, state in cases.items():
            with self.subTest(label=label):
                self.assertNotEqual(base_hash, state.state_hash(), f"{label} must change the state hash")

    def test_snapshot_is_canonical_serializable_and_clone_is_independent(self):
        state = make_state()
        snap = state.snapshot()
        self.assertEqual(snap["snapshot_version"], STATE_SNAPSHOT_VERSION)
        self.assertEqual(STATE_SNAPSHOT_VERSION, "1.1.0")
        self.assertEqual(snap["state_hash"], state.state_hash())
        self.assertEqual(snap["now_av"], 100.0)
        clone = state.clone()
        clone.skill_points = 0.0
        clone.units[0].statuses.clear()
        self.assertNotEqual(clone.state_hash(), state.state_hash())
        self.assertEqual(state.skill_points, 3.0)
        self.assertTrue(state.units[0].statuses)


if __name__ == "__main__":
    unittest.main()
