import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mkw_star_tracker import dolphincfg as dc

GAME_INI = """# RMCE01 - Mario Kart Wii
[Core]
# my own comment
EnableCheats = False

[Gecko]
$Force 30 FPS [Nick Reynolds]
04000000 00000000
[Gecko_Enabled]
$Some other code
"""


class IniEditing(unittest.TestCase):
    def test_changes_only_our_keys(self):
        out = dc.edit_ini(GAME_INI, {("Core", "CPUThread"): "True", ("Core", "EnableCheats"): "True",
                                     ("Video_Settings", "ShaderCompilationMode"): "2"},
                          {"Gecko_Enabled": ["$Force 30 FPS"]})
        self.assertIn("# my own comment", out)
        self.assertIn("04000000 00000000", out)
        self.assertIn("$Some other code", out)
        ini = dc.read_ini_text(out)
        self.assertEqual(ini["Core"]["CPUThread"], "True")
        self.assertEqual(ini["Core"]["EnableCheats"], "True")
        self.assertEqual(ini["Video_Settings"]["ShaderCompilationMode"], "2")
        self.assertIn("$Force 30 FPS", ini["Gecko_Enabled"][""])
        self.assertEqual(out.count("[Core]"), 1)

    def test_adding_twice_changes_nothing_more(self):
        once = dc.edit_ini(GAME_INI, {("Core", "CPUThread"): "True"}, {"Gecko_Enabled": ["$Force 30 FPS"]})
        self.assertEqual(dc.edit_ini(once, {("Core", "CPUThread"): "True"}, {"Gecko_Enabled": ["$Force 30 FPS"]}), once)


class ApplyUndo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = dc.Paths(self.root / "Config", self.root / "GameSettings")
        patch = mock.patch.object(dc, "data_dir", lambda: self.root / "app")
        patch.start()
        self.addCleanup(patch.stop)

    def test_undo_restores_byte_for_byte(self):
        f = self.p.game_ini("RMCE01")
        f.parent.mkdir(parents=True)
        f.write_text(GAME_INI)
        dc.apply(self.p, "RMCE01", {("Core", "CPUThread"): "True"})
        self.assertIn("CPUThread = True", f.read_text())
        self.assertTrue(dc.can_undo())
        dc.undo()
        self.assertEqual(f.read_text(), GAME_INI)
        self.assertFalse(dc.can_undo())

    def test_undo_removes_a_file_we_created(self):
        f = self.p.game_ini("RMCP01")
        dc.apply(self.p, "RMCP01", {("Core", "CPUThread"): "True"})
        self.assertTrue(f.exists())
        dc.undo()
        self.assertFalse(f.exists())

    def test_only_mario_kart(self):
        with self.assertRaises(ValueError):
            dc.apply(self.p, "GALE01", {("Core", "CPUThread"): "True"})

    def test_effective_layers(self):
        (self.root / "Config").mkdir()
        (self.root / "Config" / "Dolphin.ini").write_text("[Core]\nGFXBackend = Vulkan\nCPUThread = False\n")
        (self.root / "Config" / "GFX.ini").write_text("[Settings]\nInternalResolution = 3\n")
        (self.root / "GameSettings").mkdir()
        (self.root / "GameSettings" / "RMCE01.ini").write_text("[Core]\nCPUThread = True\n")
        eff = dc.effective(self.p, "RMCE01")
        self.assertEqual((eff["Core.CPUThread"], eff["Core.GFXBackend"], eff["Video_Settings.InternalResolution"],
                          eff["Video_Settings.ShaderCompilationMode"]), ("True", "Vulkan", "3", "0"))


