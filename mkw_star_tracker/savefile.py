"""Read Mario Kart Wii's save file (rksys.dat) from Dolphin's emulated NAND.

Layout: mkwiiki.org/wiki/Rksys.dat, cross-checked with TeamWheelWizard's
RksysParser and a real save. Read-only: this module never writes the file.
"""
from __future__ import annotations

import hashlib
import os
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

SAVE_SIZE = 0x2BC000
MAGIC = b"RKSD0006"
LICENSE_BASE, LICENSE_STRIDE = 0x08, 0x8CC0

# Offsets inside a license (RKPD) block
L_STAFF = 0x0C                        # u32, one bit per course whose staff ghost you beat
L_UNLOCKS = 0x30                       # two u32: characters, vehicles, cups won, Mirror (see unlocks.py)
L_NAME, L_PID = 0x14, 0x5C
L_WINS, L_LOSSES = 0x98, 0x9C          # offline VS
L_WFC_WINS, L_WFC_LOSSES = 0xA8, 0xAC  # online VS
L_VR, L_BR, L_RACES = 0xB0, 0xB2, 0xB4
L_DISTANCE, L_ITEM_HITS, L_TRICKS, L_FIRSTS = 0xC4, 0xD0, 0xD8, 0xDC
L_COURSE_RACES = 0x166                 # 32 x u16, retail course-id order
L_CUPS, CUP_STRIDE = 0x1C0, 0x60       # 4 classes x 8 cups
L_TT_BEST = 0xDC0                      # rank-1 time trial per course, 0x60 each, by save course id (TT_SLOTS)
# Time Trial records (and the staff ghost bits) are indexed by the game's own save course id,
# not by course id like the race counts: Luigi Circuit 0, GCN Peach Beach 0x18 and so on (Pulsar's
# SaveCourseId in Identifiers.hpp; checked on a real save with Luigi Circuit and Peach Beach records).
# Save index -> course id:
TT_SLOTS = (8, 1, 2, 4, 0, 5, 6, 7, 9, 15, 3, 11, 10, 14, 12, 13,
            31, 25, 24, 30, 27, 26, 29, 28, 16, 17, 18, 19, 20, 21, 22, 23)

CLASSES = ("50cc", "100cc", "150cc", "Mirror")
CUPS = ("Mushroom", "Flower", "Star", "Special", "Shell", "Banana", "Leaf", "Lightning")
TROPHIES = ("gold", "silver", "bronze", "none")
RANKS = ("3 stars", "2 stars", "1 star", "A", "B", "C", "D", "E", "F")
TITLE_HEX = {"RMCE": "524d4345", "RMCP": "524d4350", "RMCJ": "524d434a", "RMCK": "524d434b"}


class SaveError(Exception):
    pass


@dataclass
class CupRecord:
    engine_class: int   # 0..3 (CLASSES)
    cup: int            # 0..7 (CUPS)
    completed: bool
    trophy: int         # 0 gold .. 3 none
    rank: int           # 0 = 3 stars .. 8 = F

    @property
    def three_stars(self) -> bool:
        return self.completed and self.rank == 0


@dataclass
class TimeTrial:
    course: int
    ms: int             # total milliseconds


@dataclass
class License:
    slot: int
    name: str
    friend_code: str
    vr: int
    br: int
    races: int
    wins: int
    losses: int
    online_wins: int
    online_losses: int
    firsts: int
    item_hits: int
    tricks: int
    distance_km: float
    course_races: list[int] = field(default_factory=list)
    cups: list[CupRecord] = field(default_factory=list)       # 32, class-major
    time_trials: list[TimeTrial] = field(default_factory=list)
    unlock_flags: tuple[int, int] = (0, 0)
    staff_beaten: int = 0       # Expert Staff Ghosts unlocked (beating a course's staff ghost unlocks it)
    online_races: int = 0       # online VS wins + losses (offsets from community docs, unverified)
    ghost_races: int = 0        # online ghost race wins + losses (same)

    def cup(self, engine_class: int, cup: int) -> CupRecord:
        return self.cups[engine_class * 8 + cup]

    @property
    def three_star_count(self) -> int:
        return sum(c.three_stars for c in self.cups)


@dataclass
class Save:
    path: str
    region: str
    licenses: list[License]


def friend_code(pid: int) -> str:
    """Wii friend code from the profile id (same algorithm as the game)."""
    if not pid:
        return ""
    data = struct.pack("<I", pid) + b"JCMR"  # pid (LE) + reversed game id
    check = hashlib.md5(data).digest()[0] >> 1
    fc = f"{(check << 32) | pid:012d}"
    return f"{fc[0:4]}-{fc[4:8]}-{fc[8:12]}"


def _time24(b: bytes, off: int) -> int:
    v = int.from_bytes(b[off:off + 3], "big")
    m, s, ms = v >> 17, (v >> 10) & 0x7F, v & 0x3FF
    return (m * 60 + s) * 1000 + ms


