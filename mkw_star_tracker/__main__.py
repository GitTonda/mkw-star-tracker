import argparse
import logging
import os
import sys

from . import __version__


def probe() -> int:
    from .dolphin import Dolphin, DolphinError
    from .game import Game

    d = Dolphin()
    try:
        d.hook()
    except DolphinError as e:
        print(f"Cannot attach: {e}")
        return 1
    print(f"Attached to pid {d.pid} via {d.method}; game ID {d.game_id()}")
    try:
        s = Game(d).snapshot()
    except DolphinError as e:
        print(f"Not in a race yet ({e})")
        return 0
    for k, v in vars(s).items():
        print(f"  {k}: {v}")
    return 0


def selftest() -> int:
    """For the release build: everything the app needs at runtime is in it. Exit 0 if so."""
    from pathlib import Path
    from . import config
    from .overlay import Overlay
    from .view import View
    # The overlay as a race shows it: hidden, shown, drawn, raised, hidden again. On Windows
    # this runs the DPI, no-activate and raise calls against a real desktop.
    o = Overlay(None, cfg=dict(config.DEFAULTS))
    for step in (o.hide, o.show, lambda: o.update(View()), lambda: setattr(o, "_next_lift", 0.0),
                 lambda: o.update(View()), o.hide):
        step()
        for _ in range(3):
            o.root.update()
    if sys.platform == "win32":
        from .overlay_win import _win_hwnd, _win_user32, win_map_quietly, win_raise
        import tkinter.font as tkfont
        if tkfont.Font(o.root, family="Barlow Condensed", weight="bold", slant="italic").actual()["family"] != "Barlow Condensed":
            print("Tk can't see the bundled fonts")
            return 1
        win_map_quietly(o.root)  # unguarded here, so a failure shows
        win_raise(o.root)
        _, get, _ = _win_user32()
        if not get(_win_hwnd(o.root), -20) & 0x08000000:
            print("the overlay can still take focus (WS_EX_NOACTIVATE not set)")
            return 1
    o.root.destroy()
    # The whole app as it starts, minus opening the stats window: settings, history, web
    # server, overlay, a few ticks of its loop. In a throwaway folder, so a running copy's
    # files are left alone.
    import tempfile
    tmp = tempfile.mkdtemp(prefix="star-tracker-selftest-")
    for var in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        os.environ[var] = tmp
    from . import app as appmod
    from .history import History, Recorder
    from .view import Session
    appmod.window_command("http://127.0.0.1:9/")  # picks the stats window: what crashed 1.2.1 on Windows
    history = History(config.data_dir() / "history.db")
    a = appmod.App(Session(recorder=Recorder(history, lambda: "")), history)
    for _ in range(5):
        a.tick()
        a.root.update()
    a.quit()
    from . import fonts
    if not fonts.load():
        print("the bundled fonts did not load")
        return 1
    if not (Path(__file__).resolve().parent / "webui" / "index.html").exists():
        print("the web UI is missing")
        return 1
    import mkw_star_tracker.app  # noqa: F401
    if sys.platform == "win32":
        import mkw_star_tracker.dolphin.windows  # noqa: F401
    print("ok")
    return 0


def setup_logging(verbose: bool = False) -> None:
    """A small rotating log in the data folder (star-tracker.log), for bug reports."""
    from logging.handlers import RotatingFileHandler
    from .config import data_dir
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(data_dir() / "star-tracker.log", maxBytes=512 * 1024, backupCount=1, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(h)
    except OSError:
        pass
    if verbose:
        root.addHandler(logging.StreamHandler())


def lower_priority() -> None:
    """Let the game win any contention for the CPU."""
    try:
        if sys.platform == "win32":
            import ctypes
            BELOW_NORMAL_PRIORITY_CLASS = 0x4000
            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(10)
    except (OSError, AttributeError):
        pass


def main() -> int:
    if sys.stdout is None or sys.stderr is None:  # the windowed exe has no console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    p = argparse.ArgumentParser(prog="mkw_star_tracker",
                                description="Mario Kart Wii Star Tracker for Dolphin: stats app + race overlay")
    p.add_argument("--version", action="version", version=f"Star Tracker {__version__}")
    p.add_argument("command", nargs="?", choices=("install", "uninstall"),
                   help="add or remove the app-menu launcher")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--overlay", action="store_true", help="only the race overlay, no stats window")
    mode.add_argument("--terminal", action="store_true", help="text view in this terminal")
    mode.add_argument("--probe", action="store_true", help="print one snapshot of game state and exit")
    mode.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--managed", action="store_true",
                   help="overlay as a normal window (title 'mkw-star-tracker') for WM float/pin rules")
    p.add_argument("--save", metavar="PATH", help="use this rksys.dat instead of looking for it")
    p.add_argument("--wheel", action="store_true", help="force the Wii Wheel bonus (+10)")
    p.add_argument("--auto-drift", action="store_true", help="force the automatic drift bonus (+25)")
    p.add_argument("--verbose", action="store_true", help="also print the log here")
    a = p.parse_args()
    setup_logging(a.verbose)
    if a.command:
        from . import install
        return install.install() if a.command == "install" else install.uninstall()
    if a.probe:
        return probe()
    if a.selftest:
        return selftest()
    if getattr(sys, "frozen", False) and sys.platform == "win32" and not a.overlay and not a.terminal:
        from . import updater
        if updater.install_kind() == "portable":  # first run of the downloaded exe: install it, start that
            from .install import first_run_windows
            if first_run_windows():
                return 0
    from .view import Session
    lower_priority()
    if a.terminal:
        from .terminal import run
        run(Session(a.wheel, a.auto_drift))
    elif a.overlay:
        from .overlay import run
        run(Session(a.wheel, a.auto_drift), managed=a.managed)
    else:
        from .app import run
        run(a.wheel, a.auto_drift, a.save, managed_overlay=a.managed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
