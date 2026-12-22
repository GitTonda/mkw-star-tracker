"""The system's own file picker (GTK 4 FileDialog, which goes through the desktop portal),
run as its own process: python -m mkw_star_tracker.pick file|folder TITLE START.
Prints the chosen path, or nothing if cancelled."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main(kind: str, title: str, start: str) -> int:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gio, GLib, Gtk

    Gtk.init()
    loop = GLib.MainLoop()
    out: list[str] = []
    dlg = Gtk.FileDialog(title=title, modal=True)
    if Path(start).is_dir():
        dlg.set_initial_folder(Gio.File.new_for_path(start))
    if kind == "file":
        zips = Gtk.FileFilter(name="Zip archive")
        zips.add_suffix("zip")
        every = Gtk.FileFilter(name="All files")
        every.add_pattern("*")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(zips)
        store.append(every)
        dlg.set_filters(store)

    def done(d, res):
        try:
            f = d.open_finish(res) if kind == "file" else d.select_folder_finish(res)
            if f and f.get_path():
                out.append(f.get_path())
        except GLib.Error:
            pass   # cancelled
        loop.quit()

    (dlg.open if kind == "file" else dlg.select_folder)(None, None, done)
    loop.run()
    print(out[0] if out else "")
    return 0


def available() -> bool:
    """Whether ask() can show the system picker here (Linux/BSD with GTK 4 for Python)."""
    if sys.platform == "win32" or getattr(sys, "frozen", False):
        return False
    from importlib.util import find_spec
    return find_spec("gi") is not None


def ask(kind: str, title: str, start: str) -> str | None:
    """Show the system picker; None if it couldn't be shown (use another), '' if cancelled."""
    if sys.platform == "win32" or getattr(sys, "frozen", False):
        return None
    try:
        r = subprocess.run([sys.executable, "-m", "mkw_star_tracker.pick", kind, title, start],
                           capture_output=True, text=True, timeout=3600,
                           cwd=str(Path(__file__).resolve().parent.parent))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:4]))
