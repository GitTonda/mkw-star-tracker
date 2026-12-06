"""Add or remove the app-menu launcher. No dependencies: the icon (a gold star
on the app's night-blue) is drawn and PNG-encoded in pure Python."""
from __future__ import annotations

import math
import os
import shlex
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

from .config import data_dir

APP_NAME = "Star Tracker"
APP_ID = "mkw-star-tracker"
PROJECT_DIR = Path(__file__).resolve().parent.parent


# ---------- icon ----------
def _star(size: int = 256) -> bytes:
    """RGBA pixels of the icon, 4x4 supersampled."""
    bg, gold = (19, 27, 46), (246, 196, 69)
    cx = cy = size / 2
    r_out, r_in, radius = size * 0.40, size * 0.40 * 0.45, size * 0.22
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(a), cy + 0.03 * size + r * math.sin(a)))

    def in_star(x: float, y: float) -> bool:
        inside, j = False, len(pts) - 1
        for i, (xi, yi) in enumerate(pts):
            xj, yj = pts[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return inside

    def in_rounded_square(x: float, y: float) -> bool:
        m = size * 0.04
        qx, qy = max(abs(x - cx) - (cx - m - radius), 0), max(abs(y - cy) - (cy - m - radius), 0)
        return qx * qx + qy * qy <= radius * radius

    out = bytearray()
    ss = 4
    for py in range(size):
        out.append(0)  # PNG filter byte
        for px in range(size):
            star = bgc = 0
            for sy in range(ss):
                for sx in range(ss):
                    x, y = px + (sx + 0.5) / ss, py + (sy + 0.5) / ss
                    if in_rounded_square(x, y):
                        if in_star(x, y):
                            star += 1
                        else:
                            bgc += 1
            n = ss * ss
            a = (star + bgc) / n
            if a == 0:
                out += b"\0\0\0\0"
                continue
            f = star / (star + bgc)
            col = [round(bg[k] * (1 - f) + gold[k] * f) for k in range(3)]
            out += bytes(col) + bytes([round(a * 255)])
    return bytes(out)


def _png(size: int = 256) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(_star(size), 9)) + chunk(b"IEND", b""))


def icon_png(size: int = 256) -> Path:
    """The icon as a PNG file, generated once and cached in the data folder."""
    p = data_dir() / f"icon-{size}.png"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(_png(size))
    return p


def _ico(png: bytes, size: int = 256) -> bytes:
    """A .ico wrapping one PNG image (supported since Windows Vista)."""
    entry = struct.pack("<BBBBHHII", 0 if size >= 256 else size, 0 if size >= 256 else size,
                        0, 0, 1, 32, len(png), 6 + 16)
    return struct.pack("<HHH", 0, 1, 1) + entry + png


