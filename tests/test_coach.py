import unittest

from mkw_star_tracker.coach import CUP_COURSES, milestones, next_target
from mkw_star_tracker.history import CourseStats, CupSummary, RaceRow
from mkw_star_tracker.savefile import CupRecord, License


def lic(overrides=None):
    """License with every cup unplayed except the (cls, cup) -> (rank, trophy) overrides."""
    overrides = overrides or {}
    cups = []
    for k in range(4):
        for c in range(8):
            if (k, c) in overrides:
                rank, trophy = overrides[(k, c)]
                cups.append(CupRecord(k, c, True, trophy, rank))
            else:
                cups.append(CupRecord(k, c, False, 3, 8))
    return License(0, "Test", "", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, cups=cups)


def race(n, course, hidden, position=1, walls=0, hits=0, falls=0, offroad=0):
    return RaceRow(n, course, position, 15, hidden, None, 0, 0, walls, hits, falls, offroad,
                   0, 0, False, 0)


def cup(id_, t, cup_i, cls, hiddens, positions=None, mirror=False):
    positions = positions or [1] * len(hiddens)
    courses = CUP_COURSES[cup_i]
    races = [race(i, courses[i], h, p) for i, (h, p) in enumerate(zip(hiddens, positions))]
    return CupSummary(id_, t, cup_i, cls, mirror, "complete", None, None, None, races)


def stats(course, cls, **loss):
    base = {"Walls": 0.0, "Hits": 0.0, "Falls": 0.0, "Off-road": 0.0}
    base.update(loss)
    return CourseStats(course, cls, 4, 250, 200.0, 0.5, base)


class NextTargetTest(unittest.TestCase):
    def test_two_star_beats_e_rank(self):
        l = lic({(1, 2): (7, 3), (0, 6): (1, 0)})
        t = next_target(l, [], [])
        self.assertEqual((t["cls"], t["cup"]), (0, 6))
        self.assertEqual(t["name"], "Leaf Cup 50cc")
        self.assertEqual(t["saved_rank"], 1)

    def test_skips_three_star_cups(self):
        l = lic({(0, 6): (0, 0), (2, 3): (2, 1)})
        t = next_target(l, [], [])
        self.assertEqual((t["cls"], t["cup"]), (2, 3))

    def test_none_when_everything_is_three_stars(self):
        l = lic({(k, c): (0, 0) for k in range(4) for c in range(8)})
        self.assertIsNone(next_target(l, [], []))

    def test_history_breaks_ties(self):
        l = lic({(0, 6): (1, 0), (0, 4): (1, 0)})
        hist = [cup(1, 100, 4, 0, [250, 240, 230, 220]),
                cup(2, 200, 6, 0, [250, 250, 250, 240])]
        t = next_target(l, hist, [])
        self.assertEqual(t["cup"], 6)
        self.assertIn("3 of 4", t["reason"])
        self.assertIn("10 points short", t["reason"])

    def test_tip_names_course_and_leak(self):
        l = lic({(0, 6): (1, 0)})
        hist = [cup(1, 100, 6, 0, [180, 250, 250, 240])]
        cs = [stats(21, 0, **{"Off-road": 121.4, "Walls": 20.0}),
              stats(30, 0, Falls=70.0),
              stats(21, 1, Walls=300.0),     # other class: ignored
              stats(8, 0, Hits=500.0)]       # other cup: ignored
        t = next_target(l, hist, cs)
        self.assertEqual(t["course"], 21)
        self.assertEqual(t["leak"], "off-road")
        self.assertEqual(t["leak_pts"], 121.4)
        self.assertEqual(t["tip"], "On DS Desert Hills off-road costs you about 121 a race. "
                                   "Stay on the track and this cup is yours.")

    def test_plural_leak_wording(self):
        l = lic({(0, 6): (1, 0)})
        hist = [cup(1, 100, 6, 0, [180, 250, 250, 240])]
        t = next_target(l, hist, [stats(17, 0, Walls=40.0)])
        self.assertTrue(t["tip"].startswith("On GCN Mario Circuit walls cost you about 40 a race."))

    def test_falls_back_without_history(self):
        l = lic({(0, 6): (1, 0)})
        cs = [stats(21, 0, **{"Off-road": 121.0})]
        t = next_target(l, [], cs)
        self.assertEqual(t["tip"], "You have 2 stars here already; one cleaner run does it.")
        self.assertIsNone(t["course"])
        self.assertIsNone(t["leak"])
        self.assertIsNone(t["leak_pts"])

    def test_prefers_recently_played_class(self):
        l = lic({(0, 6): (1, 0), (2, 6): (1, 0)})
        hist = [cup(1, 100, 0, 2, [200])]
        t = next_target(l, hist, [])
        self.assertEqual((t["cls"], t["cup"]), (2, 6))

    def test_mirror_history_maps_to_mirror_class(self):
        l = lic({(3, 5): (1, 0), (2, 5): (1, 0)})
        hist = [cup(1, 100, 5, 2, [250, 250, 250, 200], mirror=True)]
        cs = [stats(18, 2, Falls=140.0)]
        t = next_target(l, hist, cs)
        self.assertEqual((t["cls"], t["name"]), (3, "Banana Cup Mirror"))
        self.assertEqual(t["leak"], "falls")


class MilestonesTest(unittest.TestCase):
    def by_id(self, l, hist):
        return {m["id"]: m for m in milestones(l, hist)}

    def test_streak_resets_on_bad_race(self):
        hist = [cup(1, 100, 0, 0, [250, 250, 250, 250]),
                cup(2, 200, 1, 0, [249, 250, 250, 250]),
                cup(3, 300, 2, 0, [250, 250, 250, 250], positions=[1, 2, 1, 1])]
        m = self.by_id(lic(), hist)["clean_streak_5"]
        self.assertEqual(m["progress"], 4)
        self.assertFalse(m["earned"])

    def test_streak_spans_cups_in_time_order(self):
        hist = [cup(2, 200, 1, 0, [250, 250, 250, 250]),   # newer first, like recent_cups()
                cup(1, 100, 0, 0, [200, 250, 250, 250])]
        m = self.by_id(lic(), hist)["clean_streak_5"]
        self.assertTrue(m["earned"])
        self.assertEqual(m["progress"], 5)

    def test_progress_values(self):
        l = lic({**{(1, c): (0, 0) for c in range(5)},
                 **{(1, c): (3, 0) for c in range(5, 8)},
                 (2, 0): (0, 0)})
        hist = [cup(i, i, 0, 0, [250, 250, 100, 250]) for i in range(5)]
        m = self.by_id(l, hist)
        self.assertEqual((m["first_three_star"]["progress"], m["first_three_star"]["earned"]), (1, True))
        self.assertEqual((m["races_250_10"]["progress"], m["races_250_10"]["earned"]), (10, True))
        self.assertEqual((m["class_all_gold"]["progress"], m["class_all_gold"]["earned"]), (8, True))
        self.assertEqual((m["class_all_three_star"]["progress"], m["class_all_three_star"]["goal"]), (5, 8))
        self.assertFalse(m["class_all_three_star"]["earned"])
        self.assertEqual((m["races_tracked_100"]["progress"], m["races_tracked_100"]["goal"]), (20, 100))
        self.assertEqual(m["clean_streak_5"]["progress"], 3)

    def test_empty(self):
        for m in milestones(lic(), []):
            self.assertFalse(m["earned"])
            self.assertEqual(m["progress"], 0)
            self.assertTrue(m["title"] and m["desc"].endswith("."))


if __name__ == "__main__":
    unittest.main()
