import unittest
from unittest import mock

from mkw_star_tracker.dolphin import InvalidPointer
from mkw_star_tracker.game import Game


class GameId(unittest.TestCase):
    def test_blank_id_while_booting_is_read_again(self):
        d = mock.Mock(pid=1)
        d.game_id.side_effect = ["      ", "RMCE01"]
        d.ptr.side_effect = InvalidPointer(0)
        g = Game(d)
        self.assertFalse(g.snapshot().in_gp)  # still booting: nothing to read
        with self.assertRaises(InvalidPointer):  # booted: now it reads the race config
            g.snapshot()
        self.assertEqual(d.game_id.call_count, 2)


if __name__ == "__main__":
    unittest.main()
