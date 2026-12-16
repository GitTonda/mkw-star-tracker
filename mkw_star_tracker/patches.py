"""Opt-in Gecko codes that make Mario Kart Wii nicer to play without touching how it scores,
and custom (HD) textures. Each code is copied as published by its author, per disc region,
and switched on or off in the game's own Dolphin settings file (see dolphincfg.set_gecko).
Nothing here changes races, items or the hidden score, so Star Tracker's reads stay right.
"""
from __future__ import annotations

from pathlib import Path

# Pretty Speedometer 2.0 by stebler: https://mariokartwii.com/showthread.php?tid=1730
# Draws your speed under the HUD, in the game's own font; 4:3, 16:9 and split-screen.
# It only adds a HUD control and reads the kart's speed: no race data is written.
SPEEDOMETER = {
    "RMCP01": [
        "C2857CA0 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "04857EDC 56B50630",
        "C25E88F0 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C2857F4C 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80846000",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27ED1D8 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809C 8063D728",
        "7C63FA14 88830B84",
        "3C60809C 806318F8",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C7814",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809C 80A5D728",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808063 618CDDB4",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25F8C88 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045F8D08 7C832378",
        "045F8D44 386DBFC4",
        "045CDDAC 2C14FFFF",
        "045CDDB0 4082000C",
    ],
    "RMCE01": [
        "C2836210 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "0483644C 56B50630",
        "C25D2204 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C28364BC 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80841C80",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27E392C 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809C 80638F68",
        "7C63FA14 88830B84",
        "3C60809C 8063D110",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C6CB4",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809C 80A58F68",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808060 618CC994",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25D83A4 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045D8424 7C832378",
        "045D8460 386DBFC4",
        "045C128C 2C14FFFF",
        "045C1290 4082000C",
    ],
    "RMCJ01": [
        "C285730C 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "04857548 56B50630",
        "C25E81CC 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C28575B8 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80845980",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27EC844 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809C 8063C788",
        "7C63FA14 88830B84",
        "3C60809C 80630958",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C7738",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809C 80A5C788",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808063 618CD420",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25F8564 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045F85E4 7C832378",
        "045F8620 386DBFC4",
        "045CD688 2C14FFFF",
        "045CD68C 4082000C",
    ],
    "RMCK01": [
        "C2846060 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "0484629C 56B50630",
        "C25D6A8C 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C284630C 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808037 80844020",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27DB598 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809B 8063BD68",
        "7C63FA14 88830B84",
        "3C60809B 8063FF38",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C787C",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809B 80A5BD68",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808062 618CC0CC",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25E70A8 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045E7128 7C832378",
        "045E7164 386DBFE4",
        "045BBD6C 2C14FFFF",
        "045BBD70 4082000C",
    ],
}

# Auto Press A at Wii Remote Strap Screen by Elias_: https://mariokartwii.com/showthread.php?tid=1349
# Moves past the strap screen (and the ESRB screen on NTSC-U) as soon as it appears.
SKIP_STRAP = {
    "RMCE01": ["040077C8 4E800020"],
    "RMCP01": ["040077C8 4E800020"],
    "RMCJ01": ["040077C8 4E800020"],
    "RMCK01": ["04007894 4E800020"],
}

PATCHES = [
    {"id": "skip_intro", "name": "Skip the strap screen", "author": "Elias_",
     "title": "Skip the intro screens",
     "why": "Goes straight past the Wii Remote strap warning (and the rating screen on American discs) at boot.",
     "source": "https://mariokartwii.com/showthread.php?tid=1349", "codes": SKIP_STRAP},
    {"id": "speedometer", "name": "Pretty Speedometer", "author": "stebler",
     "title": "Speedometer in the race HUD",
     "why": "Shows your speed in the corner of the screen during races, in the game's own lettering. "
            "Handy for feeling where mini-turbos and boosts really pay.",
     "source": "https://mariokartwii.com/showthread.php?tid=1730", "codes": SPEEDOMETER},
]

# Custom textures: Dolphin looks in <user>/Load/Textures/<game id> first, then <first 3 letters>.
TEXTURE_PACKS = [
    {"name": "Mario Kart Wii texture pack (Game Restorers)", "url": "https://sites.google.com/view/anton-retro/guides/pc/mario-kart-wii-texture-pack"},
    {"name": "Mario Kart Wii HD Remaster (Dolphin forums)", "url": "https://forums.dolphin-emu.org/Thread-mario-kart-wii-hd-remaster"},
]


def by_id(pid: str) -> dict | None:
    return next((p for p in PATCHES if p["id"] == pid), None)


def status(game_ini_text: str, game_id: str) -> list[dict]:
    """Each patch for this disc, with whether it's on."""
    from .dolphincfg import gecko_state
    _, enabled = gecko_state(game_ini_text)
    return [{"id": p["id"], "title": p["title"], "why": p["why"], "author": p["author"], "source": p["source"],
             "on": p["name"] in enabled, "available": game_id in p["codes"]} for p in PATCHES]


def texture_dirs(load_dir: Path, game_id: str) -> list[Path]:
    return [load_dir / "Textures" / game_id, load_dir / "Textures" / game_id[:3]]


def textures_installed(load_dir: Path, game_id: str) -> int:
    """How many texture files Dolphin would find for this game (0: no pack)."""
    n = 0
    for d in texture_dirs(load_dir, game_id):
        if d.is_dir():
            n += sum(1 for f in d.rglob("*") if f.suffix.lower() in (".png", ".dds"))
    return n


