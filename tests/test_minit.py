import struct
import unittest
from unittest import mock

from mkw_star_tracker import overlaycfg
from mkw_star_tracker.dolphin import InvalidPointer
from mkw_star_tracker.game import KM_DRIFT, MT_MAX, SMT_MAX, Game, mini_turbo


def raw(state, mt=0, smt=0):
    return struct.pack(">hHH", state, mt, smt)


class MeterValues(unittest.TestCase):
    def test_not_drifting(self):
        m = mini_turbo(raw(0, 120, 40), bike=False)
        self.assertFalse(m.drifting)
        self.assertEqual((m.fill, m.ready), (0.0, ""))

    def test_kart_charging_blue(self):
        m = mini_turbo(raw(1, 135), bike=False)
        self.assertTrue(m.drifting)
        self.assertAlmostEqual(m.blue, 0.5)
        self.assertEqual(m.ready, "")
        self.assertAlmostEqual(m.fill, 135 / (MT_MAX + SMT_MAX))
        self.assertEqual(m.frames_left(), (27, 68))   # 135 units left: 5 a frame with the stick, 2 without

    def test_kart_blue_ready_charging_orange(self):
        m = mini_turbo(raw(2, MT_MAX, 150), bike=False)
        self.assertEqual(m.ready, "blue")
        self.assertEqual((m.blue, m.orange), (1.0, 0.5))
        self.assertAlmostEqual(m.fill, (MT_MAX + 150) / (MT_MAX + SMT_MAX))

    def test_kart_orange_ready(self):
        m = mini_turbo(raw(3, MT_MAX, SMT_MAX), bike=False)
        self.assertEqual((m.ready, m.fill, m.frames_left()), ("orange", 1.0, (0, 0)))

    def test_bike_stops_at_blue(self):
        charging = mini_turbo(raw(1, 54), bike=True)
        self.assertAlmostEqual(charging.fill, 0.2)
        ready = mini_turbo(raw(2, MT_MAX, 0), bike=True)
        self.assertEqual((ready.ready, ready.fill, ready.orange, ready.frames_left()), ("blue", 1.0, 0.0, (0, 0)))

    def test_odd_values_are_clamped(self):
        self.assertFalse(mini_turbo(raw(-1, 5, 5), bike=False).drifting)
        self.assertFalse(mini_turbo(raw(9, 5, 5), bike=False).drifting)
        self.assertEqual(mini_turbo(raw(1, 999), bike=False).blue, 1.0)


class FakeDolphin:
    """Enough of a Dolphin for Game.mini_turbo once the chain is known."""
    pid = 1

    def __init__(self, mem):
        self.mem = mem

    def read(self, addr, size):
        if addr not in self.mem:
            raise InvalidPointer(addr)
        return self.mem[addr][:size]


class GameRead(unittest.TestCase):
    def game(self, mem, bike=False, auto_drift=False):
        g = Game(FakeDolphin(mem), auto_drift=auto_drift)
        g._chain = (0,) * 7              # as after a snapshot of a running race
        g._kart_move = (0x81000000, bike)
        return g

    def test_reads_drift_from_kart_move(self):
        g = self.game({0x81000000 + KM_DRIFT: raw(2, MT_MAX, 30)})
        m = g.mini_turbo()
        self.assertEqual((m.state, m.ready), (2, "blue"))
        self.assertAlmostEqual(m.orange, 0.1)

    def test_nothing_without_a_race(self):
        g = Game(mock.Mock(pid=1))
        self.assertIsNone(g.mini_turbo())
        g = self.game({0x81000000 + KM_DRIFT: raw(1, 10)})
        g.invalidate()
        self.assertIsNone(g.mini_turbo())

    def test_auto_drift_has_no_meter(self):
        self.assertIsNone(self.game({0x81000000 + KM_DRIFT: raw(1, 10)}, auto_drift=True).mini_turbo())

    def test_bad_pointer_blanks_it(self):
        self.assertIsNone(self.game({}).mini_turbo())


class Option(unittest.TestCase):
    def test_on_by_default_and_switchable(self):
        self.assertTrue(overlaycfg.resolve({})["show_mt"])
        cfg = {}
        overlaycfg.merge(cfg, {"show_mt": False})
        self.assertFalse(overlaycfg.resolve(cfg)["show_mt"])


if __name__ == "__main__":
    unittest.main()
