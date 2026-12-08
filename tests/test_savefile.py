import struct
import unittest
from pathlib import Path

from mkw_star_tracker import savefile as sf


def make_save(name="Player", vr=7123, cups=(), tt=()):
    d = bytearray(sf.SAVE_SIZE)
    d[:8] = sf.MAGIC
    b = sf.LICENSE_BASE  # slot 0 only
    d[b:b + 4] = b"RKPD"
    d[b + sf.L_NAME:b + sf.L_NAME + 20] = name.encode("utf-16-be").ljust(20, b"\0")
    struct.pack_into(">H", d, b + sf.L_VR, vr)
    struct.pack_into(">i", d, b + sf.L_RACES, 12)
    struct.pack_into(">i", d, b + sf.L_FIRSTS, 9)
    for cls, cup, trophy, rank in cups:
        o = b + sf.L_CUPS + (cls * 8 + cup) * sf.CUP_STRIDE
        d[o + 0x4F] = trophy << 6
        d[o + 0x51] = 0xB0 | rank          # upper nibble: unrelated packed data
        d[o + 0x52] = 0x80
    for course, (m, s, ms) in tt:
        o = b + sf.L_TT_BEST + course * 0x60 + 0x4C
        d[o:o + 3] = ((m << 17) | (s << 10) | ms).to_bytes(3, "big")
    return bytes(d)


class ParseTest(unittest.TestCase):
    def test_license_fields(self):
        lic = sf.parse(make_save()).licenses[0]
        self.assertEqual((lic.name, lic.vr, lic.races, lic.firsts), ("Player", 7123, 12, 9))

    def test_empty_slots_skipped(self):
        self.assertEqual(len(sf.parse(make_save()).licenses), 1)

    def test_cup_bits(self):
        lic = sf.parse(make_save(cups=[(2, 6, 1, 0), (0, 0, 0, 3)])).licenses[0]
        leaf = lic.cup(2, 6)
        self.assertEqual((leaf.completed, sf.TROPHIES[leaf.trophy], sf.RANKS[leaf.rank]),
                         (True, "silver", "3 stars"))
        self.assertTrue(leaf.three_stars)
        self.assertEqual(sf.RANKS[lic.cup(0, 0).rank], "A")
        self.assertFalse(lic.cup(1, 1).completed)
        self.assertEqual(lic.three_star_count, 1)

    def test_time_trial_time(self):
        # save course ids (the game's own order): 0 Luigi Circuit, 4 Mario Circuit, 0x18 GCN Peach Beach
        lic = sf.parse(make_save(tt=[(0, (1, 9, 512)), (4, (1, 30, 0)), (0x18, (1, 31, 456))])).licenses[0]
        self.assertEqual([(t.course, t.ms) for t in lic.time_trials], [(8, 69512), (0, 90000), (16, 91456)])
        self.assertEqual(sorted(sf.TT_SLOTS), list(range(32)))

    def test_rejects_other_files(self):
        with self.assertRaises(sf.SaveError):
            sf.parse(b"nope" * 100)


class RealSaveTest(unittest.TestCase):
    """Smoke test against the save on this machine, if there is one."""

    def test_real_save_parses(self):
        saves = sf.find_saves()
        if not saves:
            self.skipTest("no rksys.dat on this machine")
        save = sf.load(saves[0])
        self.assertTrue(save.licenses)
        lic = save.licenses[0]
        self.assertEqual(sum(lic.course_races), lic.races)


if __name__ == "__main__":
    unittest.main()
