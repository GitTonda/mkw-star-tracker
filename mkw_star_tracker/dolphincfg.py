"""Dolphin's settings for Mario Kart Wii: where they live, what's in effect, and changing
only the game's own settings file (GameSettings/RMCE01.ini etc.), with a backup and undo.

Dolphin layers its config: its defaults, then the global files (Config/Dolphin.ini,
Config/GFX.ini), then per-game files (Sys, then User/GameSettings/<id>.ini, highest). A
per-game file is read when the game boots, so changes apply at the next start of the game.
We never touch the global files, so other games keep their settings.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .config import data_dir

GAME_IDS = ("RMCE01", "RMCP01", "RMCJ01", "RMCK01")

# The settings we read: (game-ini section, key) -> (global file, global section, Dolphin's default)
KEYS = {
    ("Core", "CPUThread"): ("Dolphin.ini", "Core", "False"),
    ("Core", "GFXBackend"): ("Dolphin.ini", "Core", "D3D" if sys.platform == "win32" else "OGL"),
    ("Core", "EnableCheats"): ("Dolphin.ini", "Core", "False"),
    ("Video_Settings", "HiresTextures"): ("GFX.ini", "Settings", "False"),
    ("Video_Settings", "ShaderCompilationMode"): ("GFX.ini", "Settings", "0"),
    ("Video_Settings", "WaitForShadersBeforeStarting"): ("GFX.ini", "Settings", "False"),
    ("Video_Settings", "InternalResolution"): ("GFX.ini", "Settings", "1"),
    ("Video_Enhancements", "MaxAnisotropy"): ("GFX.ini", "Enhancements", "-1"),
    ("Video_Settings", "BorderlessFullscreen"): ("GFX.ini", "Settings", "False"),
}


@dataclass
class Paths:
    config: Path        # Dolphin.ini, GFX.ini
    game_settings: Path  # <id>.ini

    def game_ini(self, game_id: str) -> Path:
        return self.game_settings / f"{game_id}.ini"

    @property
    def load(self) -> Path:   # Load/Textures, next to GameSettings in Dolphin's user folder
        return self.game_settings.parent / "Load"


# ---------- where Dolphin keeps its files ----------
def paths(exe: str | None = None) -> Paths | None:
    """Dolphin's user folders, in Dolphin's own order (UICommon::SetUserDirectory)."""
    roots = []
    if exe and (Path(exe).parent / "portable.txt").exists():
        roots.append(Path(exe).parent / "User")
    if os.environ.get("DOLPHIN_EMU_USERPATH"):
        roots.append(Path(os.environ["DOLPHIN_EMU_USERPATH"]))
    if sys.platform == "win32":
        roots += _windows_roots(exe)
    else:
        home = Path.home()
        if (home / ".dolphin-emu").is_dir():
            roots.append(home / ".dolphin-emu")
        for root in roots:
            if root.is_dir():
                return Paths(root / "Config", root / "GameSettings")
        xdg_c = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "dolphin-emu"
        xdg_d = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "dolphin-emu"
        flat = home / ".var" / "app" / "org.DolphinEmu.dolphin-emu"
        native, flatpak = Paths(xdg_c, xdg_d / "GameSettings"), Paths(flat / "config" / "dolphin-emu",
                                                                         flat / "data" / "dolphin-emu" / "GameSettings")
        candidates = [p for p in (native, flatpak) if (p.config / "Dolphin.ini").exists()]
        if not candidates:
            return native if xdg_c.is_dir() else None
        return max(candidates, key=lambda p: (p.config / "Dolphin.ini").stat().st_mtime)
    for root in roots:
        if root.is_dir():
            return Paths(root / "Config", root / "GameSettings")
    return None


def _windows_roots(exe: str | None) -> list[Path]:
    out = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Dolphin Emulator") as k:
            try:
                if winreg.QueryValueEx(k, "LocalUserConfig")[0] and exe:
                    out.append(Path(exe).parent / "User")
            except OSError:
                pass
            try:
                out.append(Path(winreg.QueryValueEx(k, "UserConfigPath")[0]))
            except OSError:
                pass
    except (ImportError, OSError):
        pass
    home = Path.home()
    docs = home / "Documents" / "Dolphin Emulator"
    if docs.is_dir():
        out.append(docs)
    out.append(Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "Dolphin Emulator")
    return out


def time_played_ms(p: Paths | None) -> int | None:
    """How long Dolphin has run Mario Kart Wii (any region), from its own TimePlayed.ini
    ([TimePlayed] RMCE01 = 0x<milliseconds>). None if Dolphin hasn't recorded any."""
    if p is None:
        return None
    sec = read_ini(p.config / "TimePlayed.ini").get("TimePlayed", {})
    total, seen = 0, False
    for k, v in sec.items():
        if k.upper().startswith("RMC"):
            try:
                total += int(v, 0)
                seen = True
            except ValueError:
                pass
    return total if seen else None


