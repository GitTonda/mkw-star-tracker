import types
import unittest

from mkw_star_tracker import app


class WindowClosed(unittest.TestCase):
    def make(self, kind, seen):
        return types.SimpleNamespace(window_kind=kind, bridge=types.SimpleNamespace(page_seen=seen))

    def test_native_window_exit_means_closed(self):
        self.assertTrue(app.App._window_closed(self.make("native", 0.0), 100.0))

    def test_edge_handing_off_its_window_is_not_closing_it(self):
        # msedge.exe exited at once, the page hasn't loaded yet, or is still polling
        self.assertFalse(app.App._window_closed(self.make("app", 0.0), 100.0))
        self.assertFalse(app.App._window_closed(self.make("app", 95.0), 100.0))

    def test_page_gone_quiet_means_closed(self):
        self.assertTrue(app.App._window_closed(self.make("app", 1.0), 1.0 + app.PAGE_GONE_S + 1))


if __name__ == "__main__":
    unittest.main()
