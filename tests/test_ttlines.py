import struct
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker.coursemap import racing_lines
from mkw_star_tracker.game import Snapshot, parse_rkg_header
from mkw_star_tracker.history import History, Recorder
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


class Recording(unittest.TestCase):
    def drive(self, rec, n, ghost=True, **kw):
        out = []
        for i in range(n):
            out += rec.update(snap(race_timer=100 + i, pos=(i * 400.0, 10.0, 0.0),
                                   ghost_pos=(i * 400.0, 10.0, 50.0) if ghost else None,
                                   ghost_type=0x25, ghost_ms=89670, **kw))
        return out

    def test_a_finished_run_gives_your_line_and_the_ghosts(self):
        rec = LineRecorder()
        self.assertEqual(rec.update(snap(stage=1)), [])
        self.assertEqual(self.drive(rec, 20), [])
        out = rec.update(snap(race_timer=200, finished=True, finish_ms=88000, pos=(9000.0, 0.0, 0.0),
                              ghost_pos=(8000.0, 10.0, 50.0), ghost_type=0x25, ghost_ms=89670))
        kinds = {o[2]: o for o in out}
        self.assertEqual(set(kinds), {"you", "staff"})
        course, mirror, kind, ms, path = kinds["you"]
        self.assertEqual((course, mirror, ms, len(path)), (8, False, 88000, 20))
        self.assertEqual(path[1], (400, 10, 0))
        self.assertEqual(kinds["staff"][3], 89670)
        self.assertEqual(rec.update(snap(race_timer=210, finished=True, finish_ms=88000)), [])   # once only

    def test_points_closer_than_a_step_are_dropped(self):
        rec = LineRecorder()
        for i in range(30):
            rec.update(snap(race_timer=100 + i, pos=(i * 10.0, 0.0, 0.0)))
        self.assertEqual(len(rec.mine), 1)

    def test_a_restart_starts_over(self):
        rec = LineRecorder()
        self.drive(rec, 15)
        rec.update(snap(race_timer=5, pos=(0.0, 0.0, 0.0)))
        self.assertEqual(len(rec.mine), 1)

    def test_no_ghost_no_ghost_line(self):
        rec = LineRecorder()
        self.drive(rec, 20, ghost=False)
        out = rec.update(snap(race_timer=200, finished=True, finish_ms=70000, pos=(9000.0, 0.0, 0.0)))
        self.assertEqual([o[2] for o in out], ["you"])

    def test_the_ghost_driving_on_after_you_finish_is_kept_at_the_next_run(self):
        rec = LineRecorder()
        self.drive(rec, 20)
        out = rec.update(snap(race_timer=200, finished=True, finish_ms=80000, pos=(9000.0, 0.0, 0.0),
                              ghost_pos=(8000.0, 10.0, 50.0), ghost_type=0x25, ghost_ms=89670))
        first = [o for o in out if o[2] == "staff"][0]
        for i in range(10):   # the results screen: the ghost goes on to its finish line
            rec.update(snap(stage=3, race_timer=200, finished=True, finish_ms=80000,
                            ghost_pos=(8000.0 + 400 * (i + 1), 10.0, 50.0), ghost_type=0x25, ghost_ms=89670))
        out = rec.update(snap(stage=1, race_timer=0))
        self.assertEqual([o[2] for o in out], ["staff"])
        self.assertGreater(len(out[0][4]), len(first[4]))


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = History(Path(self.tmp.name) / "h.db")
        self.addCleanup(self.h.close)

    def test_keeps_the_fastest_and_the_most_complete(self):
        h = self.h
        self.assertTrue(h.add_tt_line(8, False, "you", 80000, [(0, 0, 0)] * 10))
        self.assertFalse(h.add_tt_line(8, False, "you", 81000, [(1, 1, 1)] * 10))   # slower
        self.assertTrue(h.add_tt_line(8, False, "you", 79000, [(2, 2, 2)] * 5))
        self.assertFalse(h.add_tt_line(8, False, "you", 79000, [(3, 3, 3)] * 5))   # same, no longer
        self.assertTrue(h.add_tt_line(8, False, "you", 79000, [(4, 4, 4)] * 6))
        got = h.tt_lines(8)
        self.assertEqual(got["you"]["ms"], 79000)
        self.assertEqual(got["you"]["path"][0], [4, 4, 4])
        self.assertEqual(h.tt_lines(8, True), {})

    def test_recorder_event(self):
        Recorder(self.h).handle([("tt_line", 3, False, "staff", 148237, [(1, 2, 3)] * 9)])
        self.assertEqual(self.h.tt_lines(3)["staff"]["ms"], 148237)

    def test_map_shows_up_to_three_lines(self):
        h = self.h
        for kind, ms in (("you", 80000), ("staff", 89670), ("expert", 79419), ("ghost", 70000), ("wr", 68000)):
            h.add_tt_line(8, False, kind, ms, [(0, 0, 0)] * 9)
        lines = racing_lines(h, 8)
        self.assertEqual([ln["kind"] for ln in lines], ["you", "expert", "wr"])
        self.assertEqual(lines[0]["label"], "Your best")
        self.assertEqual(racing_lines(h, 9), [])


if __name__ == "__main__":
    unittest.main()
