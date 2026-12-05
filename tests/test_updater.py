import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from mkw_star_tracker import updater as u

PREFIX = u.DOWNLOAD_PREFIX


class Versions(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(u.is_newer("1.0.1", "1.0.0"))
        self.assertTrue(u.is_newer("v1.10.0", "1.9.9"))
        self.assertFalse(u.is_newer("1.0.0", "1.0.0"))
        self.assertFalse(u.is_newer("0.9", "1.0.0"))
        self.assertTrue(u.is_newer("1.0.0", "1.0.0-rc1"))
        self.assertFalse(u.is_newer("1.0.0-rc2", "1.0.0"))

    def test_asset_names(self):
        self.assertEqual(u.asset_name("windows", "v1.2.0"), "StarTracker-1.2.0-windows.zip")
        self.assertEqual(u.asset_name("managed", "1.2.0"), "mkw-star-tracker-1.2.0.zip")


class Releases(unittest.TestCase):
    def test_parse_keeps_only_project_downloads(self):
        rel = u.parse_release({
            "tag_name": "v2.0.0", "body": "notes", "html_url": "https://evil.example/x",
            "assets": [{"name": "SHA256SUMS", "browser_download_url": PREFIX + "v2.0.0/SHA256SUMS"},
                       {"name": "mkw-star-tracker-2.0.0.zip", "browser_download_url": "https://evil.example/a.zip"}],
        })
        self.assertEqual(rel.version, "2.0.0")
        self.assertEqual(list(rel.assets), ["SHA256SUMS"])
        self.assertEqual(rel.page, u.RELEASES_PAGE)

    def test_skips_prerelease_and_draft(self):
        self.assertIsNone(u.parse_release({"tag_name": "v2.0.0-rc1", "prerelease": True}))
        self.assertIsNone(u.parse_release({"tag_name": "v2.0.0", "draft": True}))

    def test_download_refuses_other_hosts(self):
        with self.assertRaises(u.UpdateError):
            u.download("https://evil.example/x.zip", Path("/nonexistent"))


def make_zip(path: Path, files: dict) -> None:
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)


class InstallFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        p = mock.patch.object(u, "install_root", lambda: self.root)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.pointed = []

    def point(self, kind, vdir):
        self.pointed.append(vdir.name)

    def test_checksum(self):
        self.assertEqual(u.expected_hash("abc  a.zip\nDEF *b.zip\n", "b.zip"), "def")
        with self.assertRaises(u.UpdateError):
            u.expected_hash("abc  a.zip\n", "b.zip")

    def test_mismatch_changes_nothing(self):
        z = self.root / "pkg.zip"
        make_zip(z, {"mkw_star_tracker/__init__.py": "x"})
        rel = u.Release("9.0.0", "", u.RELEASES_PAGE,
                        {"mkw-star-tracker-9.0.0.zip": PREFIX + "v9.0.0/mkw-star-tracker-9.0.0.zip",
                         "SHA256SUMS": PREFIX + "v9.0.0/SHA256SUMS"})

        def fake_download(url, dest, progress=None, timeout=30):
            Path(dest).write_bytes(z.read_bytes())
        with mock.patch.object(u, "_get", lambda url, timeout=15: b"0" * 64 + b"  mkw-star-tracker-9.0.0.zip\n"), \
                mock.patch.object(u, "download", fake_download):
            with self.assertRaises(u.UpdateError):
                u.fetch_and_unpack(rel, "managed")
        self.assertFalse((self.root / "versions" / "9.0.0").exists())

    def test_good_download_unpacks(self):
        z = self.root / "pkg.zip"
        make_zip(z, {"mkw_star_tracker/__init__.py": "x"})
        digest = hashlib.sha256(z.read_bytes()).hexdigest()
        rel = u.Release("9.0.0", "", u.RELEASES_PAGE,
                        {"mkw-star-tracker-9.0.0.zip": PREFIX + "a", "SHA256SUMS": PREFIX + "b"})
        with mock.patch.object(u, "_get", lambda url, timeout=15: f"{digest}  mkw-star-tracker-9.0.0.zip".encode()), \
                mock.patch.object(u, "download", lambda url, dest, progress=None: Path(dest).write_bytes(z.read_bytes())):
            vdir = u.fetch_and_unpack(rel, "managed")
        self.assertTrue((vdir / "mkw_star_tracker" / "__init__.py").exists())

    def test_zip_slip_refused(self):
        z = self.root / "bad.zip"
        make_zip(z, {"../escape.txt": "x"})
        with self.assertRaises(u.UpdateError):
            u.unpack(z, "1.0.0")
        self.assertFalse((self.root / "escape.txt").exists())

    def test_switch_prune_and_back(self):
        vd = self.root / "versions"
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            (vd / v).mkdir(parents=True)
        u.save_state({"current": "1.0.0"})
        u.switch_to("managed", "1.1.0", point=self.point)
        u.switch_to("managed", "1.2.0", point=self.point)
        self.assertEqual(u.load_state(), {"current": "1.2.0", "previous": "1.1.0"})
        u.prune()
        self.assertEqual(sorted(p.name for p in vd.iterdir() if p.is_dir()), ["1.1.0", "1.2.0"])
        u.switch_to("managed", "1.1.0", point=self.point)  # go back
        self.assertEqual(u.load_state()["current"], "1.1.0")
        self.assertEqual(self.pointed, ["1.1.0", "1.2.0", "1.1.0"])

    def test_switch_to_missing_version(self):
        with self.assertRaises(u.UpdateError):
            u.switch_to("managed", "5.0.0", point=self.point)

    def test_failed_start_goes_back(self):
        vd = self.root / "versions"
        for v in ("1.0.0", "1.1.0"):
            (vd / v).mkdir(parents=True)
        u.save_state({"current": "1.1.0", "previous": "1.0.0"})
        dead = mock.Mock()
        dead.poll.return_value, dead.returncode = 1, 1
        spawned = []

        def spawn(cmd, env, cwd):
            spawned.append(Path(cwd).name)
            return dead
        with mock.patch.object(u, "_spawn", spawn), \
                mock.patch("mkw_star_tracker.install.point_launcher", self.point):
            self.assertFalse(u.hand_over("managed", "1.1.0", "1.0.0", timeout=2))
        state = u.load_state()
        self.assertEqual((state["current"], state["bad"]), ("1.0.0", "1.1.0"))
        self.assertEqual(spawned, ["1.1.0", "1.0.0"])

    def test_healthy_start_keeps_new(self):
        vd = self.root / "versions"
        for v in ("1.0.0", "1.1.0"):
            (vd / v).mkdir(parents=True)
        u.save_state({"current": "1.1.0", "previous": "1.0.0", "healthy": "1.1.0"})
        alive = mock.Mock()
        alive.poll.return_value = None
        with mock.patch.object(u, "_spawn", lambda *a: alive):
            self.assertTrue(u.hand_over("managed", "1.1.0", "1.0.0", timeout=2))
        self.assertEqual(json.loads((vd / "state.json").read_text())["current"], "1.1.0")


if __name__ == "__main__":
    unittest.main()
