import http.client
import unittest
from pathlib import Path
from unittest import mock

from mkw_star_tracker import web


class Upload(unittest.TestCase):
    def setUp(self):
        self.bridge = web.Bridge()
        self.server = web.WebServer(self.bridge)
        self.server.start()

    def tearDown(self):
        self.server.stop()

    def post(self, path, body, ctype="application/octet-stream", host="127.0.0.1", name="My save.zip"):
        c = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        c.request("POST", path, body, {"Content-Type": ctype, "Host": host, "X-File-Name": name})
        r = c.getresponse()
        r.read()
        c.close()
        return r.status

    def test_a_file_is_streamed_to_disk_and_handed_to_the_app(self):
        data = bytes(range(256)) * 9000   # bigger than one chunk
        self.assertEqual(self.post("/api/upload/save", data), 200)
        cmd, body = self.bridge.commands.get_nowait()
        self.assertEqual((cmd, body["kind"]), ("upload", "save"))
        p = Path(body["path"])
        self.addCleanup(p.unlink, missing_ok=True)
        self.assertEqual(p.read_bytes(), data)
        self.assertTrue(p.name.endswith("My save.zip"))

    def test_odd_names_are_made_safe(self):
        self.assertEqual(self.post("/api/upload/pack", b"x", name="../../etc/passwd"), 200)
        _, body = self.bridge.commands.get_nowait()
        p = Path(body["path"])
        self.addCleanup(p.unlink, missing_ok=True)
        self.assertNotIn("/", p.name)
        self.assertEqual(p.parent, Path(body["path"]).parent)

    def test_refused(self):
        self.assertEqual(self.post("/api/upload/other", b"x"), 400)            # unknown kind
        self.assertEqual(self.post("/api/upload/save", b"x", ctype="application/json"), 415)
        self.assertEqual(self.post("/api/upload/save", b"x", host="evil.example"), 403)
        with mock.patch.dict(web.UPLOAD_MAX, {"save": 4}):
            self.assertEqual(self.post("/api/upload/save", b"12345"), 413)
        self.assertTrue(self.bridge.commands.empty())


if __name__ == "__main__":
    unittest.main()
