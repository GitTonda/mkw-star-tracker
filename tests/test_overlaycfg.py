import unittest

from mkw_star_tracker import overlaycfg as oc, style
from mkw_star_tracker.hud import HudModel
from mkw_star_tracker.overlay_win import position
from mkw_star_tracker.view import OK, View
from tests.test_hud import racing


class Validate(unittest.TestCase):
    def test_drops_unknown_and_wrong_types_and_clamps(self):
        got = oc.validate({"shape": "round", "theme": "contrast", "slant": 99, "border": "yes", "evil": 1,
                           "scale": 9, "alpha": 0.1, "flash_s": True, "tight_pts": 7.6,
                           "colors": {"good": "#00ff00", "bad": "red", "nope": "#000000", "tight": None},
                           "flash": {"wall": False, "boom": False, "hit": "no"}})
        self.assertEqual(got, {"theme": "contrast", "slant": 12, "scale": 2.5, "alpha": 0.3, "tight_pts": 8,
                               "colors": {"good": "#00ff00", "tight": None}, "flash": {"wall": False}})

    def test_not_a_dict(self):
        self.assertEqual(oc.validate(["x"]), {})


class Resolve(unittest.TestCase):
    def test_defaults_are_delta_and_todays_overlay(self):
        r = oc.resolve({})
        self.assertEqual(r["palette"]["good"], style.GOOD)
        self.assertEqual((r["shape"], r["place"], r["scale"], r["alpha"], r["flash_s"]), ("standard", "top", 1.0, 1.0, 2.0))
        self.assertTrue(all(r["flash"].values()))

    def test_theme_then_your_colours(self):
        cfg = {}
        oc.merge(cfg, oc.validate({"theme": "colorblind", "colors": {"bad": "#123456"}}))
        p = oc.resolve(cfg)["palette"]
        self.assertEqual((p["good"], p["bad"]), (oc.THEMES["colorblind"]["good"], "#123456"))
        oc.merge(cfg, oc.validate({"colors": {"bad": None}}))
        self.assertEqual(oc.resolve(cfg)["palette"]["bad"], oc.THEMES["colorblind"]["bad"])

    def test_old_config_keeps_size_opacity_and_dragged_spot(self):
        old = {"scale": 1.4, "alpha": 0.9, "manual_pos": True, "anchor": [0.5, 0.1], "x": 10, "y": 20}
        r = oc.resolve(old)
        self.assertEqual((r["scale"], r["alpha"], r["place"]), (1.4, 0.9, "custom"))

    def test_choosing_a_place_forgets_the_dragged_one(self):
        cfg = {"manual_pos": True, "anchor": [0.2, 0.1]}
        oc.merge(cfg, oc.validate({"place": "bottom", "scale": 1.2}))
        self.assertEqual((cfg["manual_pos"], cfg["anchor"], cfg["scale"]), (False, None, 1.2))
        self.assertEqual(oc.resolve(cfg)["place"], "bottom")


class Profiles(unittest.TestCase):
    def test_save_load_delete(self):
        cfg = {}
        oc.merge(cfg, oc.validate({"shape": "stacked", "scale": 1.5, "colors": {"good": "#111111"}}))
        self.assertTrue(oc.save_profile(cfg, "Big"))
        self.assertFalse(oc.save_profile(cfg, "Default"))        # built-in names are taken
        self.assertFalse(oc.save_profile(cfg, "x" * 40))
        oc.load_profile(cfg, "Minimal")
        r = oc.resolve(cfg)
        self.assertEqual((r["shape"], r["scale"], r["palette"]["good"], r["flash"]["wall"]), ("compact", 1.0, style.GOOD, False))
        oc.load_profile(cfg, "Big")
        r = oc.resolve(cfg)
        self.assertEqual((r["shape"], r["scale"], r["palette"]["good"], r["flash"]["wall"]), ("stacked", 1.5, "#111111", True))
        self.assertTrue(oc.delete_profile(cfg, "Big"))
        self.assertEqual(oc.state(cfg)["profiles"], [])

    def test_loading_keeps_the_position(self):
        cfg = {"manual_pos": True, "anchor": [0.3, 0.2]}
        oc.load_profile(cfg, "Stacked")
        self.assertEqual(oc.resolve(cfg)["place"], "custom")


class HudFollowsOptions(unittest.TestCase):
    def test_defaults_unchanged(self):
        h = HudModel(oc.resolve({})).update(racing(34, slack_s=1.7, pace="1:40.37"), 0)
        self.assertEqual((h.number, h.word, h.cup), ("+34", "spare", ("ok", "now", "", "")))

    def test_number_in_seconds_or_finish_time(self):
        h = HudModel({"gp_number": "seconds"}).update(racing(34, slack_s=1.7), 0)
        self.assertEqual((h.number, h.word), ("+1.70", "spare"))
        h = HudModel({"gp_number": "projected"}).update(racing(34, pace="1:40.37"), 0)
        self.assertEqual((h.number, h.word), ("1:40.37", "pace"))

    def test_parts_switched_off(self):
        h = HudModel({"show_cup": False, "show_word": False}).update(racing(12, OK, gone=True, best_rank=2), 0)
        self.assertEqual((h.cup, h.word, h.sub), ((), "", "best 1 star"))

    def test_parts_stay_off_between_races(self):
        for opt, field in (("show_word", "word"), ("show_sub", "sub")):
            m = HudModel({opt: False})
            m.update(racing(12, OK, gone=True, best_rank=2), 0)
            self.assertEqual(getattr(m.update(View(), 1), field), "")

    def test_flash_kinds_and_length(self):
        m = HudModel({"flash": {**oc.DEFAULTS["flash"], "wall": False}, "flash_s": 4.0})
        m.update(racing(30), 0)
        self.assertEqual(m.update(racing(20, losses=[("Walls", -10)]), 1).flash, "")
        h = m.update(racing(15, losses=[("Walls", -10), ("Hits", -5)]), 2)
        self.assertEqual(h.flash, "Hit −5")
        self.assertEqual(m.update(racing(15, losses=[("Walls", -10), ("Hits", -5)]), 5.5).flash, "Hit −5")

    def test_time_trial_lap_flash_off(self):
        m = HudModel({"flash": {**oc.DEFAULTS["flash"], "lap": False}})
        tt = dict(header="Time Trial, Luigi Circuit", course_id=8, tt=True, status=OK, headline="+0.40")
        m.update(View(**tt), 0)
        self.assertEqual(m.update(View(**tt, tt_flash=(1, "Lap 1 0:28.000 +0.40", OK)), 1).flash, "")

    def test_demo_views_run_through(self):
        m = HudModel()
        huds = [m.update(v, i * 2.5) for i, v in enumerate(oc.demo_views())]
        self.assertIn("Wall −25", [h.flash for h in huds])
        self.assertTrue(huds[-1].flash.startswith("Lap 2"))


class Places(unittest.TestCase):
    class G:
        x, y, w, h = 100, 50, 1000, 600

    def test_preset_spots_on_the_game(self):
        for place, want in (("top", (500, 60)), ("top-left", (110, 60)), ("top-right", (890, 60)), ("bottom", (500, 600))):
            self.assertEqual(position({"overlay": {"place": place}}, self.G, 200, 40, 10, (0, 0, 1920, 1080)), want)


if __name__ == "__main__":
    unittest.main()