# ---------- installing a pack the player downloaded ----------
IMAGE_EXT = (".png", ".dds")
MARKER = ".star-tracker-pack.json"
_GAME_DIRS = {"rmc", "rmce01", "rmcp01", "rmcj01", "rmck01"}


class PackError(Exception):
    pass


def _plan(names: list[str]) -> list[tuple[str, str]]:
    """(name in the pack, path under the game's texture folder) for every texture.
    Packs put their textures under RMC/, RMCE01/, textures/RMC/ (Dolphin resource packs) or a folder
    of their own name: keep what's below the game-id folder, or below the folder all textures share."""
    imgs = [n.replace("\\", "/") for n in names if n.lower().endswith(IMAGE_EXT) and not n.endswith("/")]
    imgs = [n for n in imgs if "__MACOSX/" not in n]
    if not imgs:
        raise PackError("No textures (.png or .dds files) in it. Is this a Dolphin texture pack?")
    out = []
    for n in imgs:
        parts = [p for p in n.split("/") if p]
        cut = next((i + 1 for i, p in enumerate(parts) if p.lower() in _GAME_DIRS), None)
        out.append((n, parts, cut))
    if all(c is not None for _, _, c in out):
        rel = [(n, "/".join(p[c:])) for n, p, c in out]
    else:   # strip the folders every texture sits in
        common = 0
        first = out[0][1]
        while common < len(first) - 1 and all(len(p) > common + 1 and p[common] == first[common] for _, p, _ in out):
            common += 1
        rel = [(n, "/".join(p[common:])) for n, p, _ in out]
    for _, r in rel:   # never outside the texture folder
        if not r or r.startswith("/") or any(x in ("..", "") for x in r.split("/")):
            raise PackError(f"The pack has a file with a path that isn't safe to unpack: {r!r}")
    return rel


def install_pack(src: Path, dest: Path, progress=lambda done, total: None) -> int:
    """Unpack a texture pack (a .zip, or an unzipped folder) into `dest` (Load/Textures/<game id>).
    Textures already there that Star Tracker didn't put there are moved aside, not deleted.
    Returns how many textures were installed."""
    import json
    import shutil
    import time
    import zipfile
    src = Path(src)
    if src.is_dir():
        files = {str(f.relative_to(src)).replace("\\", "/"): f for f in src.rglob("*") if f.is_file()}
        plan = _plan(list(files))
        read = lambda n: files[n].read_bytes()  # noqa: E731
        zf = None
    elif zipfile.is_zipfile(src):
        zf = zipfile.ZipFile(src)
        plan = _plan(zf.namelist())
        read = zf.read
    else:
        raise PackError("That isn't a .zip file or a folder. Unzip .rar or .7z packs first, then pick the folder.")
    try:
        if dest.exists() and any(dest.iterdir()):
            if (dest / MARKER).exists():
                shutil.rmtree(dest)
            else:
                dest.rename(dest.with_name(f"{dest.name}.before-star-tracker-{time.strftime('%Y%m%d-%H%M%S')}"))
        tmp = dest.with_name(dest.name + ".installing")
        if tmp.exists():
            shutil.rmtree(tmp)
        for i, (name, rel) in enumerate(plan):
            out = tmp / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(read(name))
            if i % 50 == 0:
                progress(i, len(plan))
        (tmp / MARKER).write_text(json.dumps({"source": src.name, "textures": len(plan),
                                              "installed": time.strftime("%Y-%m-%d %H:%M")}))
        if dest.exists():
            dest.rmdir()
        tmp.rename(dest)
    finally:
        if zf is not None:
            zf.close()
    progress(len(plan), len(plan))
    return len(plan)


def installed_pack(dest: Path) -> dict | None:
    """What Star Tracker installed there, if it did."""
    import json
    try:
        return json.loads((dest / MARKER).read_text())
    except (OSError, ValueError):
        return None


def remove_pack(dest: Path) -> bool:
    """Remove a pack Star Tracker installed (only that: a folder without its marker is left alone)."""
    import shutil
    if installed_pack(dest) is None:
        return False
    shutil.rmtree(dest)
    return True


_found_cache: dict[tuple[str, float, int], bool] = {}


def looks_like_pack(zip_path: Path) -> bool:
    """A finished .zip with Mario Kart Wii textures in it (an RMC folder or Dolphin's tex1_ names)."""
    import zipfile
    try:
        st = zip_path.stat()
    except OSError:
        return False
    key = (str(zip_path), st.st_mtime, st.st_size)
    if key not in _found_cache:
        ok = False
        try:
            if zipfile.is_zipfile(zip_path):   # a download still running has no central directory yet
                with zipfile.ZipFile(zip_path) as z:
                    names = z.namelist()
                _plan(names)
                low = [n.lower() for n in names]
                ok = any(("rmc" in p) for n in low for p in n.split("/")[:-1]) or \
                    sum(1 for n in low if n.rsplit("/", 1)[-1].startswith("tex1_")) >= 20
        except (OSError, PackError, ValueError, zipfile.BadZipFile):
            ok = False
        _found_cache[key] = ok
    return _found_cache[key]


def packs_in(folder: Path, limit: int = 3) -> list[Path]:
    """Texture pack zips sitting in a folder (Downloads), newest first."""
    try:
        zips = sorted((p for p in folder.iterdir() if p.suffix.lower() == ".zip" and p.is_file()),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:40]
    except OSError:
        return []
    return [p for p in zips if looks_like_pack(p)][:limit]
