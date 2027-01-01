import unittest

from mkw_star_tracker import patches
from mkw_star_tracker.dolphincfg import GAME_IDS, set_gecko


class PatchesTest(unittest.TestCase):
    def test_every_patch_has_every_region_as_whole_code_lines(self):
        for p in patches.PATCHES:
            for g in GAME_IDS:
                lines = p["codes"][g]
                self.assertTrue(lines, (p["id"], g))
                for ln in lines:
                    self.assertRegex(ln, r"^[0-9A-F]{8} [0-9A-F]{8}$")
        self.assertEqual(len(patches.SPEEDOMETER["RMCE01"]), 80)   # as published: 80 lines per region
        # spot checks against the authors' posts
        self.assertEqual(patches.NO_SUN_FILTER["RMCE01"], ["002572BF 00000000"])
        self.assertEqual(patches.NO_SUN_GLARE["RMCP01"], ["0454D260 48000060", "0454B690 4082000C"])
        self.assertEqual(patches.SKIP_FLYOVER["RMCK01"], ["045954F8 480000AC"])
        ids = [p["id"] for p in patches.PATCHES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({p["name"] for p in patches.PATCHES}), len(ids))   # each its own $Name in the ini

    def test_status_follows_the_settings_file(self):
        p = patches.by_id("speedometer")
        text = set_gecko("", p["name"], p["author"], p["codes"]["RMCP01"], True)
        st = {x["id"]: x["on"] for x in patches.status(text, "RMCP01")}
        self.assertTrue(st.pop("speedometer"))
        self.assertFalse(any(st.values()))


