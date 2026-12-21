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

    def test_on_together_as_one_combined_code(self):
        from mkw_star_tracker.dolphincfg import gecko_state
        combo = patches.COMBOS[0]["name"]
        st = lambda t: {x["id"]: x["on"] for x in patches.status(t, "RMCP01")}
        text = patches.switch("", "speedometer", "RMCP01", True)
        text = patches.switch(text, "mt_meter", "RMCP01", True)
        self.assertEqual((st(text)["speedometer"], st(text)["mt_meter"]), (True, True))
        have, on = gecko_state(text)
        self.assertEqual((have, on), ({combo}, {combo}))            # one code, not two fighting over the hooks
        self.assertIn(patches.SPEED_MT["RMCP01"][0], text)
        text = patches.switch(text, "speedometer", "RMCP01", False)  # the meter stays, on its own
        self.assertEqual(gecko_state(text), ({"Mini-turbo Meter"}, {"Mini-turbo Meter"}))
        self.assertEqual((st(text)["speedometer"], st(text)["mt_meter"]), (False, True))
        text = patches.switch(text, "speedometer", "RMCP01", True)
        text = patches.switch(text, "mt_meter", "RMCP01", False)
        self.assertEqual(gecko_state(text), ({"Pretty Speedometer"}, {"Pretty Speedometer"}))
        text = patches.switch(text, "speedometer", "RMCP01", False)
        self.assertFalse(any(x["on"] for x in patches.status(text, "RMCP01")))
        self.assertEqual(gecko_state(text), (set(), set()))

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
        self.assertEqual(patches.code_lines(text), len(patches.SPEED_MT["RMCE01"]))


class SpeedAndMeterTest(unittest.TestCase):
    def test_is_the_speedometer_with_three_blocks_changed(self):
        for g in GAME_IDS:
            both, speedo = gecko_blocks(patches.SPEED_MT[g]), gecko_blocks(patches.SPEEDOMETER[g])
            self.assertEqual([b[:2] for b in both], [b[:2] for b in speedo], g)
            changed = [i for i, (x, y) in enumerate(zip(both, speedo)) if x != y]
            self.assertEqual(changed, [0, 3, 4], g)   # control count, placing, per-frame text
            self.assertEqual(both[0][2][:3], ["7C63F214", "7C63F214", "83E1001C"])   # two per player
            fmt, old = both[4][2], speedo[4][2]
            def body(ws):
                ws = list(ws)
                while ws[-1] in ("00000000", "60000000"):
                    ws.pop()
                return ws
            code = body(old)
            self.assertEqual(body(fmt)[-len(code):], code)   # the speedometer's own block, word for word
            self.assertEqual(fmt[:2], ["887E0081", "2C030002"])   # tag 2: the mini-turbo number
            for w in ("A90300FC", "A12300FE", "A1430100"):
                self.assertIn(w, fmt)
            self.assertEqual(body(both[3][2])[-1], "38600208")   # li r3, 0x208: the replaced instruction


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
