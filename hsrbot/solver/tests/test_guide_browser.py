# -*- coding: utf-8 -*-
import unittest
from hsrbot.guide_browser import normalize_url, _vk_for

class GuideBrowserPureTests(unittest.TestCase):
    def test_url_normalization_and_scheme_guard(self):
        self.assertEqual(normalize_url("www.bilibili.com/video/BV1xx"), "https://www.bilibili.com/video/BV1xx")
        self.assertEqual(normalize_url("http://example.com/a"), "http://example.com/a")
        with self.assertRaises(ValueError): normalize_url("")
        with self.assertRaises(ValueError): normalize_url("javascript:alert(1)")
    def test_default_and_named_hotkey_vk(self):
        self.assertEqual(_vk_for("="), 0xBB); self.assertEqual(_vk_for("-"), 0xBD); self.assertEqual(_vk_for("0"), 0x30)
        self.assertEqual(_vk_for("Right"), 0x27); self.assertEqual(_vk_for("Space"), 0x20)
        with self.assertRaises(ValueError): _vk_for("Ctrl+A")
if __name__=="__main__": unittest.main()
