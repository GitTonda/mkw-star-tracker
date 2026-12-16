"""Start Mario Kart Wii in Dolphin from the app: find Dolphin, find the game, launch.

Dolphin's own command line does the work: `-e <file>` boots the game and `-b` (batch) closes
Dolphin when the game is stopped, so nothing is left behind. The game is found in the folders
Dolphin's game list uses (Dolphin.ini [General] ISOPath0..N), and recognised by the game ID in
the disc header, not by its file name.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import dolphincfg
from .game import RACE_CONFIG

EXTS = (".iso", ".wbfs", ".rvz", ".wia", ".ciso", ".gcz")
# where the 6-character game ID sits in each format
ID_AT = {".iso": 0, ".wbfs": 0x200, ".rvz": 0x58, ".wia": 0x58, ".ciso": 0x8000}
FLATPAK_ID = "org.DolphinEmu.dolphin-emu"
SCAN_EVERY = 30.0
MAX_FILES = 2000      # a game folder pointed at a whole drive: stop looking after this many files


def game_id(path: Path) -> str:
    """The disc's game ID ("RMCE01"), or "" if unknown. GCZ is compressed: its name decides."""
    ext = path.suffix.lower()
    if ext == ".gcz":
        return "RMC?01" if "mario kart wii" in path.name.lower() else ""
    at = ID_AT.get(ext)
    if at is None:
        return ""
    try:
        with open(path, "rb") as f:
            f.seek(at)
            raw = f.read(6)
    except OSError:
        return ""
    try:
        return raw.decode("ascii") if len(raw) == 6 and raw.isalnum() else ""
    except UnicodeDecodeError:
        return ""


def is_mkw(gid: str) -> bool:
    return gid in RACE_CONFIG or gid == "RMC?01"


def game_folders(paths) -> list[tuple[Path, bool]]:
    """(folder, recursive) for each game folder in Dolphin's settings."""
    if paths is None:
        return []
    g = dolphincfg.read_ini(paths.config / "Dolphin.ini").get("General", {})
    rec = g.get("RecursiveISOPaths", "False").strip().lower() == "true"
    try:
        n = int(g.get("ISOPaths", "0"))
    except ValueError:
        n = 0
    out = []
    for i in range(max(n, 0)):
        p = g.get(f"ISOPath{i}", "").strip()
        if p:
            out.append((Path(os.path.expanduser(p)), rec))
    return out


def scan(folders: list[tuple[Path, bool]]) -> list[tuple[Path, str]]:
    """Every Mario Kart Wii disc in these folders, with its game ID."""
    found, seen = [], 0
    for folder, rec in folders:
        try:
            it = folder.rglob("*") if rec else folder.iterdir()
            for p in it:
                seen += 1
                if seen > MAX_FILES:
                    return found
                if p.suffix.lower() in EXTS and p.is_file():
                    gid = game_id(p)
                    if is_mkw(gid):
                        found.append((p, gid))
        except OSError:
            continue
    return found


def pick(found: list[tuple[Path, str]], region: str = "") -> Path | None:
    """Your save's region first (RMCE...), then the most recently changed file."""
    if not found:
        return None

    def key(item):
        p, gid = item
        try:
            m = p.stat().st_mtime
        except OSError:
            m = 0
        return (bool(region) and gid.startswith(region), m)
    return max(found, key=key)[0]


def dolphin_command(cfg: dict) -> list[str] | None:
    """How to start Dolphin here, or None if it can't be found."""
    for k in ("dolphin_exe", "dolphin_last_exe"):
        exe = cfg.get(k)
        if exe and Path(exe).is_file():
            return _wrap(exe)
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                     os.environ.get("LOCALAPPDATA")):
            if base:
                for sub in ("Dolphin", "Dolphin Emulator", r"Programs\Dolphin"):
                    exe = Path(base) / sub / "Dolphin.exe"
                    if exe.is_file():
                        return [str(exe)]
        return None
    if sys.platform == "darwin":
        for app in (Path("/Applications/Dolphin.app"), Path.home() / "Applications" / "Dolphin.app"):
            if app.is_dir():
                return ["open", "-a", str(app), "--args"]
        return None
    for name in ("dolphin-emu", "dolphin-emu-qt"):
        exe = shutil.which(name)
        if exe:
            return [exe]
    flatpak = shutil.which("flatpak")
    if flatpak and _has_flatpak(flatpak):
        return [flatpak, "run", FLATPAK_ID]
    return None


