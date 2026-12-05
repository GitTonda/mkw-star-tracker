import json
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker import scheme


class GenerateTest(unittest.TestCase):
    PAIRS = [("primary", "onPrimary"), ("primaryContainer", "onPrimaryContainer"),
             ("secondaryContainer", "onSecondaryContainer"), ("tertiaryContainer", "onTertiaryContainer"),
             ("errorContainer", "onErrorContainer"), ("surface", "onSurface"),
             ("surfaceContainer", "onSurface"), ("surfaceContainerHigh", "onSurfaceVariant")]

    def check(self, roles):
        for bg, fg in self.PAIRS:
            self.assertGreaterEqual(scheme.contrast(roles[bg], roles[fg]), 4.5, f"{fg} on {bg}")

    def test_dark_and_light_contrast(self):
        for seed in ("#A9D291", "#3584e4", "#e62d42", "#c88800", "#9141ac", "#8c8c8c"):
            for mode in ("dark", "light"):
                with self.subTest(seed=seed, mode=mode):
                    self.check(scheme.with_custom(scheme.generate(seed, mode), mode))

    def test_primary_keeps_seed_hue(self):
        roles = scheme.generate("#3584e4", "dark")
        _, _, h_seed = scheme.rgb_to_oklch(scheme.hex_to_rgb("#3584e4"))
        _, _, h_pri = scheme.rgb_to_oklch(scheme.hex_to_rgb(roles["primary"]))
        self.assertLess(abs((h_seed - h_pri + 180) % 360 - 180), 6)

    def test_custom_colours_stay_in_family(self):
        for seed in ("#3584e4", "#e62d42", "#9141ac"):
            roles = scheme.with_custom(scheme.generate(seed, "dark"), "dark")
            _, _, h = scheme.rgb_to_oklch(scheme.hex_to_rgb(roles["pace"]))
            self.assertTrue(110 < h < 175, f"pace hue {h} for {seed}")   # still green
            _, _, h = scheme.rgb_to_oklch(scheme.hex_to_rgb(roles["star"]))
            self.assertTrue(60 < h < 110, f"star hue {h} for {seed}")    # still gold
            self.assertGreaterEqual(scheme.contrast(roles["paceContainer"], roles["onPaceContainer"]), 4.5)


class CaelestiaTest(unittest.TestCase):
    def test_reads_scheme(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "scheme.json"
            p.write_text(json.dumps({"mode": "dark", "colours": {
                "primary": "9bd0cc", "onPrimary": "0d4845", "surface": "0a0f0f", "onSurface": "dce8e6",
                "primaryContainer": "255b58", "bogus": 12}}))
            t = scheme.from_caelestia(p)
            self.assertEqual(t.source, "caelestia")
            self.assertEqual(t["primary"], "#9bd0cc")
            self.assertIn("pace", t.roles)
            self.assertNotIn("bogus", t.roles)

    def test_missing_or_broken(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(scheme.from_caelestia(Path(d) / "nope.json"))
            p = Path(d) / "bad.json"
            p.write_text("{not json")
            self.assertIsNone(scheme.from_caelestia(p))


if __name__ == "__main__":
    unittest.main()