def parse(data: bytes, path: str = "", region: str = "") -> Save:
    if len(data) < LICENSE_BASE + 4 * LICENSE_STRIDE or data[:8] != MAGIC:
        raise SaveError("not a Mario Kart Wii save (rksys.dat)")
    licenses = []
    for slot in range(4):
        b = LICENSE_BASE + slot * LICENSE_STRIDE
        if data[b:b + 4] != b"RKPD":
            continue
        u16 = lambda o: struct.unpack_from(">H", data, b + o)[0]  # noqa: E731
        s32 = lambda o: struct.unpack_from(">i", data, b + o)[0]  # noqa: E731
        name = data[b + L_NAME:b + L_NAME + 20].decode("utf-16-be", "replace").split("\0")[0]
        cups = []
        for i in range(32):
            o = b + L_CUPS + i * CUP_STRIDE
            cups.append(CupRecord(i // 8, i % 8, bool(data[o + 0x52] >> 7),
                                  data[o + 0x4F] >> 6, data[o + 0x51] & 0xF))
        tts = []
        for c in range(32):
            ms = _time24(data, b + L_TT_BEST + c * 0x60 + 0x4C)
            if ms:
                tts.append(TimeTrial(TT_SLOTS[c], ms))
        licenses.append(License(
            slot=slot, name=name or "(no name)",
            friend_code=friend_code(struct.unpack_from(">I", data, b + L_PID)[0]),
            vr=u16(L_VR), br=u16(L_BR), races=s32(L_RACES),
            wins=s32(L_WINS), losses=s32(L_LOSSES),
            online_wins=s32(L_WFC_WINS), online_losses=s32(L_WFC_LOSSES),
            firsts=s32(L_FIRSTS), item_hits=s32(L_ITEM_HITS), tricks=s32(L_TRICKS),
            distance_km=max(0.0, struct.unpack_from(">f", data, b + L_DISTANCE)[0]),
            course_races=list(struct.unpack_from(">32H", data, b + L_COURSE_RACES)),
            cups=cups, time_trials=tts,
            unlock_flags=struct.unpack_from(">II", data, b + L_UNLOCKS),
            staff_beaten=bin(struct.unpack_from(">I", data, b + L_STAFF)[0]).count("1"),
            online_races=max(0, s32(0x98)) + max(0, s32(0x9C)),
            ghost_races=max(0, s32(0xA8)) + max(0, s32(0xAC)),
        ))
    return Save(path, region, licenses)


def load(path: str | os.PathLike) -> Save:
    p = Path(path)
    region = next((r for r, h in TITLE_HEX.items() if h in p.parts), "")
    try:
        return parse(p.read_bytes(), str(p), region)
    except OSError as e:
        raise SaveError(f"cannot read {p}: {e.strerror}") from e


def dolphin_user_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "win32":
        appdata = Path((os.environ.get("APPDATA") or home / "AppData" / "Roaming"))
        return [appdata / "Dolphin Emulator", home / "Documents" / "Dolphin Emulator"]
    if sys.platform == "darwin":
        return [home / "Library" / "Application Support" / "Dolphin"]
    xdg = Path((os.environ.get("XDG_DATA_HOME") or home / ".local" / "share"))
    return [xdg / "dolphin-emu", home / ".dolphin-emu",
            home / ".var" / "app" / "org.DolphinEmu.dolphin-emu" / "data" / "dolphin-emu"]


def find_saves(extra: str | None = None) -> list[Path]:
    """Every rksys.dat found, most recently written first."""
    found = []
    if extra:
        p = Path(extra).expanduser()
        found.append(p if p.is_file() else p / "rksys.dat")
    for root in dolphin_user_dirs():
        for hexid in TITLE_HEX.values():
            p = root / "Wii" / "title" / "00010004" / hexid / "data" / "rksys.dat"
            if p.is_file():
                found.append(p)
    found = [p for p in dict.fromkeys(found) if p.is_file()]
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


class SaveWatcher:
    """Reloads the save only when its modification time changes."""

    def __init__(self, override: str | None = None) -> None:
        self.override = override
        self.path: Path | None = None
        self.mtime = 0.0
        self.save: Save | None = None
        self.error = ""

    def refresh(self) -> bool:
        """True when a new version was loaded."""
        saves = find_saves(self.override)
        if not saves:
            self.save, self.error = None, "Save file not found"
            return False
        p = saves[0]
        try:
            mtime = p.stat().st_mtime
        except OSError:
            return False
        if p == self.path and mtime == self.mtime:
            return False
        try:
            self.save, self.error = load(p), ""
        except SaveError as e:
            self.save, self.error = None, str(e)
            return False
        self.path, self.mtime = p, mtime
        return True