def _wrap(exe: str) -> list[str]:
    if sys.platform == "darwin" and ".app/" in exe:
        return ["open", "-a", exe.split(".app/")[0] + ".app", "--args"]
    return [exe]


def _has_flatpak(flatpak: str) -> bool:
    try:
        r = subprocess.run([flatpak, "info", FLATPAK_ID], capture_output=True, timeout=3)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class Launcher:
    """Remembers what it found (a rescan at most every 30 s) and starts the game."""

    def __init__(self) -> None:
        self._at = -SCAN_EVERY
        self._state: dict = {}
        self.proc: subprocess.Popen | None = None   # the Dolphin we started

    def reap(self) -> None:
        """Collect our Dolphin once it has exited (else it lingers as a zombie that looks running)."""
        if self.proc is not None and self.proc.poll() is not None:
            self.proc = None

    def state(self, cfg: dict, region: str = "", force: bool = False) -> dict:
        now = time.monotonic()
        if force or now - self._at >= SCAN_EVERY:
            self._at = now
            self._state = self._find(cfg, region)
        return self._state

    def _find(self, cfg: dict, region: str) -> dict:
        cmd = dolphin_command(cfg)
        game, picked = None, False
        gp = cfg.get("game_path")
        if gp and Path(gp).is_file():
            game, picked = Path(gp), True
        else:
            game = pick(scan(game_folders(dolphincfg.paths(cfg.get("dolphin_last_exe")))), region)
        error = ("Star Tracker can't find Dolphin. Open it once by hand and Star Tracker remembers where it is."
                 if not cmd else "" if game else
                 "Star Tracker can't find Mario Kart Wii in Dolphin's game folders. Pick the file below.")
        return {"ready": bool(cmd and game), "dolphin": bool(cmd), "game": game.name if game else "",
                "path": str(game) if game else "", "picked": picked, "error": error, "cmd": cmd}

    def launch(self, cfg: dict, region: str = "") -> str:
        """Start the game; returns "" or what went wrong (for a toast)."""
        from .transfer import dolphin_running
        if dolphin_running():
            return "Dolphin is already open."
        st = self.state(cfg, region, force=True)
        if not st["ready"]:
            return st["error"]
        args = [*st["cmd"], "-b", "-e", st["path"]]
        if sys.platform == "win32":   # exclusive fullscreen hides every other window, the overlay too
            args[-2:-2] = ["-C", "Graphics.Settings.BorderlessFullscreen=True"]   # Dolphin calls GFX.ini "Graphics"
        kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if sys.platform == "win32":
            kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kw["start_new_session"] = True
        try:
            self.proc = subprocess.Popen(args, **kw)  # noqa: S603 - Dolphin and a file path we found
        except OSError as e:
            return f"Dolphin didn't start: {e}"
        return ""


def process_exe(pid: int) -> str | None:
    """The executable of a running process (to remember where Dolphin is)."""
    try:
        if sys.platform.startswith("linux"):
            exe = os.readlink(f"/proc/{pid}/exe")
            return exe if Path(exe).is_file() else None   # a Flatpak's /app/... isn't on this side
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return None
            try:
                buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
                return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else None
            finally:
                k32.CloseHandle(h)
        if sys.platform == "darwin":
            out = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True, timeout=2).stdout
            return out.strip() or None
    except (OSError, subprocess.SubprocessError, AttributeError):
        return None
    return None
