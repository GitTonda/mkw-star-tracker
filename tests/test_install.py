import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mkw_star_tracker import install

FAKE_MAIN = "import sys\ndef main():\n    print({tag!r}, sys.argv[1:])\n    return 0\n"


def fake_package(root: Path, tag: str) -> None:
    pkg = root / "mkw_star_tracker"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "__main__.py").write_text(FAKE_MAIN.format(tag=tag))


@unittest.skipIf(sys.platform == "win32", "the shell launcher is Linux-only")
class LauncherTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = {"HOME": str(self.root / "home"), "XDG_DATA_HOME": str(self.root / "share")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_launcher_runs_the_installed_version_from_any_folder(self):
        vdir = self.root / "versions" / "9.9.9"
        fake_package(vdir, "installed")
        decoy = self.root / "checkout"  # a source checkout in the current directory must not win
        fake_package(decoy, "decoy")
        install.point_launcher("managed", vdir)
        out = subprocess.run([str(install.linux_launcher()), "--overlay", "a b"], cwd=decoy,
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "installed ['--overlay', 'a b']")

    def test_refresh_rewrites_an_old_style_launcher(self):
        vdir = self.root / "versions" / "9.9.9"
        fake_package(vdir, "installed")
        launcher = install.linux_launcher()
        launcher.parent.mkdir(parents=True)
        launcher.write_text("#!/bin/sh\nPYTHONPATH=x exec python3 -m mkw_star_tracker \"$@\"\n")
        install.refresh_launcher(vdir)
        self.assertEqual(launcher.read_text(), install.launcher_script(vdir))


if __name__ == "__main__":
    unittest.main()
