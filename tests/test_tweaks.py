import unittest

from mkw_star_tracker import tweaks

SLOW = {"avg": 91, "slow_share": 20}
BASE = {"Core.CPUThread": "False", "Core.GFXBackend": "OGL", "Core.EnableCheats": "False",
        "Video_Settings.ShaderCompilationMode": "0", "Video_Settings.WaitForShadersBeforeStarting": "False",
        "Video_Settings.InternalResolution": "1", "Gecko.Force30": "False"}
LIVE_SC = {"cpu_core": "JIT64", "dual_core": False, "backend": "OpenGL", "dsp": "HLE"}


class Recommend(unittest.TestCase):
    def ids(self, rec):
        return [c["id"] for c in rec["changes"]]

    def test_untuned_setup(self):
        rec = tweaks.recommend(BASE, LIVE_SC, [], platform="linux")
        self.assertEqual(self.ids(rec), ["dual_core", "shaders", "backend"])
        self.assertEqual(rec["changes"][2]["sets"], {("Core", "GFXBackend"): "Vulkan"})
        self.assertEqual(tweaks.recommend(BASE, LIVE_SC, [], platform="win32")["changes"][2]["sets"],
                         {("Core", "GFXBackend"): "D3D"})

    def test_windows_needs_borderless_fullscreen_for_the_overlay(self):
        rec = tweaks.recommend(BASE, LIVE_SC, [], platform="win32")
        b = next(c for c in rec["changes"] if c["id"] == "borderless")
        self.assertEqual(b["sets"], {("Video_Settings", "BorderlessFullscreen"): "True"})
        done = tweaks.recommend({**BASE, "Video_Settings.BorderlessFullscreen": "True"}, LIVE_SC, [], platform="win32")
        self.assertIn("borderless", [o["id"] for o in done["ok"]])
        self.assertNotIn("borderless", self.ids(tweaks.recommend(BASE, LIVE_SC, [], platform="linux")))

    def test_tuned_setup_needs_nothing(self):
        eff = dict(BASE, **{"Core.CPUThread": "True", "Core.GFXBackend": "Vulkan", "Video_Settings.ShaderCompilationMode": "2"})
        rec = tweaks.recommend(eff, {"dual_core": True, "backend": "Vulkan"}, [SLOW], platform="linux")
        self.assertEqual(self.ids(rec), [])
        self.assertEqual({o["id"] for o in rec["ok"]}, {"dual_core", "shaders", "backend"})

    def test_live_title_wins_over_files(self):
        eff = dict(BASE, **{"Core.CPUThread": "True"})   # set in the files, but the running game is single core
        self.assertIn("dual_core", self.ids(tweaks.recommend(eff, LIVE_SC, [], platform="linux")))

    def test_30_fps_only_as_a_last_resort(self):
        tuned = dict(BASE, **{"Core.CPUThread": "True", "Core.GFXBackend": "Vulkan", "Video_Settings.ShaderCompilationMode": "2"})
        self.assertNotIn("force30", self.ids(tweaks.recommend(tuned, {}, [SLOW], platform="linux")))
        rec = tweaks.recommend(tuned, {}, [SLOW, SLOW], platform="linux")
        self.assertEqual(self.ids(rec), ["force30"])
        self.assertEqual(rec["changes"][0]["lines"], {"Gecko_Enabled": ["$Force 30 FPS"]})
        self.assertNotIn("force30", self.ids(tweaks.recommend(BASE, LIVE_SC, [SLOW, SLOW], platform="linux")))

    def test_high_resolution_only_when_slow(self):
        eff = dict(BASE, **{"Video_Settings.InternalResolution": "4"})
        self.assertNotIn("resolution", self.ids(tweaks.recommend(eff, LIVE_SC, [], platform="linux")))
        self.assertIn("resolution", self.ids(tweaks.recommend(eff, LIVE_SC, [SLOW], platform="linux")))
        auto = dict(BASE, **{"Video_Settings.InternalResolution": "0"})   # Dolphin's "Auto (window size)"
        rec = tweaks.recommend(auto, LIVE_SC, [SLOW], platform="linux")
        self.assertEqual([c["sets"] for c in rec["changes"] if c["id"] == "resolution"],
                         [{("Video_Settings", "InternalResolution"): "1"}])
        self.assertNotIn("sharpness", self.ids(tweaks.recommend(auto, LIVE_SC, [{"avg": 100}], platform="linux")))

    def test_page_never_sees_raw_settings(self):
        pub = tweaks.public(tweaks.recommend(BASE, LIVE_SC, [], platform="linux"))
        self.assertTrue(all("sets" not in c and "lines" not in c for c in pub["changes"]))


if __name__ == "__main__":
    unittest.main()


class SharpnessTest(unittest.TestCase):
    def test_offers_2x_only_when_races_run_at_full_speed(self):
        from mkw_star_tracker import tweaks
        fast = [{"avg": 100, "slow_share": 0}]
        ids = lambda sp, eff={}: [c["id"] for c in tweaks.recommend(eff, {}, sp, platform="linux")["changes"]]  # noqa: E731
        self.assertIn("sharpness", ids(fast))
        self.assertNotIn("sharpness", ids([{"avg": 90, "slow_share": 20}]))
        self.assertIn("sharpness", ids([{"avg": 99.5, "slow_share": 6.7}]))
        self.assertNotIn("sharpness", ids([]))
        self.assertNotIn("sharpness", ids(fast, {"Video_Settings.InternalResolution": "2"}))
