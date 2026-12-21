import unittest

from mkw_star_tracker.game import Snapshot
from mkw_star_tracker.rank import RaceStats
from mkw_star_tracker.rank import projected_finish_frame
from mkw_star_tracker.view import BEHIND, DONE, OK, WAITING, WARN, RaceResult, Tracker, build_view

LUIGI = 8  # KRT 150cc = 6670 frames


def snap(**kw):
    base = dict(game_id="RMCE01", in_gp=True, course_id=LUIGI, engine_class=2, cup_id=0,
                race_number=0, stage=2, position=1)
    base.update(kw)
    return Snapshot(**base)


def strong_finish():
    return RaceStats(frames=5000, frames_in_first=4900, rocket_start=True, mini_turbos=20)


class ViewTest(unittest.TestCase):
    def view(self, s, t=None):
        t = t or Tracker()
        t.update(s)
        return build_view(s, t), t

    def test_not_in_gp_waits(self):
        v, _ = self.view(Snapshot(game_id="RMCE01"))
        self.assertEqual(v.status, WAITING)

    def test_on_track_mid_race(self):
        v, _ = self.view(snap(stats=RaceStats(frames=600, frames_in_first=600)))
        self.assertEqual(v.status, OK)
        self.assertTrue(v.finish_by)

    def test_not_first_mid_race_warns(self):
        v, _ = self.view(snap(position=3, stats=RaceStats(frames=600)))
        self.assertEqual(v.status, WARN)

    def test_unreachable_still_shows_score(self):
        v, _ = self.view(snap(race_completion=3.5, stats=RaceStats(frames=6000, falls=4)))
        self.assertEqual(v.status, BEHIND)
        self.assertTrue(v.headline.startswith("-"))
        self.assertGreater(v.best_rank, 0)

    def test_finished_second_is_behind(self):
        v, _ = self.view(snap(position=2, finished=True, stats=strong_finish()))
        self.assertEqual(v.status, BEHIND)
        self.assertEqual(v.best_rank, 1)  # 57 points max -> 2 stars

    def test_finished_low_score_is_behind(self):
        v, _ = self.view(snap(finished=True, stats=RaceStats(frames=6500, frames_in_first=100)))
        self.assertEqual(v.status, BEHIND)
        self.assertTrue(v.rank_line)

    def test_score_stays_put_after_the_finish(self):
        """The number shown at the finish line doesn't change when the game adds its own."""
        t = Tracker()
        self.view(snap(stage=1, gp_rank_score=0), t)
        v1, _ = self.view(snap(finished=True, stats=strong_finish(), gp_rank_score=0), t)
        v2, _ = self.view(snap(finished=True, stats=strong_finish(), gp_rank_score=231), t)
        self.assertEqual(t.results[0].game_delta, 231)   # history still gets the game's number
        self.assertEqual((v2.headline, v2.status, v2.cup[0]), (v1.headline, v1.status, v1.cup[0]))

    def test_losses_stay_put_after_the_finish(self):
        """The CPU drives on after the finish: its wall hits mustn't show up as yours."""
        from mkw_star_tracker.hud import HudModel
        t, m = Tracker(), HudModel()
        self.view(snap(stage=1), t)
        st = strong_finish()
        v1, _ = self.view(snap(finished=True, stats=st), t)
        m.update(v1, 0)
        later = RaceStats(**{**st.__dict__, "wall_hits": st.wall_hits + 2})
        v2, _ = self.view(snap(finished=True, stats=later), t)
        self.assertEqual(v2.losses, v1.losses)
        self.assertNotIn("Wall", m.update(v2, 0.5).flash)

    def test_prior_failed_race_shows_rank_not_reset(self):
        t = Tracker()
        self.view(snap(stage=1), t)
        self.view(snap(finished=True, stats=RaceStats(frames=6500)), t)
        v, _ = self.view(snap(race_number=1, stage=2, stats=RaceStats(frames=60, frames_in_first=60)), t)
        self.assertEqual(v.cup[0][0], "fail")
        self.assertIn("Race 1 scored", v.rank_line)
        self.assertIn("best now", v.rank_line)

    def test_unobserved_prior_races_use_game_totals(self):
        v, _ = self.view(snap(race_number=2, stage=1, gp_points=30, gp_rank_score=480))
        self.assertIn("20 short", v.rank_line)
        v, _ = self.view(snap(race_number=2, stage=1, gp_points=30, gp_rank_score=500))
        self.assertEqual(v.rank_line, "")
        self.assertEqual(v.best_rank, 0)

    def test_last_race_good_is_done(self):
        v, _ = self.view(snap(race_number=3, finished=True, gp_points=60, gp_rank_score=750,
                              stats=strong_finish()))
        self.assertEqual(v.status, DONE)

    def test_pace_margin_positive_when_fast(self):
        # half the race done (completion 2.5 of 3 laps) in 2400 frames -> pace 4800
        v, _ = self.view(snap(race_completion=2.5, lap_count=3,
                              stats=RaceStats(frames=2400, frames_in_first=2400, rocket_start=True)))
        self.assertIsNotNone(v.margin)
        self.assertGreater(v.margin, 0)
        self.assertEqual(v.status, OK)

    def test_pace_margin_negative_when_slow(self):
        v, _ = self.view(snap(race_completion=2.5, lap_count=3,
                              stats=RaceStats(frames=3200, frames_in_first=0)))
        self.assertLess(v.margin, 0)
        self.assertEqual(v.status, BEHIND)

    def test_projection_waits_for_progress(self):
        self.assertIsNone(projected_finish_frame(100, 1.1, 3))
        self.assertEqual(projected_finish_frame(1000, 2.5, 3), 2000)

    def test_best_rank_uses_game_formula(self):
        # 3 races at 250 + a 200 race, all wins -> hidden 950, points 60 -> 2 stars
        v, _ = self.view(snap(race_number=3, stage=1, gp_points=45, gp_rank_score=750))
        self.assertEqual(v.best_rank, 0)
        t = Tracker()
        self.view(snap(race_number=3, stage=1, gp_points=45, gp_rank_score=750), t)
        v, _ = self.view(snap(race_number=3, finished=True, gp_points=45, gp_rank_score=750,
                              stats=RaceStats(frames=6000, frames_in_first=6000)), t)
        self.assertEqual(v.best_rank, 1)
        self.assertIn("2 stars", v.rank_line)

    def test_detects_wheel_and_auto_drift_bonus(self):
        t = Tracker()
        s0 = snap(stage=1, gp_rank_score=0)
        t.update(s0)
        fin = snap(finished=True, gp_rank_score=0, stats=RaceStats(frames=6000, frames_in_first=3000))
        t.update(fin)
        calc = t.results[0].raw_base
        t.update(snap(finished=True, gp_rank_score=calc + 25, stats=fin.stats))
        self.assertEqual(t.input_bonus, 25)


    def test_cup_started_over_mid_cup_is_abandoned(self):
        """A Grand Prix restarted from race 1 (a save state, or a restart code) mid-cup: the races
        so far end up in history as an abandoned cup and the new run starts clean."""
        t = Tracker()
        for race in (0, 1):
            start = race * 300
            t.update(snap(race_number=race, stage=1, gp_rank_score=start))
            t.update(snap(race_number=race, finished=True, gp_rank_score=start + 300, stats=strong_finish()))
        t.update(snap(race_number=2, stage=2, gp_rank_score=600))
        t.drain_events()
        t.update(snap(race_number=0, stage=1, gp_rank_score=0, gp_points=0))
        self.assertIn(("cup_abandoned",), t.drain_events())
        self.assertEqual(t.results, {})
        t.update(snap(race_number=0, finished=True, gp_rank_score=300, stats=strong_finish()))
        self.assertEqual([e[0] for e in t.drain_events()], ["race_done"])

if __name__ == "__main__":
    unittest.main()
