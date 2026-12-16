import unittest

from mkw_star_tracker import patches
from mkw_star_tracker.dolphincfg import GAME_IDS, set_gecko


class PatchesTest(unittest.TestCase):
    def test_every_patch_has_every_region_as_whole_code_lines(self):
        for p in patches.PATCHES:
            for g in GAME_IDS:
                lines = p["codes"][g]
                self.assertTrue(lines, (p["id"], g))
                for ln in lines:
                    self.assertRegex(ln, r"^[0-9A-F]{8} [0-9A-F]{8}$")
        self.assertEqual(len(patches.SPEEDOMETER["RMCE01"]), 80)   # as published: 80 lines per region

    def test_status_follows_the_settings_file(self):
        p = patches.by_id("speedometer")
        text = set_gecko("", p["name"], p["author"], p["codes"]["RMCP01"], True)
        st = {x["id"]: x["on"] for x in patches.status(text, "RMCP01")}
        self.assertEqual(st, {"skip_intro": False, "speedometer": True})
