import unittest

from mkw_star_tracker.rank import (
    PaceTracker, RaceStats, clamp, gp_rank, latest_finish_frame, projected_score, raw_race_score,
)

KRT = 6670  # Luigi Circuit 150cc


class RaceScoreTest(unittest.TestCase):
    def test_finish_at_krt_with_nothing_scores_zero(self):
        self.assertEqual(raw_race_score(RaceStats(frames=KRT), KRT), 0)

    def test_time_and_first_place_terms(self):
        # 25% faster than KRT, in 1st the whole race
        frames = int(KRT * 0.75)
        s = RaceStats(frames=frames, frames_in_first=frames)
        expected = int(1000.0 * (KRT - frames) / KRT) + frames * 150 // KRT
        self.assertEqual(raw_race_score(s, KRT), expected)

    def test_penalties_and_bonuses(self):
        s = RaceStats(frames=KRT, rocket_start=True, mini_turbos=10, item_hits=2,
                      offroad_frames=60, wall_hits=1, object_hits=1, falls=1,
                      wii_wheel=True, auto_drift=True, ai_bonus=7)
        # 25 + 20 + 10 - 20 - 20 - 30 - 70 + 10 + 25 + 7
        self.assertEqual(raw_race_score(s, KRT), -43)

    def test_offroad_is_per_frame_div_3(self):
        self.assertEqual(raw_race_score(RaceStats(frames=KRT, offroad_frames=5), KRT), -1)

    def test_time_term_is_single_precision_like_the_game(self):
        # Values from the game's own code run in an emulator (tools/check_rank.py):
        # double-precision math gives -8266 and -8804 here.
        from mkw_star_tracker.rank import time_term
        self.assertEqual(time_term(115022, 12412), -8267)
        self.assertEqual(time_term(149511, 15250), -8803)

    def test_game_rank_tables(self):
        # read from the game (RMCE01 0x8088BC50 / 0x8088BC68)
        from mkw_star_tracker.rank import PERF_THRESHOLDS, POINT_THRESHOLDS
        self.assertEqual(PERF_THRESHOLDS, (1000, 700, 400, 200, 0))
        self.assertEqual(POINT_THRESHOLDS, (60, 52, 40, 20))
        self.assertEqual(gp_rank(1000, 60), 0)
        self.assertEqual(gp_rank(999, 60), 1)
        self.assertEqual(gp_rank(-1, 0), 7)
        self.assertEqual(gp_rank(1000, 19), 4)

    def test_clamp(self):
        self.assertEqual(clamp(400), 250)
        self.assertEqual(clamp(-300), -50)
        self.assertEqual(clamp(100), 100)


class TargetTimeTest(unittest.TestCase):
    def test_latest_finish_hits_target_exactly(self):
        s = RaceStats(frames=600, frames_in_first=600, rocket_start=True)
        f = latest_finish_frame(s, KRT)
        self.assertIsNotNone(f)
        self.assertGreaterEqual(projected_score(s, KRT, f), 250)
        self.assertLess(projected_score(s, KRT, f + 1), 250)

    def test_impossible_returns_none(self):
        s = RaceStats(frames=6000, frames_in_first=0, falls=3)
        self.assertIsNone(latest_finish_frame(s, KRT))

    def test_penalty_moves_target_earlier(self):
        clean = RaceStats(frames=600, frames_in_first=600)
        hit = RaceStats(frames=600, frames_in_first=600, wall_hits=1)
        self.assertLess(latest_finish_frame(hit, KRT), latest_finish_frame(clean, KRT))


class GpRankTest(unittest.TestCase):
    def test_three_stars_needs_both(self):
        self.assertEqual(gp_rank(1000, 60), 0)
        self.assertEqual(gp_rank(999, 60), 1)
        self.assertEqual(gp_rank(1000, 57), 1)

    def test_lower_ranks(self):
        self.assertEqual(gp_rank(-200, 0), 7)
        self.assertEqual(gp_rank(700, 52), 2)


class PaceTrackerTest(unittest.TestCase):
    def test_slow_start_does_not_drag_projection(self):
        # first 0.3 laps at 3000 frames/lap (traffic), then 1800 frames/lap
        p = PaceTracker()
        t, c = 0, 1.0
        while c < 1.3:
            t += 6; c += 6 / 3000; p.add("r", t, c)
        while c < 2.6:
            t += 6; c += 6 / 1800; p.add("r", t, c)
        proj = p.project(t, c, 3)
        ideal = t + (4.0 - c) * 1800
        self.assertLess(abs(proj - ideal), 30)  # within half a second

    def test_needs_some_data(self):
        p = PaceTracker()
        p.add("r", 100, 1.06)
        self.assertIsNone(p.project(110, 1.07, 3))

    def test_new_race_resets(self):
        p = PaceTracker()
        for i in range(100):
            p.add("a", 100 + i * 6, 1.1 + i * 0.004)
        p.add("b", 50, 1.06)
        self.assertEqual(len(p.c), 1)

    def test_completion_spikes_do_not_swing_projection(self):
        """Bowser's Castle: completion jumps ahead or back for a frame or two."""
        def run(spikes):
            p = PaceTracker()
            t, c, projs = 0, 1.0, []
            while c < 3.5:
                t += 2; c += 2 / 2400
                raw = c
                if spikes and t % 600 in (0, 2):
                    raw = c + 1.4 if (t // 600) % 2 else c - 0.9   # a bogus reading
                p.add("r", t, raw)
                if c > 1.5:
                    projs.append(p.project(t, raw, 3))
            return projs
        clean, noisy = run(False), run(True)
        worst = max(abs(a - b) for a, b in zip(clean, noisy) if a and b)
        self.assertLess(worst, 30)   # under half a second, where it used to be whole laps

    def test_lasting_jump_back_is_accepted(self):
        """A respawn really puts you back: after a moment the tracker follows."""
        p = PaceTracker()
        t, c = 0, 1.0
        while c < 2.0:
            t += 2; c += 2 / 2400; p.add("r", t, c)
        c -= 0.25   # fell, respawned behind
        for _ in range(40):
            t += 2; c += 2 / 2400; p.add("r", t, c)
        self.assertAlmostEqual(p.completion(0), c, places=3)


if __name__ == "__main__":
    unittest.main()
