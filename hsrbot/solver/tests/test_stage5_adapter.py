# -*- coding: utf-8 -*-
import unittest
from hsrbot.solver.data_loader import DataStore
from hsrbot.solver.tests.test_effects_integration import account
from hsrbot.solver.ui_adapter import run_account_team_preview

class AccountTeamPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.store=DataStore()
    def test_selected_account_team_runs_and_reports_active_unmodeled(self):
        team=[account(self.store,"1003",speed=120.0,light_cone={"name":"银河铁道之夜","rank":1,"level":80},relic_sets=[{"name":"毁烬焚骨的大公","count":4},{"name":"停转的萨尔索图","count":2}]),account(self.store,"1202",speed=112.0,light_cone={"name":"舞！舞！舞！","rank":4,"level":80},eidolon=6),account(self.store,"1101",speed=99.0,eidolon=1),account(self.store,"1105",speed=98.0,eidolon=1)]
        r=run_account_team_preview(team,beam_width=32)
        self.assertEqual(r["status"],"approx"); self.assertFalse(r["proven_optimal"]); self.assertGreater(r["total_damage"],0); self.assertTrue(r["timeline"])
        joined="；".join(r["unmodeled_for_request"])
        self.assertIn("1003101",joined); self.assertIn("银河铁道之夜",joined); self.assertIn("大公",joined)
        self.assertTrue(any("proc_missing_seed" in x for x in r["unmodeled_for_request"]))
    def test_unknown_team_character_returns_missing_not_exception(self):
        team=[{"id":"no_such_character","name":"未收录","level":80,"rank":0,"path":"未知","element":"未知","skills":[],"stats":[{"name":"速度","display":"100"}],"light_cone":None,"relic_sets":[]}]
        r=run_account_team_preview(team,beam_width=8)
        self.assertEqual(r["status"],"insufficient_info"); self.assertTrue(r["missing_fields"]); self.assertEqual(r["timeline"],[])
if __name__=="__main__": unittest.main()
