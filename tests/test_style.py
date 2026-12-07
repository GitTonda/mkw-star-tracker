import re
import unittest
from pathlib import Path

from mkw_star_tracker import coursemap, fonts, style, web

ROOT = Path(__file__).resolve().parent.parent / "mkw_star_tracker"


class Tokens(unittest.TestCase):
    def test_page_uses_the_same_palette_as_the_overlay(self):
        css = (ROOT / "webui" / "index.html").read_text()
        root = css[css.index(":root {"):css.index("}", css.index(":root {"))]
        page = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", root))
        self.assertEqual({k: v.upper() for k, v in page.items()}, {k: v.upper() for k, v in style.TOKENS.items()})


class Fonts(unittest.TestCase):
    def test_bundled_fonts_exist_and_are_small(self):
        self.assertEqual(len(fonts.files()), len(fonts.FILES))
        self.assertLess(sum(p.stat().st_size for p in fonts.files()), 250_000)
        self.assertTrue((fonts.DIR / "OFL.txt").exists())

    def test_page_only_asks_for_fonts_that_ship(self):
        css = (ROOT / "webui" / "index.html").read_text()
        self.assertEqual(set(re.findall(r"/fonts/([\w.-]+\.ttf)", css)), set(fonts.FILES))

    def test_server_serves_fonts_by_exact_name_only(self):
        self.assertEqual(web.FONT_FILES, frozenset(fonts.FILES))
        for bad in ("../app.py", "..%2Fapp.py", "OFL.txt", ""):
            self.assertNotIn(bad, web.FONT_FILES)


class Outline(unittest.TestCase):
    def lap(self, laps=3, n=120):
        import math
        pts = []
        for i in range(n * laps):
            a = 2 * math.pi * i / n
            pts.append([round(10000 * math.cos(a)), round(6000 * math.sin(a))])
        return pts

    def test_one_lap_resampled(self):
        out = coursemap.outline(self.lap())
        self.assertEqual(len(out), coursemap.OUTLINE_POINTS)
        xs = [p[0] for p in out]
        self.assertAlmostEqual(max(xs), 10000, delta=300)
        self.assertAlmostEqual(min(xs), -10000, delta=300)

    def test_too_short_or_empty(self):
        self.assertEqual(coursemap.outline([]), [])
        self.assertEqual(coursemap.outline([[0, 0]] * 20), [])


if __name__ == "__main__":
    unittest.main()


class FontFallback(unittest.TestCase):
    def test_no_fontconfig_means_system_fonts_not_a_crash(self):
        import sys
        from unittest import mock
        saved = fonts._loaded
        self.addCleanup(setattr, fonts, "_loaded", saved)
        fonts._loaded = None
        with mock.patch("ctypes.util.find_library", return_value=None), mock.patch.object(sys, "platform", "linux"):
            self.assertFalse(fonts.load())