class Folders(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Linux layout")
    def test_xdg_and_override(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            (home / ".config" / "dolphin-emu").mkdir(parents=True)
            (home / ".config" / "dolphin-emu" / "Dolphin.ini").write_text("[Core]\n")
            env = {"HOME": t, "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local" / "share")}
            with mock.patch.dict(os.environ, env), mock.patch.object(Path, "home", lambda: home):
                os.environ.pop("DOLPHIN_EMU_USERPATH", None)
                p = dc.paths()
                self.assertEqual(p.game_settings, home / ".local" / "share" / "dolphin-emu" / "GameSettings")
                (home / "custom").mkdir()
                os.environ["DOLPHIN_EMU_USERPATH"] = str(home / "custom")
                self.assertEqual(dc.paths().config, home / "custom" / "Config")


class Live(unittest.TestCase):
    def test_title(self):
        self.assertEqual(dc.live(["Dolphin 2609", "Dolphin 2609 | JIT64 SC | OpenGL | HLE | Mario Kart Wii (RMCE01)"]),
                         {"cpu_core": "JIT64", "dual_core": False, "backend": "OpenGL", "dsp": "HLE"})
        self.assertTrue(dc.live(["Dolphin 2609 | JIT64 DC | Vulkan | HLE | Mario Kart Wii (RMCP01)"])["dual_core"])
        self.assertEqual(dc.live(["Dolphin 2609"]), {})


if __name__ == "__main__":
    unittest.main()


class TimePlayed(unittest.TestCase):
    def test_sums_mario_kart_regions_in_milliseconds(self):
        import tempfile
        from pathlib import Path
        from mkw_star_tracker.dolphincfg import Paths, time_played_ms
        d = Path(tempfile.mkdtemp())
        p = Paths(d, d / "gs")
        self.assertIsNone(time_played_ms(p))
        (d / "TimePlayed.ini").write_text("[TimePlayed]\nRMCE01 = 0x0000000002ce751f\nRMCP01 = 0x3e8\nRSBE01 = 0x99999\nRMCJ01 = bad\n")
        self.assertEqual(time_played_ms(p), 0x2ce751f + 1000)
        self.assertIsNone(time_played_ms(None))


class GeckoTest(unittest.TestCase):
    def test_codes_go_on_and_off_without_touching_others(self):
        from mkw_star_tracker.dolphincfg import gecko_state, set_gecko
        base = "[Video_Settings]\nMSAA = 0\n[Gecko]\n$Other [X]\n04000000 00000000\n[Gecko_Enabled]\n$Other\n"
        on = set_gecko(base, "Speedometer", "Someone", ["C2000000 00000001", "60000000 00000000"], True)
        self.assertEqual(gecko_state(on), ({"Other", "Speedometer"}, {"Other", "Speedometer"}))
        self.assertIn("$Speedometer [Someone]\nC2000000 00000001\n60000000 00000000\n[Gecko_Enabled]", on)
        self.assertEqual(set_gecko(on, "Speedometer", "Someone", ["C2000000 00000001"], True), on)   # twice: no copy
        off = set_gecko(on, "Speedometer", "Someone", [], False)
        self.assertEqual(gecko_state(off), ({"Other", "Speedometer"}, {"Other"}))
        self.assertIn("MSAA = 0", off)

    def test_a_file_without_codes(self):
        from mkw_star_tracker.dolphincfg import gecko_state, set_gecko
        out = set_gecko("", "Skip intro", "", ["04000000 00000000"], True)
        self.assertEqual(gecko_state(out), ({"Skip intro"}, {"Skip intro"}))


class DropGeckoTest(unittest.TestCase):
    def test_removes_only_that_block(self):
        from mkw_star_tracker.dolphincfg import drop_gecko, gecko_state, set_gecko
        t = set_gecko("", "A", "x", ["00000001 00000002"], True)
        t = set_gecko(t, "B", "y", ["00000003 00000004", "00000005 00000006"], True)
        t2 = drop_gecko(t, "B")
        self.assertEqual(gecko_state(t2)[0], {"A"})
        self.assertIn("00000001 00000002", t2)
        self.assertNotIn("00000003", t2)


class DropGeckoSwitchTest(unittest.TestCase):
    def test_drop_also_clears_the_switch(self):
        from mkw_star_tracker import dolphincfg as dc
        t = "[Gecko]\n$A [x]\n00000000 00000000\n$B [y]\n11111111 11111111\n[Gecko_Enabled]\n$A\n$B\n"
        out = dc.drop_gecko(t, "A")
        have, enabled = dc.gecko_state(out)
        self.assertEqual((set(have), set(enabled)), ({"B"}, {"B"}))
        self.assertIn("11111111 11111111", out)
