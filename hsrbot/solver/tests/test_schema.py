# -*- coding: utf-8 -*-
import json
import unittest

from hsrbot.solver.schema import (
    ActionRecord, CONTRACT_VERSION, MissingField, ObjectiveSpec, RandomSpec, SearchInfo, SolverLimits,
    SolverRequest, SolverResult, STATE_SNAPSHOT_VERSION, finalize_status, to_plain,
)


class ContractSerializationTests(unittest.TestCase):
    def test_default_request_and_result_are_json_serializable_with_stable_versions(self):
        req = SolverRequest(objective=ObjectiveSpec(av_window=150.0))
        payload = req.to_dict()
        self.assertEqual(payload["schema_version"], CONTRACT_VERSION)
        self.assertEqual(payload["objective"]["av_window"], 150.0)
        json.dumps(payload, ensure_ascii=False)
        self.assertEqual(req.validate_basic()[0].path, "team")
        result = SolverResult(status="insufficient_info", missing_fields=[MissingField("enemy.defense", "damage_engine", "缺少防御")], unmodeled_for_request=["测试未建模"])
        out = result.to_dict()
        self.assertEqual(out["contract_version"], CONTRACT_VERSION)
        self.assertEqual(CONTRACT_VERSION, "1.1.0")
        self.assertEqual(out["status"], "insufficient_info")
        self.assertEqual(out["missing_fields"][0]["path"], "enemy.defense")
        json.dumps(out, ensure_ascii=False)

    def test_action_record_contains_required_state_and_damage_fields(self):
        fields = set(ActionRecord.__dataclass_fields__)
        for name in ("step", "av", "actor_id", "action_type", "target_ids", "state_before_hash", "state_after_hash",
                     "state_before", "state_after", "legality_checks", "damage_delta", "damage_cumulative",
                     "sp_before", "sp_after", "energy_before", "energy_after", "buffs_before", "buffs_after"):
            self.assertIn(name, fields)
        rec = ActionRecord(step=0, av=0.0, actor_id="u1", actor_name="测试", action_type="basic", state_before={"a": 1}, state_after={"a": 2})
        self.assertEqual(rec.to_dict()["state_before"], {"a": 1})
        self.assertEqual(STATE_SNAPSHOT_VERSION, "1.1.0")

    def test_invalid_contract_values_are_rejected_early(self):
        with self.assertRaises(ValueError):
            SolverLimits(mode="magic")
        with self.assertRaises(ValueError):
            RandomSpec(crit_model="fixed")  # fixed must carry seed; no silent preferred branch mixing
        self.assertEqual(RandomSpec(crit_model="fixed", seed=42).seed, 42)
        with self.assertRaises(ValueError):
            SolverResult(status="definitely_optimal")
        with self.assertRaises(ValueError):
            ObjectiveSpec(type="unknown_objective")
        self.assertEqual(to_plain({"x": (1, 2)}), {"x": [1, 2]})

    def test_finalize_status_enforces_unmodeled_and_missing_field_gates(self):
        def base(status="optimal"):
            return SolverResult(status=status, search=SearchInfo(mode="exact", proven_optimal=True))
        # clean exact proof stays optimal
        self.assertEqual(finalize_status(base()).status, "optimal")
        # nonempty missing_fields always insufficient_info
        r = base()
        r.missing_fields = [MissingField("enemy.defense", "damage_engine", "missing")]
        self.assertEqual(finalize_status(r).status, "insufficient_info")
        # nonempty unmodeled may never be optimal
        r = base()
        r.unmodeled_for_request = ["shield/heal effect not modeled"]
        self.assertEqual(finalize_status(r).status, "insufficient_info")
        r = SolverResult(status="optimal", search=SearchInfo(mode="approx", proven_optimal=True))
        r.unmodeled_for_request = ["dot"]
        self.assertIn(finalize_status(r).status, ("approx", "insufficient_info"))
        self.assertNotEqual(finalize_status(r).status, "optimal")
        # exact optimal without proven_optimal is downgraded
        r = SolverResult(status="optimal", search=SearchInfo(mode="exact", proven_optimal=False))
        self.assertEqual(finalize_status(r).status, "insufficient_info")
        r = SolverResult(status="optimal", search=SearchInfo(mode="approx", proven_optimal=False))
        self.assertEqual(finalize_status(r).status, "approx")


if __name__ == "__main__":
    unittest.main()