# ---------- launchers ----------
def _linux_paths() -> tuple[Path, Path]:
    share = Path((os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"))
    return (share / "applications" / f"{APP_ID}.desktop",
            share / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png")


def linux_launcher() -> Path:
    return Path.home() / ".local" / "bin" / "star-tracker"


def _start_menu() -> Path:
    return (Path((os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"))
            / "Microsoft" / "Windows" / "Start Menu" / "Programs")


def _windows_shortcut() -> Path:
    return _start_menu() / f"{APP_NAME}.lnk"


def _startup_shortcut() -> Path:
    return _start_menu() / "Startup" / f"{APP_NAME}.lnk"


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _write_desktop(exec_line: str, workdir: Path | None) -> Path:
    desktop, icon = _linux_paths()
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(icon_png().read_bytes())
    desktop.parent.mkdir(parents=True, exist_ok=True)
    exec_field = f'"{exec_line}"' if " " in exec_line and " -m " not in exec_line else exec_line
    desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "GenericName=Mario Kart Wii 3-star tracker\n"
        "Comment=Hidden star-rank score overlay and race history for Mario Kart Wii in Dolphin\n"
        f"Exec={exec_field}\n"
        + (f"Path={workdir}\n" if workdir else "")
        + f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "Categories=Game;\n"
        "Keywords=mario;kart;wii;dolphin;stars;grand prix;\n"
        "StartupWMClass=Mkw-star-tracker\n")
    for cmd in (["update-desktop-database", str(desktop.parent)],
                ["gtk-update-icon-cache", "-q", str(icon.parents[2])]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, capture_output=True)
    return desktop


def _write_lnk(lnk: Path, target: Path, args: str, workdir: Path) -> bool:
    ico = data_dir() / "icon.ico"
    ico.parent.mkdir(parents=True, exist_ok=True)
    ico.write_bytes(_ico(icon_png().read_bytes()))
    lnk.parent.mkdir(parents=True, exist_ok=True)
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(str(lnk))});"
              f"$s.TargetPath={_ps_quote(str(target))};$s.Arguments={_ps_quote(args)};"
              f"$s.WorkingDirectory={_ps_quote(str(workdir))};"
              f"$s.IconLocation={_ps_quote(str(target if target.suffix == '.exe' and getattr(sys, 'frozen', False) else ico))};"
              "$s.Save()")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        print(f"Could not create the shortcut {lnk}:\n{r.stderr.strip()}")
    return r.returncode == 0


def point_launcher(kind: str, vdir: Path) -> None:
    """Make the app-menu entry (and the autostart entry, if any) run versions/<v>."""
    if kind == "windows":
        exe = vdir / "StarTracker" / "StarTracker.exe"
        _write_lnk(_windows_shortcut(), exe, "", exe.parent)
        if _startup_shortcut().exists():
            _write_lnk(_startup_shortcut(), exe, "", exe.parent)
        _set_uninstall_version(vdir.name)
        return
    launcher = linux_launcher()
    launcher.parent.mkdir(parents=True, exist_ok=True)
    tmp = launcher.with_suffix(".tmp")
    tmp.write_text(launcher_script(vdir))
    tmp.chmod(0o755)
    os.replace(tmp, launcher)
    _write_desktop(str(launcher), None)


# Puts the version folder first on sys.path. Not `PYTHONPATH=... python -m`: -m puts the current
# directory ahead of PYTHONPATH, so running it from a source checkout ran that checkout instead.
_BOOT = "import sys; sys.path.insert(0, sys.argv.pop(1)); from mkw_star_tracker.__main__ import main; sys.exit(main())"


def launcher_script(vdir: Path) -> str:
    return ("#!/bin/sh\n"
            "# Star Tracker launcher (rewritten by the app when it updates)\n"
            f"exec {shlex.quote(sys.executable)} -c {shlex.quote(_BOOT)} {shlex.quote(str(vdir))} \"$@\"\n")


def refresh_launcher(vdir: Path) -> None:
    """A managed install whose launcher an older version wrote: rewrite it in today's form."""
    launcher = linux_launcher()
    try:
        if launcher.read_text() != launcher_script(vdir):
            point_launcher("managed", vdir)
    except OSError:
        pass


# The Setup.exe's entry in Settings > Apps (Inno Setup names it after the AppId in star-tracker.iss).
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0D6B1C-5B8A-4F57-9C51-3A3C2F1D7A11}_is1"


