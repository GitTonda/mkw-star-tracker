import unittest
from unittest import mock

from mkw_star_tracker import game as gamemod
from mkw_star_tracker.game import Snapshot
from mkw_star_tracker.hud import GOLD, GOOD, RACE, RESULT, HudModel
from mkw_star_tracker.rank import FPS
from mkw_star_tracker.timetrials import TIMES
from mkw_star_tracker.ttview import TTTracker, build, outcome, target
from mkw_star_tracker.view import BEHIND, DONE, OK, Tracker

LUIGI = 8
STAFF, UNLOCK, EXPERT = TIMES["Luigi Circuit"]


def snap(**kw):
    base = dict(game_id="RMCE01", in_tt=True, course_id=LUIGI, engine_class=2, stage=2, lap_count=3)
    base.update(kw)
    return Snapshot(**base)


def frames(ms):
    return round(ms / 1000 * FPS)


def drive(t, total_ms, best, until=4.0, step=0.02, hud=None, now=0.0):
    """Run a race at even pace that would finish in total_ms; return the last view."""
    per_lap = frames(total_ms) / 3
    c, v = 1.0, None
    while c < until:
        c = min(c + step, until)
        s = snap(race_timer=round((c - 1.0) * per_lap), race_completion=c)
        t.update(s, best)
        v = build(s, t)
        if hud is not None:
            now += 0.1
            hud.update(v, now)
    return v


class TargetTest(unittest.TestCase):
    def test_next_target(self):
        self.assertEqual(target(LUIGI, None), ("staff", STAFF, 0))
        self.assertEqual(target(LUIGI, STAFF - 1)[1], UNLOCK)
        self.assertEqual(target(LUIGI, EXPERT - 5), ("best", EXPERT - 5, 3))

    def test_outcomes(self):
        self.assertEqual(outcome(LUIGI, UNLOCK - 10, STAFF + 500)[:3], ("new best", "unlocked expert", DONE))
        self.assertEqual(outcome(LUIGI, STAFF - 10, STAFF + 500)[:3], ("new best", "beat staff", OK))
        self.assertEqual(outcome(LUIGI, STAFF + 100, STAFF + 500)[:3], ("new best", "−0.40 vs best", OK))
        self.assertEqual(outcome(LUIGI, STAFF + 920, STAFF + 500)[:3], ("slower", "+0.42 vs best", BEHIND))
        self.assertEqual(outcome(LUIGI, STAFF + 100, None)[1], "first time")


class RunTest(unittest.TestCase):
    def test_before_pace_shows_target(self):
        t = TTTracker()
        s = snap(stage=1)
        t.update(s, {})
        v = build(s, t)
        self.assertEqual((v.headline_label, v.sub), ("target", "vs staff"))
        self.assertTrue(v.header and v.tt)

    def test_margin_sign_and_colour(self):
        v = drive(TTTracker(), STAFF - 1000, {}, until=1.6)
        self.assertEqual((v.headline_label, v.status), ("spare", OK))
        self.assertAlmostEqual(v.slack_s, 1.0, delta=0.05)
        v = drive(TTTracker(), STAFF + 100, {}, until=1.6)
        self.assertEqual(v.headline_label, "short")
        self.assertEqual(v.status, "warn")
        v = drive(TTTracker(), STAFF + 2000, {}, until=1.6)
        self.assertEqual(v.status, BEHIND)

    def test_lap_flash(self):
        t = TTTracker()
        drive(t, STAFF - 900, {}, until=2.1)   # on pace for 0.9 s under the staff ghost
        seq, text, status = t.flash
        self.assertEqual(seq, 1)
        self.assertTrue(text.startswith("Lap 1 0:"), text)
        self.assertAlmostEqual(float(text.split()[-1].replace("−", "+").replace("+", "", 1)), 0.90, delta=0.06)
        self.assertEqual(status, OK)

    def test_finish(self):
        t, hud = TTTracker(), HudModel()
        drive(t, UNLOCK - 50, {LUIGI: STAFF + 300}, until=3.99, hud=hud)
        s = snap(race_timer=frames(UNLOCK), race_completion=4.0, finished=True, finish_ms=UNLOCK - 50)
        t.update(s, {LUIGI: UNLOCK - 50})   # the save already has the new time: the run still compares with the old
        v = build(s, t)
        self.assertEqual((v.headline_label, v.sub, v.status), ("new best", "unlocked expert", DONE))
        h = hud.update(v, 100.0)
        self.assertEqual((h.mode, h.state, h.flash), (RESULT, GOLD, "Expert unlocked"))

    def test_finish_seen_at_stage_3(self):
        t = TTTracker()
        drive(t, STAFF - 500, {}, until=3.95)
        s = snap(stage=3, race_timer=frames(STAFF), race_completion=4.0, finished=True, finish_ms=STAFF - 500)
        t.update(s, {})
        v = build(s, t)
        from mkw_star_tracker.timetrials import fmt
        self.assertEqual((v.headline, v.sub), (fmt(STAFF - 500), "beat staff"))
        self.assertEqual(len(t.laps), 3)
        t.update(snap(stage=3, race_timer=0, race_completion=4.0, finished=True), {})
        self.assertEqual(t.final_ms, STAFF - 500)   # the result stays on the results screen

    def test_finish_without_game_clock(self):
        t = TTTracker()
        drive(t, STAFF + 2000, {}, until=3.5)
        from mkw_star_tracker.rank import RaceStats
        t.update(snap(stage=3, race_timer=0, race_completion=4.0, finished=True,
                      stats=RaceStats(frames=frames(STAFF + 2000))), {})
        self.assertAlmostEqual(t.final_ms, STAFF + 2000, delta=20)

    def test_hud_race_states(self):
        hud = HudModel()
        v = drive(TTTracker(), STAFF - 1000, {}, until=1.6, hud=hud)
        h = hud.update(v, 100.0)
        self.assertEqual((h.mode, h.word, h.state, h.cup), (RACE, "spare", GOOD, ()))
        self.assertAlmostEqual(float(h.number), 1.0, delta=0.05)

    def test_restart_resets(self):
        t = TTTracker()
        drive(t, STAFF, {}, until=2.5)
        t.update(snap(race_timer=10, race_completion=1.01), {})
        self.assertEqual(t.laps, [])


