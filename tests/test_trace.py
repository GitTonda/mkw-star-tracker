import math
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker.coursemap import build
from mkw_star_tracker.game import Snapshot
from mkw_star_tracker.history import History, Recorder
from mkw_star_tracker.rank import RaceStats
from mkw_star_tracker.trace import Event, RaceTrace, describe, hotspots
from mkw_star_tracker.view import Tracker


def snap(t, walls=0, hits=0, falls=0, offroad=0, position=1, stage=2, finished=False, pos=True):
    """A kart going round a circle: one lap every 100 ticks."""
    a = t / 100 * 2 * math.pi
    s = Snapshot(game_id="RMCE01", in_gp=True, course_id=8, engine_class=0, cup_id=0, race_number=0,
                 stage=stage, race_timer=t * 6 + 1, race_completion=1 + t / 100, position=position,
                 finished=finished)
    s.stats = RaceStats(frames=t * 6, wall_hits=walls, object_hits=hits, falls=falls, offroad_frames=offroad)
    s.pos = (10000 * math.cos(a), 0.0, 10000 * math.sin(a)) if pos else None
    return s


class Trace(unittest.TestCase):
    def test_counters_become_placed_events(self):
        tr = RaceTrace()
        for t in range(300):
            tr.add(snap(t, walls=1 if t >= 25 else 0, hits=1 if t >= 50 else 0, falls=1 if t >= 130 else 0,
                        offroad=max(0, min(t - 200, 10)) * 6, position=2 if t >= 260 else 1))
        tr.finish()
        kinds = [(e.kind, e.lap, e.points) for e in tr.events]
        self.assertEqual(kinds, [("wall", 1, 20), ("hit", 1, 30), ("fall", 2, 70), ("offroad", 3, 20), ("first", 3, 0)])
        wall = tr.events[0]
        self.assertAlmostEqual(math.atan2(wall.z, wall.x), 2 * math.pi * 25 / 100, places=3)  # placed at tick 25
        fall = tr.events[2]  # placed a tick before it was noticed
        self.assertAlmostEqual(math.atan2(fall.z, fall.x) % (2 * math.pi), 2 * math.pi * 29 / 100, places=3)
        self.assertGreater(len(tr.path), 50)

    def test_no_position_no_trace(self):
        tr = RaceTrace()
        for t in range(50):
            tr.add(snap(t, walls=t // 10, pos=False))
        self.assertTrue(tr.finish().empty)
        self.assertEqual(tr.events, [])

    def test_round_trip(self):
        e = Event("offroad", 12.4, -3.6, 2, 15, 45)
        self.assertEqual(Event.from_list(e.as_list()), Event("offroad", 12, -4, 2, 15, 45))


class Hotspots(unittest.TestCase):
    def test_groups_nearby_events_worst_first(self):
        races = [[Event("wall", 100 + i, 0, 2, 20)] for i in range(5)] + [[Event("fall", 9000, 9000, 1, 70)]]
        hs = hotspots(races)
        self.assertEqual([(h.main, h.points, h.races) for h in hs], [("wall", 100, 5), ("fall", 70, 1)])
        self.assertEqual(describe(hs[0], 6), "Walls cost 100 here, in 5 of 6 races (mostly lap 2).")
        self.assertEqual(hotspots([]), [])


class EndToEnd(unittest.TestCase):
    def test_race_to_map(self):
        with tempfile.TemporaryDirectory() as d:
            h = History(Path(d) / "h.db")
            rec, tr = Recorder(h), Tracker()
            tr.update(snap(0, stage=1))
            for t in range(1, 300):
                tr.update(snap(t, walls=1 if t >= 40 else 0))
                rec.handle(tr.drain_events())
            fin = snap(300, walls=1, finished=True)
            fin.gp_rank_score = 230
            tr.update(fin)
            rec.handle(tr.drain_events())
            m = build(h, 8)
            self.assertEqual((m["races"], m["course"]), (1, "Luigi Circuit"))
            self.assertEqual([e[0] for e in m["events"]], ["wall"])
            self.assertEqual(m["hotspots"][0]["label"], "Walls")
            self.assertEqual(h.mapped_courses(), {(8, False): 1})
            self.assertEqual(build(h, 9)["races"], 0)
            h.close()


if __name__ == "__main__":
    unittest.main()