def _set_uninstall_version(version: str) -> None:
    """After an in-app update, show the new version in Settings > Apps (if Setup.exe installed it)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, version)
    except (ImportError, OSError):
        pass


def autostart_enabled() -> bool:
    return sys.platform == "win32" and _startup_shortcut().exists()


def set_autostart(on: bool) -> None:
    if sys.platform != "win32":
        return
    if on:
        exe = Path(sys.executable)
        _write_lnk(_startup_shortcut(), exe, "", exe.parent)
    else:
        try:
            _startup_shortcut().unlink()
        except OSError:
            pass


def first_run_windows() -> bool:
    """The downloaded exe, run from wherever it was unzipped: copy it into
    %LOCALAPPDATA%\\StarTracker\\versions\\<v>, add the Start Menu entry, offer to start
    with Windows, then start the installed copy. Returns True if that copy started."""
    import ctypes
    from . import __version__, updater
    src = Path(sys.executable).resolve().parent
    vdir = updater.versions_dir() / __version__
    dest = vdir / "StarTracker"
    try:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)
        state = updater.load_state()
        state.update(current=__version__)
        state.pop("healthy", None)
        updater.save_state(state)
        point_launcher("windows", vdir)
    except OSError as e:
        ctypes.windll.user32.MessageBoxW(None, f"Star Tracker couldn't install itself:\n{e}\n\n"
                                         "It will run from this folder instead.", APP_NAME, 0x30)
        return False
    MB_YESNO, MB_ICONQUESTION, IDYES = 0x4, 0x20, 6
    exe = dest / "StarTracker.exe"
    if ctypes.windll.user32.MessageBoxW(
            None, "Star Tracker is installed and is in your Start Menu.\n\n"
                  "Start it automatically when you sign in to Windows?\n"
                  "(It uses almost no resources until Dolphin is running. You can change this in Settings.)",
            APP_NAME, MB_YESNO | MB_ICONQUESTION) == IDYES:
        _write_lnk(_startup_shortcut(), exe, "", exe.parent)
    subprocess.Popen([str(exe)], cwd=str(dest), close_fds=True)
    return True


def install() -> int:
    """Add the app-menu entry for this copy (a source checkout, or the exe)."""
    from . import __version__, updater
    kind = updater.install_kind()
    if kind in ("managed", "windows"):
        # managed: unpacked by install.sh; windows: copied in by Setup.exe. Point the launcher
        # (and Start Menu entry) at this version and record it, as an update would.
        vdir = PROJECT_DIR if kind == "managed" else Path(sys.executable).resolve().parent.parent
        point_launcher(kind, vdir)
        state = updater.load_state()
        if state.get("current") != vdir.name:
            state["previous"], state["current"] = state.get("current"), vdir.name
        state.pop("healthy", None)
        if not state.get("previous"):
            state.pop("previous", None)
        updater.save_state(state)
        updater.prune()
        where = linux_launcher() if kind == "managed" else _windows_shortcut()
        print(f"Installed Star Tracker {__version__}. Run it from your app menu or with: {where}")
        return 0
    if sys.platform.startswith("linux") or (os.name == "posix" and sys.platform != "darwin"):
        desktop = _write_desktop(f"{sys.executable} -m mkw_star_tracker", PROJECT_DIR)
        print(f"Installed. \"{APP_NAME}\" is now in your app launcher.\n  {desktop}")
        return 0
    if sys.platform == "win32":
        if getattr(sys, "frozen", False):
            target, args, workdir = Path(sys.executable), "", Path(sys.executable).parent
        else:
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            target = pythonw if pythonw.exists() else Path(sys.executable)
            args, workdir = "-m mkw_star_tracker", PROJECT_DIR
        if not _write_lnk(_windows_shortcut(), target, args, workdir):
            return 1
        print(f"Installed. \"{APP_NAME}\" is now in the Start Menu.\n  {_windows_shortcut()}")
        return 0
    print("On macOS, start it with:\n"
          f"  cd {PROJECT_DIR} && sudo {sys.executable} -m mkw_star_tracker\n"
          "(sudo is needed to read Dolphin's memory.)")
    return 0


def uninstall() -> int:
    removed = []
    if sys.platform == "win32":
        paths = [_windows_shortcut(), _startup_shortcut()]
    else:
        paths = [*_linux_paths(), linux_launcher()]
    for p in paths:
        if p.exists():
            p.unlink()
            removed.append(str(p))
    if sys.platform != "win32":
        desktop = _linux_paths()[0]
        if shutil.which("update-desktop-database"):
            subprocess.run(["update-desktop-database", str(desktop.parent)], capture_output=True)
    print("Removed:\n  " + "\n  ".join(removed) if removed else "Nothing to remove.")
    print("Your race history and settings are kept in", data_dir())
    return 0
