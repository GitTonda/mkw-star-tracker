import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mkw_star_tracker import launcher as L
from mkw_star_tracker.dolphincfg import Paths


def disc(path: Path, gid: bytes, at: int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * at + gid + b"\0" * 32)
    return path


class Discs(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_game_id_by_format(self):
        self.assertEqual(L.game_id(disc(self.d / "a.iso", b"RMCE01", 0)), "RMCE01")
        self.assertEqual(L.game_id(disc(self.d / "b.wbfs", b"RMCP01", 0x200)), "RMCP01")
        self.assertEqual(L.game_id(disc(self.d / "c.rvz", b"RMCJ01", 0x58)), "RMCJ01")
        self.assertEqual(L.game_id(disc(self.d / "d.ciso", b"RMCK01", 0x8000)), "RMCK01")
        self.assertEqual(L.game_id(disc(self.d / "e.iso", b"\xff\xfe\x00\x01ab", 0)), "")
        (self.d / "Mario Kart Wii.gcz").write_bytes(b"x")
        self.assertTrue(L.is_mkw(L.game_id(self.d / "Mario Kart Wii.gcz")))

    def _ini(self, recursive: bool) -> Paths:
        cfg = self.d / "cfg"
        cfg.mkdir()
        (cfg / "Dolphin.ini").write_text(f"[General]\nISOPath0 = {self.d / 'games'}\nISOPaths = 1\n"
                                         f"RecursiveISOPaths = {'True' if recursive else 'False'}\n")
        return Paths(cfg, self.d / "gs")

    def test_scan_only_mario_kart_and_recursion(self):
        disc(self.d / "games" / "other.iso", b"RSBE01", 0)
        disc(self.d / "games" / "mkw.iso", b"RMCE01", 0)
        disc(self.d / "games" / "sub" / "mkw-pal.rvz", b"RMCP01", 0x58)
        flat = L.scan(L.game_folders(self._ini(False)))
        self.assertEqual([p.name for p, _ in flat], ["mkw.iso"])

    def test_recursive_and_pick_by_region_then_newest(self):
        a = disc(self.d / "games" / "mkw.iso", b"RMCE01", 0)
        b = disc(self.d / "games" / "sub" / "mkw-pal.rvz", b"RMCP01", 0x58)
        found = L.scan(L.game_folders(self._ini(True)))
        self.assertEqual(len(found), 2)
        os.utime(a, (time.time() - 100, time.time() - 100))
        self.assertEqual(L.pick(found, ""), b)        # newest
        self.assertEqual(L.pick(found, "RMCE"), a)    # your save's region wins
        self.assertIsNone(L.pick([], "RMCE"))


class Command(unittest.TestCase):
    def test_remembered_exe_first(self):
        with tempfile.NamedTemporaryFile() as f:
            self.assertEqual(L.dolphin_command({"dolphin_last_exe": f.name})[0], f.name)

    @mock.patch("sys.platform", "linux")
    def test_linux_path_then_flatpak(self):
        with mock.patch("shutil.which", side_effect=lambda n: "/usr/bin/dolphin-emu" if n == "dolphin-emu" else None):
            self.assertEqual(L.dolphin_command({}), ["/usr/bin/dolphin-emu"])
        with mock.patch("shutil.which", side_effect=lambda n: "/usr/bin/flatpak" if n == "flatpak" else None), \
                mock.patch.object(L, "_has_flatpak", return_value=True):
            self.assertEqual(L.dolphin_command({}), ["/usr/bin/flatpak", "run", L.FLATPAK_ID])
        with mock.patch("shutil.which", return_value=None):
            self.assertIsNone(L.dolphin_command({}))


class Launch(unittest.TestCase):
    def test_batch_mode_and_not_twice(self):
        d = Path(tempfile.mkdtemp())
        game = disc(d / "mkw.iso", b"RMCE01", 0)
        cfg = {"game_path": str(game)}
        la = L.Launcher()
        with mock.patch.object(L, "dolphin_command", return_value=["dolphin-emu"]), \
                mock.patch("mkw_star_tracker.transfer.dolphin_running", return_value=False), \
                mock.patch("subprocess.Popen") as popen:
            self.assertEqual(la.launch(cfg), "")
            self.assertEqual(popen.call_args[0][0], ["dolphin-emu", "-b", "-e", str(game)])
        with mock.patch("mkw_star_tracker.transfer.dolphin_running", return_value=True), \
                mock.patch("subprocess.Popen") as popen:
            self.assertIn("already open", la.launch(cfg))
            popen.assert_not_called()

    def test_says_what_is_missing(self):
        with mock.patch.object(L, "dolphin_command", return_value=None):
            st = L.Launcher().state({"game_path": "/nope.iso"}, force=True)
        self.assertFalse(st["ready"])
        self.assertIn("can't find Dolphin", st["error"])


if __name__ == "__main__":
    unittest.main()
