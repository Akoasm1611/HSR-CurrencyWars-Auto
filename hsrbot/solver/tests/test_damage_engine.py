# -*- coding: utf-8 -*-
import copy
import unittest

from hsrbot.solver.damage_engine import (
    DamageEngine, DamageError, SpecialDamageNotModeled, DIRECT,
)
from hsrbot.solver.state import BattleState, EnemyState, UnitState


def sample_state(enemy_hp=100000.0):
    unit = UnitState(unit_id="u1", name="测试输出", hp=3000.0, max_hp=3000.0, energy=0.0, energy_max=100.0, speed=100.0)
    enemy = EnemyState(enemy_id="e1", name="木桩", hp=enemy_hp, max_hp=100000.0, defense=1000.0, level=80, speed=100.0,
                       resistances={"fire": 0.2, "ice": 0.0}, weakness=["fire"], toughness=100.0, toughness_max=100.0)
    return BattleState(now_av=0.0, skill_points=3.0, skill_points_max=5.0, units=[unit], enemies=[enemy])


class DamageEngineAreaTests(unittest.TestCase):
    def setUp(self):
        self.stats = {"u1": {"attack": 1000.0, "crit_rate": 0.6, "crit_damage": 1.2}}
        self.state = sample_state()

    def test_all_damage_areas_are_independent_multiplicative_factors(self):
        engine = DamageEngine(self.stats, crit_model="expected")
        p = engine.compute(
            self.state, attacker_id="u1", target_id="e1", skill_id="s1", element="fire", multiplier=2.0,
            damage_bonus=0.5, vulnerability=0.25, resistance_penetration=0.1, defense_reduction=0.2,
            defense_ignore=0.3, damage_reduction=0.1, event_key="area",
        )
        self.assertEqual(p.damage_type, DIRECT)
        self.assertAlmostEqual(p.attack_stat_value, 1000.0)
        self.assertAlmostEqual(p.base_damage, 2000.0)
        self.assertAlmostEqual(p.damage_bonus_area, 1.5)
        self.assertAlmostEqual(p.crit_area, 1.72)           # 1 + 0.6*1.2 expected crit
        self.assertAlmostEqual(p.vulnerability_area, 1.25)
        self.assertAlmostEqual(p.resistance_area, 0.9)      # 1 - (0.2 - 0.1)
        self.assertAlmostEqual(p.defense_area, 1000.0 / (1000.0 + 1000.0 * 0.8 * 0.7))
        self.assertAlmostEqual(p.damage_reduction_area, 0.9)
        expected = (2000.0 * 1.5 * 1.72 * 1.25 * 0.9 * (1000.0 / 1560.0) * 0.9)
        self.assertAlmostEqual(p.final_damage, expected, places=5)

    def test_each_area_changes_damage_only_by_its_own_factor(self):
        engine = DamageEngine(self.stats, crit_model="expected")
        base = engine.compute(self.state, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0,
                              crit_rate=0.0, crit_damage=0.5, event_key="base")
        # ice resistance 0, fire res 0.2 -> resistance area only
        cases = {
            "damage_bonus": ({"damage_bonus": 0.5}, 1.5),
            "vulnerability": ({"vulnerability": 0.25}, 1.25),
            "resistance": ({"element": "fire"}, 0.8),
            "resistance_penetration": ({"element": "fire", "resistance_penetration": 0.1}, 0.9),
            "defense_reduction": ({"defense_reduction": 0.5}, (1000.0 / (1000.0 + 500.0)) / 0.5),
            "defense_ignore": ({"defense_ignore": 0.5}, (1000.0 / (1000.0 + 500.0)) / 0.5),
            "damage_reduction": ({"damage_reduction": 0.1}, 0.9),
        }
        for label, (kwargs, ratio) in cases.items():
            with self.subTest(area=label):
                p = engine.compute(self.state, attacker_id="u1", target_id="e1", element=kwargs.pop("element", "ice"),
                                   multiplier=1.0, crit_rate=0.0, crit_damage=0.5, event_key=label, **kwargs)
                self.assertAlmostEqual(p.final_damage / base.final_damage, ratio, places=6)
        crit = engine.compute(self.state, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0, event_key="crit")
        self.assertAlmostEqual(crit.final_damage / base.final_damage, 1.72, places=6)

    def test_expected_and_fixed_crit_are_separate_reproducible_paths(self):
        expected = DamageEngine(self.stats, crit_model="expected")
        e = expected.compute(self.state, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0, event_key="crit")
        self.assertIsNone(e.crit_roll)
        self.assertIsNone(e.crit_applied)
        self.assertAlmostEqual(e.crit_area, 1.0 + 0.6 * 1.2)
        # find deterministic seeds that produce a crit and a non-crit under the fixed branch
        crit_packet = noncrit_packet = None
        for seed in range(1, 200):
            engine = DamageEngine(self.stats, crit_model="fixed", seed=seed)
            p = engine.compute(self.state, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0, event_key="crit")
            if p.crit_applied and crit_packet is None:
                crit_packet = p
            if (not p.crit_applied) and noncrit_packet is None:
                noncrit_packet = p
            if crit_packet and noncrit_packet:
                break
        self.assertIsNotNone(crit_packet)
        self.assertIsNotNone(noncrit_packet)
        self.assertAlmostEqual(crit_packet.crit_area, 1.0 + 1.2)
        self.assertAlmostEqual(noncrit_packet.crit_area, 1.0)
        self.assertNotEqual(crit_packet.final_damage, noncrit_packet.final_damage)
        # same seed -> identical fixed result (no hidden mutable RNG state)
        a = DamageEngine(self.stats, crit_model="fixed", seed=42).compute(self.state, attacker_id="u1", target_id="e1", element="ice", event_key="x")
        b = DamageEngine(self.stats, crit_model="fixed", seed=42).compute(self.state, attacker_id="u1", target_id="e1", element="ice", event_key="x")
        self.assertEqual(a.crit_roll, b.crit_roll)
        self.assertEqual(a.crit_area, b.crit_area)
        with self.assertRaises(DamageError):
            DamageEngine(self.stats, crit_model="fixed")

    def test_special_damage_types_do_not_use_direct_formula(self):
        engine = DamageEngine(self.stats)
        for dtype in ("dot", "break", "elation", "memoria"):
            with self.subTest(damage_type=dtype), self.assertRaises(SpecialDamageNotModeled):
                engine.compute(self.state, attacker_id="u1", target_id="e1", damage_type=dtype, multiplier=1.0)

    def test_attack_percent_and_damage_bonus_statuses_feed_independent_areas(self):
        from hsrbot.solver.state import StatusState
        st = self.state
        st.units[0].statuses = [StatusState("stat:attack_pct", "skill:1", stacks=1, remaining=2, magnitude=0.5),
                                StatusState("stat:damage_bonus", "skill:1", stacks=2, remaining=2, magnitude=0.1),
                                StatusState("stat:crit_rate", "skill:1", stacks=1, remaining=2, magnitude=0.4)]
        st.enemies[0].statuses = [StatusState("stat:damage_taken", "skill:1", stacks=1, remaining=2, magnitude=0.2)]
        engine = DamageEngine(self.stats)
        p = engine.compute(st, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0, event_key="status")
        self.assertAlmostEqual(p.attack_stat_value, 1500.0)
        self.assertAlmostEqual(p.damage_bonus_area, 1.2)
        self.assertAlmostEqual(p.crit_area, 1.0 + 1.0 * 1.2)  # 0.6+0.4 capped at 1.0
        self.assertAlmostEqual(p.vulnerability_area, 1.2)

    def test_apply_damage_updates_hp_hash_and_cumulative_inputs(self):
        engine = DamageEngine(self.stats)
        hp_before = self.state.enemies[0].hp
        hash_before = self.state.state_hash()
        p = engine.compute(self.state, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0, crit_rate=0.0, event_key="apply")
        engine.apply(self.state, p)
        self.assertGreater(p.dealt_damage, 0.0)
        self.assertLess(self.state.enemies[0].hp, hp_before)
        self.assertAlmostEqual(self.state.enemies[0].hp, hp_before - p.dealt_damage)
        self.assertNotEqual(hash_before, self.state.state_hash(), "a damage event must change the state hash")
        # clone with the same post-damage numbers hashes equal
        self.assertEqual(self.state.state_hash(), copy.deepcopy(self.state).state_hash())
        # lethal hit marks enemy dead and caps dealt damage
        lethal_state = sample_state(enemy_hp=10.0)
        p2 = engine.compute(lethal_state, attacker_id="u1", target_id="e1", element="ice", multiplier=1.0, crit_rate=0.0, event_key="lethal")
        engine.apply(lethal_state, p2)
        self.assertFalse(lethal_state.enemies[0].alive)
        self.assertEqual(lethal_state.enemies[0].hp, 0.0)
        self.assertAlmostEqual(p2.dealt_damage, 10.0)


if __name__ == "__main__":
    unittest.main()
