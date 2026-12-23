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
    # The whole app as it starts, minus opening the stats window: settings, history, web
    # server, a few ticks of its loop. In a throwaway folder, so a running copy's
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
    a.quit()
    ui = Path(__file__).resolve().parent
    for need in ("webui/index.html", "webui/art.js", "fonts/BarlowCondensed-BoldItalic.ttf"):
        if not (ui / need).exists():
            print(f"{need} is missing")
            return 1
    import mkw_star_tracker.app  # noqa: F401
    if sys.platform == "win32":
        import mkw_star_tracker.dolphin.windows  # noqa: F401
    if getattr(sys, "frozen", False):
        from .disc import _zstd
        z = _zstd()   # Dolphin's default RVZ compression; missing if built with Python < 3.14
        if z is None or z.decompress(z.compress(b"ok")) != b"ok":
            print("Zstandard is missing: build with Python 3.14 or newer")
            return 1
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
                                description="Mario Kart Wii Star Tracker for Dolphin: stats app + in-game score")
    p.add_argument("--version", action="version", version=f"Star Tracker {__version__}")
    p.add_argument("command", nargs="?", choices=("install", "uninstall"),
                   help="add or remove the app-menu launcher")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true", help="print one snapshot of game state and exit")
    mode.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    for gone in ("--overlay", "--terminal", "--managed"):   # removed in 1.13: still accepted, so old shortcuts start
        p.add_argument(gone, action="store_true", help=argparse.SUPPRESS)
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
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        from . import updater
        if updater.install_kind() == "portable":  # first run of the downloaded exe: install it, start that
            from .install import first_run_windows
            if first_run_windows():
                return 0
    lower_priority()
    from .app import run
    run(a.wheel, a.auto_drift, a.save)
    return 0


if __name__ == "__main__":
    sys.exit(main())
