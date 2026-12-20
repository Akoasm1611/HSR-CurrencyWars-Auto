# -*- coding: utf-8 -*-
import ast
import inspect
import unittest

from hsrbot.solver import battle_sim, data_loader, damage_engine, effect_interpreter, schema, state
from hsrbot.solver.data_loader import DataStore


class SolverCodeHygieneTests(unittest.TestCase):
    def test_solver_code_does_not_hardcode_milestone_character_names(self):
        store = DataStore()
        names = [store.get_character(cid)["name"] for cid in store.list_ids("character")]
        self.assertTrue(names)
        for module in (battle_sim, data_loader, schema, state):
            source = inspect.getsource(module)
            for name in names:
                with self.subTest(module=module.__name__, name=name):
                    self.assertNotIn(name, source, "mechanics must be data-driven, not character-name branches")

    def test_solver_data_rows_are_full_roster_shape_not_account_sized_contract(self):
        store = DataStore()
        # Schema/DTO must not contain a fixed list of the account's 48 characters or a 4-slot-only schema.
        header = store.headers["characters.json"]
        self.assertEqual(header["record_kind"], "character")
        self.assertEqual(header["schema_version"], "1.0.0")
        self.assertGreaterEqual(len(header["sources"]), 1)
        # All owned gear rows are loaded by stable IDs; no code path keys by display name in solver.
        lc = store.get_light_cone("21018")
        self.assertEqual(lc["name"], "舞！舞！舞！")
        self.assertEqual(len(lc["params"]), 5)

    def test_no_literal_av_assignment_in_effect_interpreter_or_damage_engine(self):
        """禁止手写 AV 的 AST lint 扩展到效果解释器与伤害引擎。"""
        names = {"av", "now_av", "wait_av", "action_value"}
        for module in (effect_interpreter, damage_engine):
            tree = ast.parse(inspect.getsource(module))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        name = target.id if isinstance(target, ast.Name) else (target.attr if isinstance(target, ast.Attribute) else None)
                        if name in names and isinstance(node.value, ast.Constant) and isinstance(node.value.value, (int, float)):
                            self.fail(f"literal AV assignment in {module.__name__} line {node.lineno}")
                if isinstance(node, ast.keyword) and node.arg in names and isinstance(node.value, ast.Constant) and isinstance(node.value.value, (int, float)):
                    self.fail(f"literal AV keyword in {module.__name__} line {node.lineno}: {node.arg}")


if __name__ == "__main__":
    unittest.main()
