import struct
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker import names


def sysconf(lang: int) -> bytes:
    """A minimal SYSCONF with one entry, IPL.LNG (type 3 = byte, name length 7)."""
    entry = bytes([(3 << 5) | 6]) + b"IPL.LNG" + bytes([lang])
    head = b"SCv0" + struct.pack(">H", 1) + struct.pack(">H", 8)   # the entry starts right after
    return head + entry + bytes(64)


class NamesTest(unittest.TestCase):
    def test_language_follows_the_game(self):
        self.assertEqual(names.auto_lang("RMCE01", None), "en_us")
        self.assertEqual(names.auto_lang("RMCE01", 3), "fr_ca")
        self.assertEqual(names.auto_lang("RMCP01", 5), "it")
        self.assertEqual(names.auto_lang("RMCP01", 1), "en_eu")
        self.assertEqual(names.auto_lang("RMCJ01", 1), "ja")
        self.assertEqual(names.resolve("de", "RMCE01", None), "de")
        self.assertEqual(names.resolve("auto", "RMCP01", 2), "de")

    def test_wii_language_from_sysconf(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "SYSCONF"
            p.write_bytes(sysconf(5))
            self.assertEqual(names.wii_language(p), 5)
            p.write_bytes(b"nope")
            self.assertIsNone(names.wii_language(p))
            self.assertIsNone(names.wii_language(Path(d) / "missing"))

    def test_spear_is_torpedo_on_pal(self):
        self.assertEqual(names.show("vehicle", "Spear", "en_us"), "Spear")
        self.assertEqual(names.show("vehicle", "Spear", "en_eu"), "Torpedo")
        self.assertEqual(names.table("en_eu")["vehicle"]["Spear"], "Torpedo")
        self.assertNotIn("Mario", names.table("en_eu")["character"])   # only names that differ

    def test_ids(self):
        self.assertEqual(names.character_name(22), "Funky Kong")
        self.assertEqual(names.vehicle_name(23), "Flame Runner")
        self.assertEqual(names.character_name(25), "Mii Outfit A")
        self.assertIsNone(names.vehicle_name(99))
        from mkw_star_tracker.gamedata import CHARACTERS, VEHICLES
        self.assertEqual(set(names.VEHICLE_IDS), set(VEHICLES))
        self.assertLessEqual(set(names.CHARACTER_IDS), set(CHARACTERS))


if __name__ == "__main__":
    unittest.main()
