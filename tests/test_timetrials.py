import unittest

from mkw_star_tracker import timetrials
from mkw_star_tracker.krt import COURSE_NAMES
from tests.test_unlocks import lic


class Board(unittest.TestCase):
    def test_every_course_has_ordered_targets(self):
        self.assertEqual(set(timetrials.TIMES), set(COURSE_NAMES))
        for name, (staff, unlock, expert, wr) in timetrials.TIMES.items():
            self.assertTrue(staff > unlock > expert > wr, name)

    def test_levels_and_next_target(self):
        L = lic()
        L.time_trials.append(type("T", (), {"course": 0, "ms": 88675})())   # Mario Circuit (course id 0) 1:28.675
        b = timetrials.board(L)
        r = b["rows"][0]
        self.assertEqual((r["level"], r["next"]["name"], r["next"]["gap_ms"]), (3, "World record", 88675 - 80357))
        self.assertEqual(b["experts"], 1)
        self.assertEqual(b["next_expert"]["name"], "Funky Kong")   # Tiny Titan needs just 1
        self.assertIsNone(b["rows"][1]["ms"])

    def test_fmt(self):
        self.assertEqual(timetrials.fmt(88675), "1:28.675")
        self.assertEqual(timetrials.fmt(58907), "0:58.907")


if __name__ == "__main__":
    unittest.main()
