import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker.coursemap import racing_runs
from mkw_star_tracker.game import Snapshot, parse_rkg_header
from mkw_star_tracker.history import KEEP_RUNS, History, Recorder
from mkw_star_tracker.ttlines import LineRecorder, ghost_kind


def snap(**kw):
    b = dict(game_id="RMCE01", in_tt=True, course_id=8, stage=2, race_timer=100, lap_count=3)
    b.update(kw)
    return Snapshot(**b)


def rkg_header(minutes, seconds, ms, kind):
    t = minutes << 17 | seconds << 10 | ms
    h = bytearray(b"RKGD" + t.to_bytes(3, "big") + bytes(9))
    struct.pack_into(">H", h, 0x0C, (kind & 0x7F) << 2 | 0x0800)   # with the "compressed" bit set too
    return bytes(h)


class Header(unittest.TestCase):
    def test_type_and_time(self):
        self.assertEqual(parse_rkg_header(rkg_header(1, 29, 670, 0x25)), (0x25, 89670))
        self.assertEqual(parse_rkg_header(rkg_header(0, 59, 999, 0x26)), (0x26, 59999))

    def test_impossible_time(self):
        self.assertEqual(parse_rkg_header(rkg_header(1, 61, 0, 2))[1], 0)


class Kinds(unittest.TestCase):
    def test_from_the_ghost_type(self):
        self.assertEqual(ghost_kind(8, 0x25, 1), "staff")
        self.assertEqual(ghost_kind(8, 0x26, 1), "expert")
        self.assertEqual(ghost_kind(8, 0x02, 1), "wr")
        self.assertEqual(ghost_kind(8, 0x01, 1), "you")

    def test_from_the_time_when_the_type_says_nothing(self):
        self.assertEqual(ghost_kind(8, 0, 89670), "staff")    # Luigi Circuit staff times
        self.assertEqual(ghost_kind(8, 0, 79419), "expert")
        self.assertEqual(ghost_kind(8, 7, 71000), "ghost")


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Recording(unittest.TestCase):
    def drive(self, rec, n, ghost=True, drift=lambda i: 0, **kw):
        out = []
        for i in range(n):
            out += rec.update(snap(race_timer=100 + i * 6, pos=(i * 400.0, 10.0, 0.0), drift=drift(i),
                                   ghost_pos=(i * 400.0, 10.0, 50.0) if ghost else None,
                                   ghost_type=0x25, ghost_ms=89670, **kw))
        return out

    def finish(self, rec, ms=88000, **kw):
        return rec.update(snap(race_timer=999, finished=True, finish_ms=ms, pos=(9000.0, 0.0, 0.0),
                               ghost_pos=(8000.0, 10.0, 50.0), ghost_type=0x25, ghost_ms=89670, **kw))

    def test_a_finished_run_gives_your_run_and_the_ghosts(self):
        rec = LineRecorder(Clock())
        self.assertEqual(rec.update(snap(stage=1)), [])
        self.assertEqual(self.drive(rec, 20), [])
        out = self.finish(rec)
        kinds = {o[2]: o for o in out}
        self.assertEqual(set(kinds), {"you", "staff"})
        course, mirror, kind, ms, path, events = kinds["you"]
        self.assertEqual((course, mirror, ms, len(path)), (8, False, 88000, 20))
        self.assertEqual(path[1], (400, 10, 0, 106))   # each point keeps the race clock
        self.assertEqual(kinds["staff"][3], 89670)
        self.assertEqual(self.finish(rec), [])   # once only

    def test_mini_turbos_are_placed_where_they_fire(self):
        rec = LineRecorder(Clock())
        states = [0, 1, 1, 2, 2, 0, 1, 2, 3, 3, 1, 0] + [0] * 8
        self.drive(rec, 20, drift=lambda i: states[i])
        [mine] = [o for o in self.finish(rec) if o[2] == "you"]
        self.assertEqual(mine[5], [(130, "mt", 2000, 10, 0), (160, "smt", 4000, 10, 0)])

    def test_points_closer_than_a_step_are_dropped(self):
        rec = LineRecorder(Clock())
        for i in range(30):
            rec.update(snap(race_timer=100 + i, pos=(i * 10.0, 0.0, 0.0)))
        self.assertEqual(len(rec.mine.path), 1)

    def test_a_restart_starts_over(self):
        rec = LineRecorder(Clock())
        self.drive(rec, 15)
        rec.update(snap(race_timer=5, pos=(0.0, 0.0, 0.0)))
        self.assertEqual(len(rec.mine.path), 1)

    def test_no_ghost_no_ghost_run(self):
        rec = LineRecorder(Clock())
        self.drive(rec, 20, ghost=False)
        out = rec.update(snap(race_timer=999, finished=True, finish_ms=70000, pos=(9000.0, 0.0, 0.0)))
        self.assertEqual([o[2] for o in out], ["you"])

    def test_the_ghost_driving_on_after_you_finish_is_kept_at_the_next_run(self):
        clock = Clock()
        rec = LineRecorder(clock)
        self.drive(rec, 20)
        first = [o for o in self.finish(rec, 80000) if o[2] == "staff"][0]
        for i in range(10):   # the results screen: the ghost goes on to its finish line
            clock.t += 0.1
            rec.update(snap(stage=3, race_timer=4795, finished=True, finish_ms=80000,
                            ghost_pos=(8000.0 + 400 * (i + 1), 10.0, 50.0), ghost_type=0x25, ghost_ms=89670))
        out = rec.update(snap(stage=1, race_timer=0))
        self.assertEqual([o[2] for o in out], ["staff"])
        path = out[0][4]
        self.assertGreater(len(path), len(first[4]))
        self.assertEqual(path[-1][3], round(80000 / 1000 * 59.94) + round(1.0 * 59.94))   # frames go on from your finish


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = History(Path(self.tmp.name) / "h.db")
        self.addCleanup(self.h.close)

    def test_each_of_your_runs_is_kept(self):
        h = self.h
        for k, ms in enumerate((80000, 79000, 81000)):
            self.assertTrue(h.add_tt_run(8, False, "you", ms, [(k, 0, 0, 0)] * 9, [(5, "mt", 1, 2, 3)], 1000.0 + k))
        runs = h.tt_runs(8)
        self.assertEqual([r["ms"] for r in runs], [79000, 80000, 81000])   # fastest first
        self.assertEqual(runs[0]["events"], [[5, "mt", 1, 2, 3]])
        self.assertFalse(h.add_tt_run(8, False, "you", 80000, [(0, 0, 0, 0)] * 9, (), 1000.0))   # the same run again
        self.assertEqual(h.tt_runs(8, True), [])

    def test_your_old_runs_go_but_your_best_stays(self):
        h = self.h
        h.add_tt_run(8, False, "you", 70000, [(0, 0, 0, 0)] * 9, (), 1.0)
        for k in range(KEEP_RUNS + 5):
            h.add_tt_run(8, False, "you", 90000 + k, [(0, 0, 0, 0)] * 9, (), 10.0 + k)
        runs = h.tt_runs(8)
        self.assertEqual(len(runs), KEEP_RUNS + 1)
        self.assertEqual(runs[0]["ms"], 70000)
        self.assertNotIn(90000, [r["ms"] for r in runs])   # the oldest of the rest went

    def test_a_ghost_is_kept_once_and_its_longest_recording(self):
        h = self.h
        self.assertTrue(h.add_tt_run(8, False, "staff", 89670, [(0, 0, 0, 0)] * 10))
        self.assertFalse(h.add_tt_run(8, False, "staff", 89670, [(1, 1, 1, 1)] * 5))
        self.assertTrue(h.add_tt_run(8, False, "staff", 89670, [(2, 2, 2, 2)] * 12))
        [r] = h.tt_runs(8)
        self.assertEqual(len(r["path"]), 12)

    def test_lines_from_1_13_move_into_runs(self):
        p = Path(self.tmp.name) / "old.db"
        db = sqlite3.connect(p)
        db.execute("CREATE TABLE tt_lines (course INTEGER, mirror INTEGER, kind TEXT, finish_ms INTEGER, "
                   "recorded_at REAL, path TEXT, PRIMARY KEY (course, mirror, kind))")
        db.execute("INSERT INTO tt_lines VALUES (8, 0, 'you', 80000, 5.0, '[[1,2,3]]')")
        db.commit()
        db.close()
        h = History(p)
        self.addCleanup(h.close)
        [r] = h.tt_runs(8)
        self.assertEqual((r["kind"], r["ms"], r["path"], r["events"]), ("you", 80000, [[1, 2, 3]], []))
        self.assertEqual(h.db.execute("SELECT COUNT(*) FROM tt_lines").fetchone()[0], 0)

    def test_recorder_event(self):
        Recorder(self.h).handle([("tt_run", 3, False, "staff", 148237, [(1, 2, 3, 4)] * 9, [])])
        self.assertEqual(self.h.tt_runs(3)[0]["ms"], 148237)

    def test_map_shows_the_best_of_each_at_first(self):
        h = self.h
        for kind, ms in (("you", 80000), ("you", 82000), ("staff", 89670), ("expert", 79419), ("ghost", 70000), ("wr", 68000)):
            h.add_tt_run(8, False, kind, ms, [(0, 0, 0, 0)] * 9)
        runs = racing_runs(h, 8)
        self.assertEqual({r["kind"] for r in runs if r["show"]}, {"you", "expert", "wr"})
        self.assertEqual([r["ms"] for r in runs if r["show"] and r["kind"] == "you"], [80000])
        self.assertEqual([r["label"] for r in runs if r["kind"] == "you"], ["Your best", "Your run"])
        self.assertEqual(racing_runs(h, 9), [])


if __name__ == "__main__":
    unittest.main()
