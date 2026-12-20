# -*- coding: utf-8 -*-
import unittest

from hsrbot.solver.data_loader import DataStore, make_unit_config, parse_account_stats, request_from_account
from hsrbot.solver.schema import ObjectiveSpec


class DataLayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = DataStore()

    def test_milestone_rows_are_independent_versioned_and_source_annotated(self):
        self.assertEqual(self.store.data_version, "2026.12.20-stage0")
        self.assertEqual(set(self.store.list_ids("character")), {"1003", "1101", "1105", "1202"})
        self.assertEqual(set(self.store.list_ids("light_cone")), {"21000", "21018", "23000", "23003"})
        self.assertEqual(set(self.store.list_ids("relic_set")), {"115", "306"})
        self.assertEqual(self.store.list_ids("enemy"), ["training_v1"])
        for cid in self.store.list_ids("character"):
            c = self.store.get_character(cid)
            variant = c["skill_variants"]["base"]
            for future_key in ("summons", "memosprite", "special_resources", "phase_transitions",
                               "special_damage_systems", "status_definitions"):
                self.assertIn(future_key, c, "full-pool schema fields must exist even when empty")
            self.assertGreaterEqual(len(variant["skills"]), 6)
            self.assertGreaterEqual(len(variant["traces"]), 18)
            self.assertEqual(len(variant["eidolons"]), 6)
            self.assertTrue(c["source"].get("sha256"))
            self.assertTrue(c["source"].get("commit"))
            for sid, skill in variant["skills"].items():
                with self.subTest(character=cid, skill=sid):
                    self.assertEqual(skill["source"]["record_id"], sid)
                    self.assertEqual(len(skill["source"]["sha256"]), 64)
                    if skill["type"] in ("basic", "skill", "ultimate"):
                        self.assertIn("energy_gain", skill)
                        self.assertTrue(skill.get("energy_gain_source", {}).get("url"))
            for trace in variant["traces"]:
                self.assertTrue(trace["source"].get("sha256"))
            for eidolon in variant["eidolons"]:
                self.assertTrue(eidolon["source"].get("sha256"))

    def test_equipped_gear_rows_have_full_params_and_sources(self):
        for lid in self.store.list_ids("light_cone"):
            row = self.store.get_light_cone(lid)
            self.assertEqual(row["kind"], "light_cone")
            self.assertEqual(len(row["params"]), 5, lid)  # 叠影 1..5 全部录入
            self.assertEqual(len(row["properties_by_superimposition"]), 5)
            self.assertTrue(row["source"].get("sha256"))
        for rid in self.store.list_ids("relic_set"):
            row = self.store.get_relic_set(rid)
            self.assertEqual(row["kind"], "relic_set")
            # 4件套有 2/4 两条；内圈/位面套只有一条 2件效果。
            self.assertIn([e["pieces"] for e in row["effects"]], ([2, 4], [2]))
            self.assertTrue(row["source"].get("sha256"))

    def test_account_input_converts_to_unit_config_and_solver_request(self):
        acct = {
            "id": "1003", "name": "姬子", "level": 80, "rank": 2, "path": "智识", "element": "火",
            "skills": [{"type": "普攻", "level": 1}, {"type": "战技", "level": 2}, {"type": "终结技", "level": 2}, {"type": "天赋", "level": 2}],
            "stats": [
                {"name": "生命值", "display": "3000"}, {"name": "攻击力", "display": "2500"},
                {"name": "速度", "display": "102"}, {"name": "暴击率", "display": "60.0%"},
                {"name": "暴击伤害", "display": "120.0%"}, {"name": "能量恢复效率", "display": "100.0%"},
            ],
            "light_cone": {"name": "银河铁道之夜", "rank": 1, "level": 80},
            "relic_sets": [{"name": "毁烬焚骨的大公", "count": 4}, {"name": "停转的萨尔索图", "count": 2}],
        }
        profile = {"characters": [acct]}
        req, missing = request_from_account(profile, [0], self.store, objective=ObjectiveSpec(av_window=150.0))
        self.assertEqual([(m.path, m.reason) for m in missing], [])
        unit = req.team[0]
        self.assertEqual((unit.character_id, unit.name, unit.speed, unit.max_energy), ("1003", "姬子", 102.0, 120.0))
        self.assertEqual(unit.light_cone_id, "23000")
        self.assertEqual(unit.relic_set_counts, {"115": 4, "306": 2})
        self.assertAlmostEqual(unit.stats["crit_rate"], 0.6)
        self.assertAlmostEqual(unit.stats["crit_damage"], 1.2)
        self.assertEqual(req.enemy.enemy_id, "training_v1")
        self.assertEqual(req.enemy.weakness, ["fire"])

    def test_unknown_id_or_missing_fields_are_reported_not_silently_filled(self):
        acct = {
            "id": "999999", "name": "未收录角色", "level": 80, "rank": 0, "path": "未知", "element": "未知",
            "skills": [], "stats": [{"name": "速度", "display": "?"}],
            "light_cone": {"name": "未收录光锥", "rank": 1, "level": 80},
            "relic_sets": [{"name": "未收录套装", "count": 4}],
        }
        unit, missing = make_unit_config(acct, self.store, slot=0)
        reasons = {m.reason for m in missing}
        self.assertIn("unknown_character", reasons)
        self.assertIn("unknown_light_cone", reasons)
        self.assertIn("unknown_relic_set", reasons)
        self.assertTrue(any(m.path.endswith("speed") for m in missing))
        self.assertEqual(unit.character_id, "999999")
        req, missing_fields = request_from_account({"characters": [acct]}, [0], self.store)
        paths = {m.path for m in missing_fields}
        self.assertIn("objective.av_window", paths)
        self.assertIn("team[0].character_id", paths)

    def test_numeric_display_parser_rejects_ambiguous_base_plus_addition(self):
        stats, missing = parse_account_stats({"stats": [{"name": "攻击力", "display": "2000+120"}, {"name": "速度", "display": "134"}]})
        self.assertEqual(stats, {"speed": 134.0})
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0].reason, "unparsable_display")

    def test_datastore_unknown_id_returns_missing_not_exception_and_request_reports_it(self):
        # 全池数据表允许未填角色 ID：查询返回 None（由上层转 missing_fields），而不是 KeyError/崩溃/默认填充。
        self.assertIsNone(self.store.get_character("no_such_character"))
        self.assertIsNone(self.store.get_light_cone("no_such_lc"))
        unknown = {
            "id": "no_such_character", "name": "未收录", "level": 80, "rank": 0, "path": "未知", "element": "未知",
            "skills": [], "stats": [{"name": "速度", "display": "100"}],
            "light_cone": None, "relic_sets": [],
        }
        profile = {"characters": [unknown]}
        req, missing = request_from_account(profile, [0], self.store, objective=ObjectiveSpec(av_window=150.0))
        self.assertTrue(missing)
        self.assertTrue(any(m.reason == "unknown_character" and m.path == "team[0].character_id" for m in missing))
        self.assertFalse(any(m.reason == "missing_light_cone" for m in missing))
        self.assertEqual(req.team[0].character_id, "no_such_character")


if __name__ == "__main__":
    unittest.main()