class GameModeTest(unittest.TestCase):
    def _game(self, mode):
        d = mock.Mock()
        d.pid = 1
        d.game_id.return_value = "RMCE01"
        d.ptr.side_effect = gamemod.InvalidPointer(0)
        settings = bytearray(0x2C)
        settings[0x08:0x0C] = mode.to_bytes(4, "big")
        d.read.return_value = bytes(settings)
        g = gamemod.Game(d)
        return g, d

    def test_vs_is_ignored(self):
        g, d = self._game(1)
        d.ptr.side_effect = lambda a: 0x80001000
        s = g.snapshot()
        self.assertFalse(s.in_gp or s.in_tt)

    def test_tt_is_read(self):
        g, d = self._game(2)
        d.ptr.side_effect = lambda a: 0x80001000
        d.u8.return_value = 1
        d.u32.side_effect = lambda a: 0x80002000 if a == gamemod.RACE_MANAGER["RMCE01"] else 0   # a race is on
        reads = {0x2C: bytearray(0x2C), 0xC: bytes(0xC), 0x44: bytes(0x44), 0x1A: bytes(0x1A), 4: bytes(4), 12: bytes(12)}
        reads[0x2C][0x08:0x0C] = (2).to_bytes(4, "big")
        d.read.side_effect = lambda a, n: bytes(reads[n])
        s = g.snapshot()
        self.assertTrue(s.in_tt)
        self.assertFalse(s.in_gp)

    def test_menus_are_read_when_no_race_runs(self):
        g, d = self._game(0)
        d.ptr.side_effect = lambda a: 0x80001000
        d.u32.return_value = 0   # no RaceManager: the menus
        settings = bytearray(0x2C)
        settings[0x04:0x08] = (2).to_bytes(4, "big")     # 150cc
        settings[0x08:0x0C] = (0).to_bytes(4, "big")     # Grand Prix
        settings[0x20:0x24] = (0xFFFFFFFF).to_bytes(4, "big")   # no cup yet
        player = bytearray(0x10)
        player[0x08:0x0C] = (23).to_bytes(4, "big")      # Flame Runner
        player[0x0C:0x10] = (22).to_bytes(4, "big")      # Funky Kong
        d.read.side_effect = lambda a, n: bytes(settings if n == 0x2C else player)
        s = g.snapshot()
        self.assertTrue(s.in_menu)
        self.assertFalse(s.in_gp or s.in_tt)
        self.assertEqual((s.menu_mode, s.menu_class, s.menu_cup, s.menu_vehicle, s.menu_character), (0, 2, -1, 23, 22))



class MenuHoldTest(unittest.TestCase):
    def test_a_loading_screen_mid_cup_is_not_the_menus(self):
        from mkw_star_tracker.view import RaceResult, Session
        se = Session()
        se.dolphin = mock.Mock(hooked=True, pid=1, method="test")
        se.game_id = "RMCE01"
        se.tracker.cup_key = (5, 0, False)
        se.tracker.results[0] = RaceResult(0, 27, 1, 250)
        se.game = mock.Mock()
        se.game.snapshot.return_value = gamemod.Snapshot(game_id="RMCE01", in_menu=True)
        with mock.patch("mkw_star_tracker.view.time.monotonic", return_value=100.0):
            self.assertIsNone(se.poll().menu)        # race 1 -> 2: a loading screen
        with mock.patch("mkw_star_tracker.view.time.monotonic", return_value=104.0):
            self.assertIsNone(se.poll().menu)
        with mock.patch("mkw_star_tracker.view.time.monotonic", return_value=107.0):
            v = se.poll()                             # still gone after 6 s: the player quit
        self.assertEqual((v.menu["last"]["races"], v.menu["last"]["complete"]), (1, False))
        self.assertEqual(se.tracker.cup_closed, True)   # the quit cup is closed in history


class GpUntouchedTest(unittest.TestCase):
    def test_tt_does_not_touch_cup(self):
        from mkw_star_tracker.view import Session
        se = Session()
        se.dolphin = mock.Mock(hooked=True, pid=1, method="test")
        se.game_id = "RMCE01"
        se.tracker.cup_key = (0, 2, False)
        se.game = mock.Mock()
        se.game.snapshot.return_value = snap(stage=1)
        v = se.poll()
        self.assertTrue(v.tt and v.header)
        self.assertEqual(se.tracker.cup_key, (0, 2, False))
        self.assertEqual(se.tracker.drain_events(), [])


if __name__ == "__main__":
    unittest.main()
