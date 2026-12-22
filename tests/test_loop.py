import queue
import threading
import unittest

from mkw_star_tracker.app import App


class LoopTest(unittest.TestCase):
    def test_errors_do_not_end_the_loop(self):
        a = App.__new__(App)        # only what loop() uses
        a._later, a._stop = queue.Queue(), threading.Event()
        ticks = []

        def tick():
            ticks.append(1)
            if len(ticks) == 1:
                raise RuntimeError("tick broke")
            return 0.01
        a.tick = tick
        ran = []
        a.later(lambda: 1 / 0)
        a.later(lambda: ran.append("after"))
        a.later(lambda: a._stop.set() if ran else None)
        with self.assertLogs("mkw_star_tracker.app", "ERROR"):
            a.loop()
        self.assertEqual(ran, ["after"])
        self.assertTrue(a._stop.is_set())


if __name__ == "__main__":
    unittest.main()
