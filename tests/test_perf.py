import unittest

from mkw_star_tracker.perf import SpeedMeter, measure


def run(seconds, rate_at, step=0.1, fps=59.94):
    """Samples every `step` s; rate_at(t) is the share of full speed at time t (0 = paused)."""
    out, t, f = [], 0.0, 0.0
    while t <= seconds:
        out.append((t, int(f)))
        f += fps * step * rate_at(t)
        t += step
    return out


class Speed(unittest.TestCase):
    def test_full_speed(self):
        s = measure(run(60, lambda t: 1.0))
        self.assertGreater(s.avg, 99)
        self.assertEqual((s.dips, round(s.slow_share)), (0, 0))

    def test_a_stall_is_a_dip(self):
        s = measure(run(60, lambda t: 0.6 if 20 <= t < 23 else 1.0))
        self.assertEqual(s.dips, 1)
        self.assertLess(s.worst, 70)
        self.assertAlmostEqual(s.slow_share, 5, delta=2)

    def test_pause_is_not_a_slowdown(self):
        s = measure(run(60, lambda t: 0.0 if 20 <= t < 30 else 1.0))
        self.assertGreater(s.avg, 99)
        self.assertEqual(s.dips, 0)
        self.assertAlmostEqual(s.seconds, 50, delta=1)

    def test_pal_50hz_is_full_speed(self):
        s = measure(run(60, lambda t: 1.0, fps=50.0))
        self.assertGreater(s.avg, 99)

    def test_slow_race_is_still_60hz(self):
        s = measure(run(60, lambda t: 0.9 if t % 10 < 6 else 1.0))
        self.assertLess(s.avg, 96)

    def test_too_short_to_tell(self):
        self.assertIsNone(measure(run(1, lambda t: 1.0)))

    def test_meter_starts_over_for_a_new_race(self):
        m = SpeedMeter()
        for t, f in run(10, lambda t: 1.0):
            m.add("race 1", t, f)
        for t, f in run(10, lambda t: 1.0):
            m.add("race 2", 100 + t, f)
        self.assertAlmostEqual(m.finish().seconds, 10, delta=0.5)
        self.assertIsNone(m.finish())


if __name__ == "__main__":
    unittest.main()