class Multiplayer60Test(unittest.TestCase):
    # Dolphin's own "Force 30 FPS" [Nick Reynolds], Data/Sys/GameSettings/<id>.ini
    FORCE_30 = {"RMCP01": ["00429454 00000002", "002A40E9 00000002"], "RMCE01": ["004250D4 00000002", "0029FD69 00000002"],
                "RMCJ01": ["00428DD4 00000002", "002A3A69 00000002"], "RMCK01": ["00417474 00000002", "002920E9 00000002"]}

    def test_writes_the_bytes_force_30_writes(self):
        self.assertEqual(patches.MP_60FPS["RMCP01"], ["00429454 00000001", "002A40E9 00000000"])   # as published
        self.assertEqual(patches.MP_60FPS["RMCE01"], ["004250D4 00000001", "0029FD69 00000000"])
        for g in GAME_IDS:
            sixty = [ln.split() for ln in patches.MP_60FPS[g]]
            self.assertEqual([a for a, _ in sixty], [ln.split()[0] for ln in self.FORCE_30[g]], g)
            self.assertEqual([v for _, v in sixty], ["00000001", "00000000"], g)

    def test_getting_it_takes_force_30_off(self):
        from mkw_star_tracker.dolphincfg import gecko_state
        for g in GAME_IDS:
            text = patches.switch("[Gecko_Enabled]\n$Force 30 FPS\n$Mine\n", "mp_60fps", g, True)
            self.assertEqual(gecko_state(text)[1], {"60FPS in Multiplayer", "Mine"})
            text = patches.switch(text, "mp_60fps", g, False)
            self.assertEqual(gecko_state(text)[1], {"Mine"})

    def test_force_30_from_run_better_takes_it_off(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock
        from mkw_star_tracker import dolphincfg, tweaks
        from mkw_star_tracker.app import App
        tuned = {"Core.CPUThread": "True", "Core.GFXBackend": "Vulkan", "Video_Settings.ShaderCompilationMode": "2"}
        rec = tweaks.recommend(tuned, {}, [{"avg": 90}, {"avg": 90}], platform="linux")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(dolphincfg, "_backups", lambda: Path(d) / "backup"):
            ini = Path(d) / "RMCP01.ini"
            ini.write_text(patches.switch("", "mp_60fps", "RMCP01", True))
            app = SimpleNamespace(_build_run_better=lambda: None, _rec=rec, _tweak_note="",
                                  _dolphin=lambda: (SimpleNamespace(game_ini=lambda g: ini), "RMCP01", {}),
                                  session=SimpleNamespace(dolphin=SimpleNamespace(hooked=False)))
            App._tweaks(app, {"action": "apply", "ids": ["force30"]})
            self.assertEqual(dolphincfg.gecko_state(ini.read_text())[1], {"Force 30 FPS"})


def gecko_blocks(lines):
    """A Gecko code as (type, address, payload words), read line by line the way the code handler does."""
    words = [w for ln in lines for w in ln.split()]
    out, i = [], 0
    while i < len(words):
        head, arg = words[i], words[i + 1]
        kind, addr = head[:2], 0x80000000 | (int(head, 16) & 0x01FFFFFF)
        if kind == "C2":
            n = int(arg, 16) * 2
            out.append(("C2", addr, words[i + 2:i + 2 + n]))
            i += 2 + n
        else:
            out.append((kind, addr, [arg]))
            i += 2
    return out


class MiniTurboMeterTest(unittest.TestCase):
    def test_is_the_speedometer_with_only_the_number_block_new(self):
        from mkw_star_tracker.game import KART_OBJ_MGR, RACE_CONFIG
        for g in GAME_IDS:
            meter, speedo = gecko_blocks(patches.MT_METER[g]), gecko_blocks(patches.SPEEDOMETER[g])
            self.assertEqual([b[:2] for b in meter], [b[:2] for b in speedo], g)   # same hooks, same order
            changed = [m for m, s in zip(meter, speedo) if m != s]
            self.assertEqual(len(changed), 1, g)
            kind, _, words = changed[0]
            old = next(s for s in speedo if s[1] == changed[0][1])[2]
            self.assertEqual(kind, "C2")
            self.assertEqual(words[-1], "00000000")                  # the handler's branch back
            self.assertIn("800100E4", words[-3:])                    # the instruction the hook replaced
            self.assertEqual(old[:2], words[:2])                     # same "is this the speedometer" check
            text = " ".join(words)
            for addr in (RACE_CONFIG[g], KART_OBJ_MGR[g]):           # the disc's own singletons
                hi, lo = addr >> 16, addr & 0xFFFF
                self.assertIn(f"{hi + (1 if lo >= 0x8000 else 0):04X}", text)
                self.assertIn(f"{lo:04X}", text)
            for w in ("A90300FC", "A12300FE", "A1430100"):          # lha r8,0xFC / lhz r9,0xFE / lhz r10,0x100 (r3 = KartMove)
                self.assertIn(w, words)

    def test_hud_parts_share_one_code(self):
        from mkw_star_tracker.dolphincfg import gecko_state
        st = lambda t: {x["id"]: x["on"] for x in patches.status(t, "RMCP01")}
        text = patches.switch("", "speedometer", "RMCP01", True)
        self.assertEqual(gecko_state(text), ({"Pretty Speedometer"}, {"Pretty Speedometer"}))   # alone: stebler's own
        text = patches.switch(text, "mt_meter", "RMCP01", True)
        name = "Star Tracker HUD: speed, mini-turbo"
        self.assertEqual(gecko_state(text), ({name}, {name}))   # one code, not two fighting over the hooks
        self.assertEqual(text.count("C2857CA0"), 1)
        text = patches.switch(text, "ingame_score", "RMCP01", True)
        name = "Star Tracker HUD: speed, score, mini-turbo"
        self.assertEqual(gecko_state(text), ({name}, {name}))
        self.assertEqual((st(text)["speedometer"], st(text)["mt_meter"], st(text)["ingame_score"]), (True, True, True))
        text = patches.switch(text, "speedometer", "RMCP01", False)
        self.assertEqual(gecko_state(text)[1], {"Star Tracker HUD: score, mini-turbo"})
        text = patches.switch(text, "ingame_score", "RMCP01", False)
        self.assertEqual(gecko_state(text), ({"Mini-turbo Meter"}, {"Mini-turbo Meter"}))   # alone: its own code
        text = patches.switch(text, "mt_meter", "RMCP01", False)
        self.assertFalse(any(x["on"] for x in patches.status(text, "RMCP01")))
        self.assertEqual(gecko_state(text), (set(), set()))

    def test_score_alone_is_the_hud_code(self):
        from mkw_star_tracker.dolphincfg import gecko_state
        text = patches.switch("", "ingame_score", "RMCE01", True)
        self.assertEqual(gecko_state(text)[1], {"Star Tracker HUD: score"})
        words = text.split()
        at = words.index("5354524B")
        self.assertEqual(words[at + 1], "48554431")   # the mailbox magic, "STRKHUD1"

    def test_reads_the_first_build_combined_name(self):
        from mkw_star_tracker.dolphincfg import gecko_state, set_gecko
        text = set_gecko("", "Speedometer + Mini-turbo Meter", "stebler, Star Tracker", ["04000000 00000000"], True)
        st = {x["id"]: x["on"] for x in patches.status(text, "RMCE01")}
        self.assertTrue(st["speedometer"] and st["mt_meter"])
        text = patches.switch(text, "speedometer", "RMCE01", False)
        self.assertEqual(gecko_state(text), ({"Mini-turbo Meter"}, {"Mini-turbo Meter"}))

    def test_other_codes_are_left_alone(self):
        from mkw_star_tracker.dolphincfg import gecko_state
        text = patches.switch("", "no_fog", "RMCE01", True)
        text = patches.switch(text, "speedometer", "RMCE01", True)
        text = patches.switch(text, "mt_meter", "RMCE01", True)
        self.assertIn("No Fog", gecko_state(text)[1])

    def test_counts_code_lines_of_switched_on_codes(self):
        text = patches.switch("", "speedometer", "RMCE01", True)
        self.assertEqual(patches.code_lines(text), len(patches.SPEEDOMETER["RMCE01"]))
        text = patches.switch(text, "mt_meter", "RMCE01", True)
        self.assertEqual(patches.code_lines(text), len(patches.hud_code("RMCE01", ["speedometer", "mt_meter"])))


class HudCodeTest(unittest.TestCase):
    def body(self, ws):
        ws = list(ws)
        while ws[-1] in ("00000000", "60000000"):
            ws.pop()
        return ws

    def test_is_the_speedometer_with_three_blocks_changed(self):
        for g in GAME_IDS:
            hud, speedo = gecko_blocks(patches.HUD[g]), gecko_blocks(patches.SPEEDOMETER[g])
            self.assertEqual([b[:2] for b in hud], [b[:2] for b in speedo], g)
            changed = [i for i, (x, y) in enumerate(zip(hud, speedo)) if x != y]
            self.assertEqual(changed, [0, 3, 4], g)   # control count, placing, per-frame text
            fmt = hud[4][2]
            code = self.body(speedo[4][2])
            self.assertEqual(self.body(fmt)[-len(code):], code)   # the speedometer's own block, word for word
            self.assertEqual(fmt[:2], ["887E0081", "2C030002"])
            for w in ("A90300FC", "A12300FE", "A1430100", "5354524B", "48554431"):
                self.assertIn(w, fmt)
            self.assertEqual(self.body(hud[3][2])[-1], "38600208")   # li r3, 0x208: the replaced instruction
            self.assertEqual(hud[3][2].count("54414753"), 1)          # the tag list placeholder

    def test_fills_in_the_parts(self):
        for parts, tags, adds in ((["speedometer", "mt_meter"], "0002FFFF", 2), (["ingame_score"], "03FFFFFF", 1),
                                  (["speedometer", "mt_meter", "ingame_score"], "000302FF", 3),
                                  (["mt_meter", "ingame_score"], "0302FFFF", 2)):
            code = patches.hud_code("RMCK01", parts)
            words = [w for ln in code for w in ln.split()]
            self.assertIn(tags, words)
            self.assertNotIn("54414753", words)
            count = gecko_blocks(code)[0][2]
            self.assertEqual(count.count("7C63F214"), adds)
            self.assertEqual(self.body(count)[-1], "83E1001C")
            self.assertEqual([b[:2] for b in gecko_blocks(code)], [b[:2] for b in gecko_blocks(patches.HUD["RMCK01"])])


class GpRestartTest(unittest.TestCase):
    def test_guarded_and_same_shape_on_every_disc(self):
        shapes = set()
        for g in GAME_IDS:
            code = patches.GP_RESTART[g]
            self.assertEqual([code[0][:2], code[0][9:]], ["28", "00003860"], g)            # only if li r3, 2 or 3 is there,
            self.assertEqual([code[1][:2], code[1][9:]], ["28", "00010002"], g)            # checked every frame
            self.assertEqual(code[-1], "E2000002 00000000")
            self.assertEqual(code[2].split()[1], "38600003")                                 # three buttons
            shapes.add(tuple(ln.split()[0][:2] for ln in code))
        self.assertEqual(len(shapes), 1)

    def test_in_the_shop(self):
        p = patches.by_id("gp_restart")
        self.assertEqual(set(p["codes"]), set(GAME_IDS))
        text = patches.switch("", "gp_restart", "RMCE01", True)
        self.assertTrue(next(x for x in patches.status(text, "RMCE01") if x["id"] == "gp_restart")["on"])


class RefreshTest(unittest.TestCase):
    def test_older_codes_are_brought_up_to_date(self):
        from mkw_star_tracker.dolphincfg import gecko_code, gecko_state, set_gecko
        old_hud = [ln.replace("000302FF", "000203FF") for ln in patches.hud_code("RMCE01", ["speedometer", "ingame_score", "mt_meter"])]
        text = set_gecko("", "Star Tracker HUD: speed, mini-turbo, score", "stebler, Star Tracker", old_hud, True)
        text = set_gecko(text, "Grand Prix Restart", "Star Tracker", ["04000000 00000000"], True)
        text = set_gecko(text, "No Fog", "x", ["04000000 11111111"], True)   # a Shop code from an older build too
        new = patches.refresh(text, "RMCE01")
        self.assertEqual(gecko_state(new)[1], {"Star Tracker HUD: speed, score, mini-turbo", "No Fog", "Grand Prix Restart"})
        self.assertEqual(gecko_code(new, "Star Tracker HUD: speed, score, mini-turbo"),
                         patches.hud_code("RMCE01", ["speedometer", "ingame_score", "mt_meter"]))
        self.assertEqual(gecko_code(new, "Grand Prix Restart"), patches.GP_RESTART["RMCE01"])
        self.assertEqual(patches.refresh(new, "RMCE01"), new)   # nothing left to change


class PackInstallTest(unittest.TestCase):
    def _zip(self, d, names):
        import zipfile
        from pathlib import Path
        z = Path(d) / "pack.zip"
        with zipfile.ZipFile(z, "w") as f:
            for n in names:
                f.writestr(n, b"img")
        return z

    def test_finds_the_textures_whatever_the_layout(self):
        self.assertEqual([r for _, r in patches._plan(["My Pack/RMC/ui/tex1_a.png", "My Pack/RMC/tex1_b.dds", "My Pack/readme.txt"])],
                         ["ui/tex1_a.png", "tex1_b.dds"])
        self.assertEqual([r for _, r in patches._plan(["manifest.json", "textures/RMCE01/tex1_a.png"])], ["tex1_a.png"])
        self.assertEqual([r for _, r in patches._plan(["HD/karts/a.png", "HD/b.png"])], ["karts/a.png", "b.png"])
        with self.assertRaises(patches.PackError):
            patches._plan(["readme.txt"])
        with self.assertRaises(patches.PackError):
            patches._plan(["RMC/../../evil.png"])

    def test_install_moves_old_textures_aside_and_removes_only_its_own(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "Load" / "Textures" / "RMCE01"
            dest.mkdir(parents=True)
            (dest / "mine.png").write_bytes(b"x")   # the player's own, from before
            n = patches.install_pack(self._zip(d, ["Pack/RMC/a.png", "Pack/RMC/sub/b.png"]), dest)
            self.assertEqual(n, 2)
            self.assertTrue((dest / "sub" / "b.png").exists())
            self.assertEqual(patches.installed_pack(dest)["textures"], 2)
            aside = [p for p in dest.parent.iterdir() if p.name.startswith("RMCE01.before-star-tracker")]
            self.assertTrue(aside and (aside[0] / "mine.png").exists())
            self.assertEqual(patches.install_pack(self._zip(d, ["RMC/c.png"]), dest), 1)   # again: replaces its own
            self.assertFalse((dest / "a.png").exists())
            self.assertTrue(patches.remove_pack(dest))
            self.assertFalse(dest.exists())


class FoundPackTest(unittest.TestCase):
    def test_finds_finished_texture_zips_only(self):
        import tempfile
        import zipfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with zipfile.ZipFile(d / "RMC.zip", "w") as z:
                z.writestr("RMC/Kart/tex1_a.png", b"x")
            with zipfile.ZipFile(d / "photos.zip", "w") as z:
                z.writestr("beach.png", b"x")
            (d / "half.zip").write_bytes(b"PK\x03\x04 still downloading")
            self.assertEqual([p.name for p in patches.packs_in(d)], ["RMC.zip"])


class WiiLinkTest(unittest.TestCase):
    def test_accepts_only_gecko_lines(self):
        self.assertEqual(patches.fetch_wiilink("RMCP01", get="220eddE4 4800007C\n\n060EDFF8 00000058\n"),
                         ["220EDDE4 4800007C", "060EDFF8 00000058"])
        with self.assertRaises(ValueError):
            patches.fetch_wiilink("RMCP01", get="<html>Just a moment...</html>")
        self.assertEqual(patches.WIILINK["url"].format(id3="RMCP01"[:4]), "https://wfc.wiilink.ca/patches/RMCPD00.txt")


class CertsTest(unittest.TestCase):
    def test_ready_only_with_all_three(self):
        import tempfile
        from pathlib import Path
        from mkw_star_tracker.dolphincfg import Paths
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p = Paths(config=d / "cfg", game_settings=d / "user" / "GameSettings")
            (d / "user" / "Wii").mkdir(parents=True)
            self.assertFalse(patches.wii_certs_ready(p))
            for c in patches.CERTS:
                (d / "user" / "Wii" / c).write_bytes(b"x")
            self.assertTrue(patches.wii_certs_ready(p))
            (d / "cfg").mkdir()
            (d / "cfg" / "Dolphin.ini").write_text(f"[General]\nNANDRootPath = {d / 'nand'}\n")
            self.assertFalse(patches.wii_certs_ready(p))   # the moved folder has none


class NandTest(unittest.TestCase):
    def test_finds_bootmii_backups_by_size(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "BootMii").mkdir()
            with open(d / "BootMii" / "nand.bin", "wb") as f:   # sparse: only the size matters
                f.truncate(patches.NAND_BIN_SIZE)
            (d / "BootMii" / "keys.bin").write_bytes(b"k" * 0x400)
            (d / "other.bin").write_bytes(b"x" * 100)
            found = patches.nand_backups(d)
            self.assertEqual([(b["name"], b["keys"]) for b in found], [("nand.bin", True)])

    def test_imported_means_keys_in_the_wii_folder(self):
        import tempfile
        from pathlib import Path
        from mkw_star_tracker.dolphincfg import Paths
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p = Paths(config=d / "cfg", game_settings=d / "u" / "GameSettings")
            (d / "u" / "Wii").mkdir(parents=True)
            self.assertFalse(patches.console_imported(p))
            (d / "u" / "Wii" / "keys.bin").write_bytes(b"k")
            self.assertTrue(patches.console_imported(p))


class PrivateServerTest(unittest.TestCase):
    def test_address_is_cleaned(self):
        self.assertEqual(patches.clean_server(" HTTPS://WFC.Example.com/patches/ "), "wfc.example.com")
        for bad in ("", "localhost", "wfc example.com", "http://", "a..b.com", "x.c"):
            with self.assertRaises(ValueError):
                patches.clean_server(bad)

    def test_code_comes_from_the_server(self):
        seen = []
        import urllib.request
        real = urllib.request.urlopen
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, n): return b"C6000000 00000000\n"
        urllib.request.urlopen = lambda req, timeout=0: (seen.append(req.full_url), R())[1]
        try:
            self.assertEqual(patches.fetch_wiilink("RMCP01", server="wfc.example.com"), ["C6000000 00000000"])
        finally:
            urllib.request.urlopen = real
        self.assertEqual(seen, ["https://wfc.example.com/patches/RMCPD00.txt"])
