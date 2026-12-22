import unittest
from unittest import mock

from mkw_star_tracker import gamewin
from mkw_star_tracker.gamewin import GameWindow

CLIENTS = [
    {"pid": 7, "title": "Dolphin 2609", "at": [0, 0], "size": [900, 1000], "workspace": {"id": 5}, "fullscreen": 0},
    {"pid": 7, "title": "Dolphin 2609 | Mario Kart Wii (RMCE01)", "at": [1920, 0], "size": [1920, 1080],
     "workspace": {"id": 6}, "fullscreen": 2},
    {"pid": 8, "title": "Mario Kart Wii - Wiki", "at": [0, 0], "size": [3000, 3000], "workspace": {"id": 1}},
]
MONITORS = [{"activeWorkspace": {"id": 1}, "specialWorkspace": {"id": 0}},
            {"activeWorkspace": {"id": 6}, "specialWorkspace": {"id": 0}}]


class FindWindow(unittest.TestCase):
    def test_hyprland_picks_the_render_window_of_dolphin(self):
        with mock.patch.object(gamewin, "_hypr", lambda cmd: CLIENTS if cmd == "clients" else MONITORS):
            g = gamewin._hyprland(7)
        self.assertEqual(g, GameWindow(1920, 0, 1920, 1080, True, "6", True))

    def test_no_window(self):
        with mock.patch.object(gamewin, "_hypr", lambda cmd: CLIENTS if cmd == "clients" else MONITORS):
            self.assertIsNone(gamewin._hyprland(99))
        self.assertIsNone(gamewin.find(None))

    def test_pick_prefers_the_game_title(self):
        small = GameWindow(0, 0, 100, 100)
        big = GameWindow(0, 0, 1000, 1000)
        self.assertIs(gamewin._pick([("Dolphin | Mario Kart Wii (RMCP01)", small), ("Dolphin", big)]), small)
        self.assertIs(gamewin._pick([("a", small), ("b", big)]), big)
