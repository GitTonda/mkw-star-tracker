import os
import sys
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker.dolphin.base import MEM1_BASE, DolphinError, Region


@unittest.skipIf(sys.platform == "win32", "Linux backend")
class StoppedGame(unittest.TestCase):
    """Our fd keeps a stopped game's memory alive: we must notice and re-attach."""

    def setUp(self):
        from mkw_star_tracker.dolphin.linux import LinuxDolphin, _identity
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shm = Path(tmp.name) / "dolphin-emu.123"  # stands in for /proc/<pid>/fd/N
        self.shm.write_bytes(b"RMCE01" + bytes(58))
        d = self.d = LinuxDolphin()
        d._fd = os.open(self.shm, os.O_RDONLY)
        self.addCleanup(d.unhook)
        d._via_fd, d._dolphin_fd, d._ino = True, str(self.shm), _identity(d._fd)
        d.pid, d._regions = 123, [Region(MEM1_BASE, 64, 0)]
        d.CHECK_EVERY_S = 0.0

    def test_reads_while_the_game_runs(self):
        self.assertEqual(self.d.read(MEM1_BASE, 6), b"RMCE01")

    def test_game_restarted_with_new_memory(self):
        self.shm.unlink()
        self.shm.write_bytes(b"RMCP01" + bytes(58))
        with self.assertRaises(DolphinError):
            self.d.read(MEM1_BASE, 6)

    def test_dolphin_quit(self):
        self.shm.unlink()
        with self.assertRaises(DolphinError):
            self.d.read(MEM1_BASE, 6)


if __name__ == "__main__":
    unittest.main()