# ---------- INI: read, and edit keeping every other line ----------
_SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_KEY = re.compile(r"^\s*([^=#;\s][^=]*?)\s*=\s*(.*?)\s*$")


def read_ini(path: Path) -> dict[str, dict[str, str]]:
    try:
        return read_ini_text(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def read_ini_text(text: str) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    sec = None
    for line in text.splitlines():
        m = _SECTION.match(line)
        if m:
            sec = out.setdefault(m.group(1), {})
            continue
        if sec is not None:
            k = _KEY.match(line)
            if k:
                sec[k.group(1)] = k.group(2)
            elif line.strip() and not line.lstrip().startswith(("#", ";")):
                sec.setdefault("", "")
                sec[""] += line.strip() + "\n"   # bare lines (Gecko names) kept for lookups
    return out


def edit_ini(text: str, sets: dict[tuple[str, str], str], lines: dict[str, list[str]] | None = None) -> str:
    """Set section/key values and add bare lines to sections; every other line stays as it was."""
    rows = text.splitlines()
    for (sec, key), value in sets.items():
        start, end = _section_span(rows, sec)
        if start is None:
            rows += ([""] if rows and rows[-1].strip() else []) + [f"[{sec}]", f"{key} = {value}"]
            continue
        for i in range(start + 1, end):
            k = _KEY.match(rows[i])
            if k and k.group(1) == key:
                rows[i] = f"{key} = {value}"
                break
        else:
            at = end
            while at > start + 1 and not rows[at - 1].strip():
                at -= 1
            rows.insert(at, f"{key} = {value}")
    for sec, add in (lines or {}).items():
        start, end = _section_span(rows, sec)
        if start is None:
            rows += ([""] if rows and rows[-1].strip() else []) + [f"[{sec}]"] + add
            continue
        have = {r.strip() for r in rows[start + 1:end]}
        new = [a for a in add if a.strip() not in have]
        at = end
        while at > start + 1 and not rows[at - 1].strip():
            at -= 1
        rows[at:at] = new
    return "\n".join(rows) + "\n"


# ---------- Gecko codes in a game's settings file ----------
# [Gecko] holds each code as "$Name [Author]" followed by its lines; [Gecko_Enabled] lists "$Name" per code that's on.
def gecko_state(text: str) -> tuple[set[str], set[str]]:
    """(names of the codes written in the file, names switched on)."""
    rows = text.splitlines()
    def names(sec):
        start, end = _section_span(rows, sec)
        if start is None:
            return set()
        return {_gecko_name(r) for r in rows[start + 1:end] if r.strip().startswith("$")}
    return names("Gecko"), names("Gecko_Enabled")


def gecko_lines(text: str) -> int:
    """How many code lines the switched-on codes hold (what Dolphin has to fit in the game's memory)."""
    rows = text.splitlines()
    _, enabled = gecko_state(text)
    start, end = _section_span(rows, "Gecko")
    if start is None:
        return 0
    n, on = 0, False
    for r in rows[start + 1:end]:
        r = r.strip()
        if r.startswith("$"):
            on = _gecko_name(r) in enabled
        elif on and _CODE_LINE.match(r):
            n += 1
    return n


_CODE_LINE = re.compile(r"^[0-9A-Fa-f]{8} [0-9A-Fa-f]{8}$")


def _gecko_name(line: str) -> str:
    """'$Skip intro [Someone]' -> 'Skip intro' (Dolphin reads the trailing [..] as the author)."""
    n = line.strip()[1:]
    return re.sub(r"\s*\[[^\]]*\]\s*$", "", n).strip()


def gecko_code(text: str, name: str) -> list[str]:
    """The code lines written for one code in [Gecko] (empty when it isn't there)."""
    rows = text.splitlines()
    start, end = _section_span(rows, "Gecko")
    if start is None:
        return []
    out, mine = [], False
    for r in rows[start + 1:end]:
        if r.strip().startswith("$"):
            mine = _gecko_name(r) == name
        elif mine and _CODE_LINE.match(r.strip()):
            out.append(r.strip().upper())
    return out


def drop_gecko(text: str, name: str) -> str:
    """Take one code out: its block (its $ line and its lines) in [Gecko] and its switch in [Gecko_Enabled].
    Other codes stay as they are."""
    rows = text.splitlines()
    for section in ("Gecko", "Gecko_Enabled"):
        start, end = _section_span(rows, section)
        if start is None:
            continue
        out, skip = rows[:start + 1], False
        for r in rows[start + 1:end]:
            if r.strip().startswith("$"):
                skip = _gecko_name(r) == name
            elif section == "Gecko_Enabled":
                skip = False
            if not skip:
                out.append(r)
        rows = out + rows[end:]
    return "\n".join(rows) + "\n"


def set_gecko(text: str, name: str, author: str, code: list[str], on: bool) -> str:
    """Write the code into [Gecko] if it isn't there, and switch it on or off in [Gecko_Enabled].
    The code's own lines are written as given, never merged with other codes' lines."""
    rows = text.splitlines()
    have, enabled = gecko_state(text)
    if on and name not in have:
        block = [f"${name} [{author}]" if author else f"${name}"] + code
        start, end = _section_span(rows, "Gecko")
        if start is None:
            rows += ([""] if rows and rows[-1].strip() else []) + ["[Gecko]"] + block
        else:
            at = end
            while at > start + 1 and not rows[at - 1].strip():
                at -= 1
            rows[at:at] = block
    start, end = _section_span(rows, "Gecko_Enabled")
    if on and name not in enabled:
        if start is None:
            rows += ([""] if rows and rows[-1].strip() else []) + ["[Gecko_Enabled]", f"${name}"]
        else:
            at = end
            while at > start + 1 and not rows[at - 1].strip():
                at -= 1
            rows.insert(at, f"${name}")
    elif not on and start is not None:
        rows = rows[:start + 1] + [r for r in rows[start + 1:end] if not (r.strip().startswith("$") and _gecko_name(r) == name)] + rows[end:]
    return "\n".join(rows) + "\n"


def _section_span(rows: list[str], sec: str) -> tuple[int | None, int]:
    start = None
    for i, r in enumerate(rows):
        m = _SECTION.match(r)
        if m:
            if start is not None:
                return start, i
            if m.group(1) == sec:
                start = i
    return start, len(rows)


# ---------- what's in effect ----------
def effective(p: Paths, game_id: str) -> dict[str, str]:
    """Each setting we care about as Dolphin will use it at the next boot of this game."""
    glob = {"Dolphin.ini": read_ini(p.config / "Dolphin.ini"), "GFX.ini": read_ini(p.config / "GFX.ini")}
    game = {}
    for name in (game_id[:3], game_id):  # RMC.ini, then RMCE01.ini (most specific wins)
        for sec, vals in read_ini(p.game_settings / f"{name}.ini").items():
            game.setdefault(sec, {}).update(vals)
    out = {}
    for (sec, key), (gfile, gsec, default) in KEYS.items():
        out[f"{sec}.{key}"] = game.get(sec, {}).get(key) or glob[gfile].get(gsec, {}).get(key) or default
    out["Gecko.Force30"] = str("$Force 30 FPS" in game.get("Gecko_Enabled", {}).get("", ""))
    return out


def live(titles: list[str]) -> dict:
    """What the running game uses, from Dolphin's window title:
    'Dolphin 2609 | JIT64 SC | OpenGL | HLE | Mario Kart Wii (RMCE01)'."""
    for t in titles:
        parts = [x.strip() for x in t.split("|")]
        if len(parts) >= 4 and any("(RMC" in x for x in parts):
            cpu = parts[1].split()
            return {"cpu_core": cpu[0] if cpu else "", "dual_core": len(cpu) > 1 and cpu[1] == "DC",
                    "backend": parts[2], "dsp": parts[3]}
    return {}


# ---------- apply and undo, with a backup ----------
def _backups() -> Path:
    return data_dir() / "dolphin-backup"


def apply(p: Paths, game_id: str, sets: dict[tuple[str, str], str], lines: dict[str, list[str]] | None = None,
          edit=None) -> Path:
    """Change the game's settings file. Keeps the previous version (or the fact there was none)."""
    if game_id not in GAME_IDS:
        raise ValueError(f"not a Mario Kart Wii game id: {game_id}")
    target = p.game_ini(game_id)
    _backups().mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    record = {"file": str(target), "existed": target.exists(), "time": stamp}
    if target.exists():
        backup = _backups() / f"{game_id}.{stamp}.ini"
        shutil.copy2(target, backup)
        record["backup"] = str(backup)
    old = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
    new = edit_ini(old, sets, lines)
    if edit is not None:   # e.g. switching a Gecko code on or off
        new = edit(new)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".ini.tmp")
    tmp.write_text(new, encoding="utf-8")
    os.replace(tmp, target)
    log = _undo_log()
    log.append(record)
    (_backups() / "undo.json").write_text(json.dumps(log[-20:], indent=1))
    return target


def _undo_log() -> list:
    try:
        return json.loads((_backups() / "undo.json").read_text())
    except (OSError, ValueError):
        return []


def can_undo() -> bool:
    return bool(_undo_log())


def undo() -> str | None:
    """Put back the file as it was before the latest apply. Returns its path, or None."""
    log = _undo_log()
    if not log:
        return None
    rec = log.pop()
    target = Path(rec["file"])
    if rec.get("existed") and rec.get("backup"):
        shutil.copy2(rec["backup"], target)
    elif not rec.get("existed"):
        try:
            target.unlink()
        except OSError:
            pass
    (_backups() / "undo.json").write_text(json.dumps(log, indent=1))
    return str(target)
