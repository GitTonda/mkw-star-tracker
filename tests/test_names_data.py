import os
import re
import unittest

from mkw_star_tracker import gamedata
from mkw_star_tracker.names_data import CHARACTERS, CUPS, ITEMS, COURSES, LANGS, VEHICLES

ART_JS = os.path.join(os.path.dirname(__file__), "..", "mkw_star_tracker", "webui", "art.js")


def art_courses():
    with open(ART_JS, encoding="utf-8") as f:
        src = f.read()
    m = re.search(r"const COURSES = \[(.*?)\];", src, re.S)
    return re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1))


class NamesData(unittest.TestCase):
    def assert_full(self, table, keys):
        for key in keys:
            self.assertIn(key, table)
            entry = table[key]
            self.assertEqual(set(entry), set(LANGS), key)
            for code, value in entry.items():
                self.assertIsInstance(value, str, (key, code))
                self.assertTrue(value.strip(), (key, code))

    def test_characters_cover_gamedata(self):
        self.assert_full(CHARACTERS, gamedata.CHARACTERS)

    def test_vehicles_cover_gamedata(self):
        self.assert_full(VEHICLES, gamedata.VEHICLES)

    def test_courses_cover_art_js(self):
        names = art_courses()
        self.assertEqual(len(names), 32)
        self.assert_full(COURSES, names)
        self.assertEqual(set(COURSES), set(names))

    def test_cups(self):
        self.assertEqual(set(CUPS), {"Mushroom", "Flower", "Star", "Special", "Shell", "Banana", "Leaf", "Lightning"})
        self.assert_full(CUPS, CUPS.keys())

    def test_items(self):
        self.assertEqual(len(ITEMS), 19)
        self.assert_full(ITEMS, ITEMS)

    def test_langs_labels(self):
        self.assertEqual(len(LANGS), 11)
        for code, label in LANGS.items():
            self.assertTrue(label.strip(), code)


if __name__ == "__main__":
    unittest.main()
