import unittest

from mkw_star_tracker import gamedata, picks
from mkw_star_tracker.krt import COURSE_NAMES

STARTERS = {"Mario", "Bowser", "Toad", "Flame Runner", "Mach Bike", "Flame Flyer", "Standard Kart L",
            "Bullet Bike", "Standard Kart S", "Wild Wing", "Wario Bike", "Offroader", "Standard Bike L",
            "Bit Bike", "Booster Seat", "Mini Beast", "Standard Bike S", "Standard Kart M", "Classic Dragster",
            "Sugarscoot", "Standard Bike M", "Baby Mario", "Baby Peach", "Koopa Troopa", "Luigi", "Peach",
            "Yoshi", "Wario", "Waluigi", "Donkey Kong"}


class Records(unittest.TestCase):
    def test_every_course_and_real_names(self):
        self.assertEqual(set(picks.RECORDS), set(COURSE_NAMES))
        for d, v in picks.RECORDS.values():
            self.assertIn(d, gamedata.CHARACTERS)
            self.assertIn(v, gamedata.VEHICLES)
            self.assertEqual(gamedata.CHARACTERS[d]["weight"], gamedata.VEHICLES[v]["weight"])


class Yours(unittest.TestCase):
    def test_record_setup_when_owned(self):
        p = picks.pick("Luigi Circuit", 2, STARTERS | {"Funky Kong", "Spear"})
        self.assertEqual((p["yours"], p["same"]), (["Funky Kong", "Spear"], True))

    def test_closest_owned_same_size(self):
        p = picks.pick("Luigi Circuit", 2, STARTERS)     # Funky Kong + Spear, both locked
        self.assertEqual(p["yours"], ["Bowser", "Flame Runner"])   # large inside bike, fastest large driver owned
        self.assertFalse(p["same"])

    def test_class_rules(self):
        p = picks.pick("Toad's Factory", 0, STARTERS)    # 50cc: karts only
        self.assertEqual(picks.VEHICLES[p["yours"][1]]["kind"], "kart")
        self.assertEqual(picks.VEHICLES[p["yours"][1]]["weight"], "L")
        p = picks.pick("Rainbow Road", 1, STARTERS)      # 100cc: bikes only
        self.assertEqual(p["kind"], "bike")
        p = picks.pick("Toad's Factory", 0, STARTERS | {"Bikes in 50cc"})
        self.assertEqual(p["yours"][1], "Flame Runner")

    def test_sizes_always_match(self):
        g = picks.guide({"items": [{"name": n, "unlocked": True} for n in STARTERS]})
        self.assertEqual(len(g), 32)
        for per in g.values():
            for p in per:
                d, v = p["yours"]
                self.assertEqual(gamedata.CHARACTERS[d]["weight"], gamedata.VEHICLES[v]["weight"], p)


if __name__ == "__main__":
    unittest.main()
