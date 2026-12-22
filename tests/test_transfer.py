import io
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from mkw_star_tracker import savefile, transfer
from mkw_star_tracker.history import History


def fake_save(name="Tonda", flags=0x800) -> bytes:
    data = bytearray(savefile.SAVE_SIZE)
    data[:8] = savefile.MAGIC
    b = savefile.LICENSE_BASE
    data[b:b + 4] = b"RKPD"
    data[b + savefile.L_NAME:b + savefile.L_NAME + 2 * len(name)] = name.encode("utf-16-be")
    struct.pack_into(">II", data, b + 0x30, 0, flags)
    struct.pack_into(">i", data, b + savefile.L_RACES, 70)
    return bytes(data)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        for name, value in (("data_dir", lambda: self.root / "app"), ("dolphin_running", lambda: False)):
            p = mock.patch.object(transfer, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.save_path = self.root / "a" / "Wii" / "title" / "00010004" / "524d4345" / "data" / "rksys.dat"
        self.save_path.parent.mkdir(parents=True)
        self.save_path.write_bytes(fake_save())

    def history(self, name):
        h = History(self.root / name)
        self.addCleanup(h.close)   # Windows can't delete a folder with an open database in it
        return h


class Bundles(Base):
    def test_round_trip(self):
        h = self.history("a.db")
        b = transfer.unpack(transfer.pack(self.save_path, h.path))
        self.assertEqual(b.save, fake_save())
        self.assertEqual(b.title_hex, "524d4345")
        self.assertEqual(b.preview()["licenses"][0]["name"], "Tonda")
        self.assertTrue(b.history.startswith(b"SQLite format 3"))

    def test_rejects_what_isnt_a_save(self):
        for bad in (b"hello", b"PK\x03\x04junk"):
            with self.assertRaises(transfer.TransferError):
                transfer.unpack(bad)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("manifest.json", '{"kind": "star-tracker-save", "title_hex": "524d4345"}')
            z.writestr("rksys.dat", b"not a save")
        with self.assertRaises(transfer.TransferError):
            transfer.unpack(buf.getvalue())

    def test_rejects_a_tampered_save(self):
        data = transfer.pack(self.save_path, None)
        z = zipfile.ZipFile(io.BytesIO(data))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as out:
            out.writestr("manifest.json", z.read("manifest.json"))
            out.writestr("rksys.dat", fake_save("Other"))
        with self.assertRaisesRegex(transfer.TransferError, "damaged"):
            transfer.unpack(buf.getvalue())


class Install(Base):
    def test_backup_and_undo(self):
        incoming = transfer.unpack(transfer.pack(self.save_path, None))
        incoming.save = fake_save("New")
        target = self.root / "b" / "rksys.dat"
        target.parent.mkdir()
        target.write_bytes(fake_save("Old"))
        transfer.install(incoming, target)
        self.assertEqual(target.read_bytes(), fake_save("New"))
        self.assertTrue(transfer.can_undo())
        transfer.undo()
        self.assertEqual(target.read_bytes(), fake_save("Old"))

    def test_new_device_without_a_save(self):
        b = transfer.unpack(transfer.pack(self.save_path, None))
        target = transfer.target_path(b.title_hex, self.root / "fresh" / "Wii")
        with mock.patch.object(savefile, "find_saves", lambda extra=None: []):
            target = transfer.target_path(b.title_hex, self.root / "fresh" / "Wii")
        transfer.install(b, target)
        self.assertEqual(target.read_bytes(), b.save)
        transfer.undo()
        self.assertFalse(target.exists())

    def test_never_while_dolphin_runs(self):
        b = transfer.unpack(transfer.pack(self.save_path, None))
        with mock.patch.object(transfer, "dolphin_running", lambda: True):
            with self.assertRaisesRegex(transfer.TransferError, "Close Dolphin"):
                transfer.install(b, self.root / "x.dat")


class History_(Base):
    def cup(self, h, started, races):
        cid = h.db.execute("INSERT INTO cups (started_at, cup, engine_class, mirror, status) VALUES (?,?,?,?,?)",
                           (started, 1, 0, 0, "complete")).lastrowid
        for n in range(races):
            h.db.execute("INSERT INTO races (cup_id, race_number, course, finished_at, position, hidden_game) "
                         "VALUES (?,?,?,?,?,?)", (cid, n, 5, started + n, 1, 250))
        h.db.commit()

    def test_merge_adds_without_duplicates(self):
        mine, theirs = self.history("mine.db"), self.history("theirs.db")
        self.cup(mine, 100.0, 4)
        self.cup(theirs, 100.0, 4)       # the same cup on both
        self.cup(theirs, 200.0, 2)       # only on the other PC
        data = transfer._snapshot_db(theirs.path)
        self.assertEqual(transfer.merge_history(mine, data), 2)
        self.assertEqual(mine.db.execute("SELECT COUNT(*) FROM cups").fetchone()[0], 2)
        self.assertEqual(mine.db.execute("SELECT COUNT(*) FROM races").fetchone()[0], 6)
        self.assertEqual(transfer.merge_history(mine, data), 0)   # twice: nothing more

    def test_time_trial_runs_merge_once(self):
        mine, theirs = self.history("mine.db"), self.history("theirs.db")
        mine.add_tt_run(8, False, "you", 80000, [(0, 0, 0, 0)] * 9, (), 1.0)
        mine.add_tt_run(8, False, "staff", 89670, [(0, 0, 0, 0)] * 9)
        theirs.add_tt_run(8, False, "you", 80000, [(0, 0, 0, 0)] * 9, (), 1.0)   # the same run: once
        theirs.add_tt_run(8, False, "you", 79000, [(1, 1, 1, 1)] * 9, (), 2.0)   # another run: added
        theirs.add_tt_run(8, False, "staff", 89670, [(1, 1, 1, 1)] * 4)          # same ghost, shorter: mine stays
        theirs.add_tt_run(3, False, "expert", 131852, [(2, 2, 2, 2)] * 9)
        data = transfer._snapshot_db(theirs.path)
        transfer.merge_history(mine, data)
        transfer.merge_history(mine, data)
        runs = mine.tt_runs(8)
        self.assertEqual(sorted((r["kind"], r["ms"]) for r in runs), [("staff", 89670), ("you", 79000), ("you", 80000)])
        self.assertEqual([r for r in runs if r["kind"] == "staff"][0]["path"][0], [0, 0, 0, 0])
        self.assertEqual(mine.tt_runs(3)[0]["kind"], "expert")


class Network(unittest.TestCase):
    def test_send_and_receive_with_the_code(self):
        data = b"bundle bytes " * 1000
        share = transfer.Share(data, code="123456", seconds=20)
        self.addCleanup(share.close)
        self.assertEqual(transfer.receive("123 456", timeout=5), data)
        time.sleep(0.2)
        self.assertTrue(share.status["sent"])
        self.assertTrue(share.closed)                 # one receiver only

    def test_wrong_codes_close_it(self):
        share = transfer.Share(b"x", code="111111", seconds=20)
        self.addCleanup(share.close)
        import urllib.error
        import urllib.request
        for _ in range(transfer.MAX_TRIES):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{share.port}/stsave",
                                                              headers={"X-Code": "000000"}), timeout=3)
        time.sleep(0.3)
        self.assertTrue(share.closed)

    def test_unknown_code_finds_nobody(self):
        with self.assertRaisesRegex(transfer.TransferError, "No PC"):
            transfer.receive("999999", timeout=1.5)


if __name__ == "__main__":
    unittest.main()
