import types
import unittest
from unittest import mock

from mkw_star_tracker import gamewin
from mkw_star_tracker.gamewin import GameWindow
from mkw_star_tracker.overlay import Overlay
from mkw_star_tracker.overlay_win import adopt_old_position, anchor_on, position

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


class Follow(unittest.TestCase):
    """The overlay's own logic, without a display."""

    def setUp(self):
        for name, fake in (("win_map_quietly", lambda root: root.deiconify()), ("HYPRLAND", False)):
            patcher = mock.patch(f"mkw_star_tracker.overlay.{name}", fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def make(self, **cfg):
        o = types.SimpleNamespace(_game=None, _size=(300, 80), _row_w=300, _row_h=80, visible=True, managed=False, _mapped_on="1",
                                  _mapped=True, _parked=False, _next_lift=9.0, root=mock.Mock(), placed=[],
                                  cfg={"manual_pos": False, "x": 0, "y": 0, "rel_x": None, "rel_y": None,
                                       "anchor": None, **cfg}, tk=types.SimpleNamespace(TclError=RuntimeError))
        o._place = lambda w, h: o.placed.append(o._game.rect if o._game else None)
        o._map = lambda: Overlay._map(o)
        o._nudge = lambda *a: None
        o._fade = o._set_alpha = lambda *a: None
        return o

    def test_moves_with_the_game(self):
        o = self.make()
        Overlay.follow(o, GameWindow(0, 0, 800, 600, desktop="1"))
        Overlay.follow(o, GameWindow(1920, 0, 1920, 1080, desktop="1"))
        Overlay.follow(o, GameWindow(1920, 0, 1920, 1080, desktop="1"))  # unchanged: no move
        self.assertEqual(o.placed, [(0, 0, 800, 600), (1920, 0, 1920, 1080)])
        o.root.withdraw.assert_not_called()

    def test_hidden_while_the_games_desktop_is_off_screen_then_shown_there(self):
        o = self.make()
        Overlay.follow(o, GameWindow(0, 0, 800, 600, desktop="5", showing=False))
        o.root.withdraw.assert_called_once()          # not left over the desktop you switched to
        o.root.deiconify.assert_not_called()
        Overlay.follow(o, GameWindow(0, 0, 800, 600, desktop="5", showing=True))
        o.root.deiconify.assert_called_once()
        self.assertEqual((o._mapped_on, o._mapped), ("5", True))
        Overlay.follow(o, GameWindow(0, 0, 800, 600, desktop="5", showing=True))
        o.root.deiconify.assert_called_once()         # already there

    def test_remapped_when_the_game_moves_to_the_desktop_on_screen(self):
        o = self.make()
        Overlay.follow(o, GameWindow(0, 0, 800, 600, desktop="7", showing=True))
        o.root.withdraw.assert_called_once()
        o.root.deiconify.assert_called_once()
        self.assertEqual(o._mapped_on, "7")

    def test_never_shown_while_the_app_hides_it(self):
        o = self.make()
        o.visible, o._mapped = False, False
        Overlay.follow(o, GameWindow(0, 0, 800, 600, desktop="7", showing=True))
        o.root.deiconify.assert_not_called()

    def test_going_fullscreen_raises_it_now(self):
        o = self.make()
        Overlay.follow(o, GameWindow(0, 0, 800, 600))
        o._next_lift = 9.0
        Overlay.follow(o, GameWindow(0, 0, 1920, 1080, fullscreen=True))
        self.assertEqual(o._next_lift, 0.0)

    def test_old_screen_pinned_position_off_the_game_follows_the_game_again(self):
        o = self.make(manual_pos=True, x=794, y=20)   # dragged while no game window was known
        Overlay.follow(o, GameWindow(71, 546, 908, 513, desktop="1"))
        self.assertFalse(o.cfg["manual_pos"])

    def test_old_screen_position_on_the_game_stays_put(self):
        o = self.make(manual_pos=True, x=794, y=20)
        o._size, o._row_w = (158, 48), 158
        g = GameWindow(0, 0, 1920, 1080, fullscreen=True, desktop="1")
        Overlay.follow(o, g)
        self.assertEqual(position(o.cfg, g, 158, 48, 10, (0, 0, 1920, 1080)), (794, 20))


class Position(unittest.TestCase):
    SCREEN = (0, 0, 1920, 1080)

    def test_default_top_centre_of_the_game_or_screen(self):
        cfg = {"manual_pos": False}
        self.assertEqual(position(cfg, GameWindow(100, 500, 800, 400), 200, 50, 10, self.SCREEN), (400, 510))
        self.assertEqual(position(cfg, None, 200, 50, 10, self.SCREEN), (860, 10))

    def test_dragged_spot_scales_with_the_game(self):
        g = GameWindow(100, 100, 800, 600)
        cfg = {"manual_pos": True, "anchor": anchor_on(g, 600, 400, 200)}   # centre x 700, y 400
        full = GameWindow(0, 0, 1600, 1200)
        self.assertEqual(position(cfg, full, 200, 50, 10, self.SCREEN), (1100, 600))

    def test_kept_on_the_game(self):
        cfg = {"manual_pos": True, "anchor": [0.99, 0.99]}
        self.assertEqual(position(cfg, GameWindow(0, 0, 800, 600), 200, 50, 10, self.SCREEN), (600, 550))

    def test_no_game_window_uses_the_screen_spot(self):
        cfg = {"manual_pos": True, "anchor": [0.5, 0.1], "x": 5, "y": 6}
        self.assertEqual(position(cfg, None, 200, 50, 10, self.SCREEN), (5, 6))

    def test_old_offset_becomes_an_anchor(self):
        cfg = {"manual_pos": True, "rel_x": 300, "rel_y": 20, "anchor": None, "x": 0, "y": 0}
        g = GameWindow(1000, 0, 800, 600)
        self.assertTrue(adopt_old_position(cfg, g, 200))
        self.assertEqual(position(cfg, g, 200, 50, 10, self.SCREEN), (1300, 20))
        self.assertIsNone(cfg["rel_x"])


if __name__ == "__main__":
    unittest.main()
