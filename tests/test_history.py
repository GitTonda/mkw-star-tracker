import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker.game import Snapshot
from mkw_star_tracker.history import History, Recorder
from mkw_star_tracker.rank import RaceStats
from mkw_star_tracker.view import Tracker


def snap(**kw):
    b = dict(game_id="RMCE01", in_gp=True, course_id=8, engine_class=2, cup_id=0,
             race_number=0, stage=2, position=1, lap_count=3)
    b.update(kw)
    return Snapshot(**b)


def play_race(t, k, total_before, delta, position=1, course=8, cup=0):
    """countdown -> finish -> game adds its score"""
    t.update(snap(race_number=k, stage=1, gp_rank_score=total_before, cup_id=cup, course_id=course))
    st = RaceStats(frames=5000, frames_in_first=4900, rocket_start=True, mini_turbos=20, wall_hits=1)
    t.update(snap(race_number=k, finished=True, position=position, gp_rank_score=total_before,
                  stats=st, cup_id=cup, course_id=course))
    t.update(snap(race_number=k, finished=True, position=position, gp_rank_score=total_before + delta,
                  stats=st, cup_id=cup, course_id=course))


class RecorderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = History(Path(self.tmp.name) / "h.db")
        self.r = Recorder(self.h, lambda: "Player")
        self.t = Tracker()

    def tearDown(self):
        self.h.close()
        self.tmp.cleanup()

    def pump(self):
        self.r.handle(self.t.drain_events(), "RMCE01")

    def test_full_cup_recorded_with_game_rank_formula(self):
        total = 0
        for k, delta in enumerate([250, 250, 250, 231]):
            play_race(self.t, k, total, delta)
            self.pump()
            total += delta
        cups = self.h.recent_cups()
        self.assertEqual(len(cups), 1)
        c = cups[0]
        self.assertEqual((c.status, c.hidden_total, c.points_total, c.final_rank), ("complete", 981, 60, 1))
        self.assertEqual([r.hidden for r in c.races], [250, 250, 250, 231])
        self.assertEqual(c.races[0].walls, 1)

    def test_abandoned_cup(self):
        play_race(self.t, 0, 0, 197)
        self.pump()
        self.t.update(snap(race_number=0, stage=1, cup_id=3))  # new cup started
        self.pump()
        c = self.h.recent_cups()[0]
        self.assertEqual((c.status, c.hidden_total), ("abandoned", 197))

    def test_course_stats(self):
        play_race(self.t, 0, 0, 250)
        play_race(self.t, 1, 250, 120, course=9)
        self.pump()
        stats = {s.course: s for s in self.h.course_stats()}
        self.assertEqual(stats[8].best, 250)
        self.assertEqual(stats[9].share_250, 0)
        self.assertEqual(stats[8].avg_loss["Walls"], 20)
        self.assertEqual(self.h.totals()["races"], 2)


if __name__ == "__main__":
    unittest.main()


class RaceSecondsTest(unittest.TestCase):
    def test_sums_race_frames_at_60fps(self):
        with tempfile.TemporaryDirectory() as d:
            h = History(Path(d) / "h.db")
            r, t = Recorder(h, lambda: "Player"), Tracker()
            self.assertEqual(h.race_seconds(), 0)
            for k in range(2):
                play_race(t, k, k * 250, 250)
                r.handle(t.drain_events(), "RMCE01")
            self.assertAlmostEqual(h.race_seconds(), 2 * 5000 / 60)
            h.close()
