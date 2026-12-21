"""The Star Tracker app: the race overlay plus a stats window, in one process.

- The overlay is a Tk window (it has to float over the game).
- The stats window is a web page (webui/index.html) served on 127.0.0.1 and shown
  in an app window: WebKitGTK if installed, else a Chromium-family browser in
  --app mode (Chrome, Chromium, Brave, Edge, Vivaldi), else your default browser.
  A real web engine gives smooth edges, CSS layout and animation, and native
  scrolling, which Tk's canvas can't.
- One instance only: starting it again just opens the window again.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import platform
import shutil
import subprocess
import threading
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import KOFI, REPO, __version__, config, launcher, names, overlaycfg, savefile, updater
from .history import History, Recorder
from .krt import course_name
from .overlay import Overlay, _import_tk, open_root
from .krt import krt_frames
from .rank import RACE_MAX, THREE_STAR_RACE_SCORE, RaceStats, clamp, raw_race_score
from .view import CUP_NAMES, Session
from .web import Bridge, WebServer

log = logging.getLogger(__name__)
CLASS_LABELS = ("50cc", "100cc", "150cc", "Mirror")
DEMO_S, DEMO_STEP_S = 20.0, 2.5   # "Try it on the game": how long, and each sample state
CHROMIUMS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "brave",
             "brave-browser", "microsoft-edge", "microsoft-edge-stable", "vivaldi", "vivaldi-stable")


# ---------- the window ----------
def _chromium() -> str | None:
    for name in CHROMIUMS:
        p = shutil.which(name)
        if p:
            return p
    if sys.platform == "win32":
        for base in (os.environ.get("PROGRAMFILES(X86)", ""), os.environ.get("PROGRAMFILES", ""),
                     os.environ.get("LOCALAPPDATA", "")):
            for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
                p = Path(base) / rel
                if base and p.exists():
                    return str(p)
    if sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"):
            p = Path(f"/Applications/{app}.app/Contents/MacOS/{app}")
            if p.exists():
                return str(p)
    return None


PAGE_GONE_S = 90


def window_command(url: str) -> list[str] | None:
    """The command for the best stats window here, or None to use the default browser."""
    if not getattr(sys, "frozen", False):  # the Windows build has no GTK (or webview_gtk) in it
        from . import webview_gtk
        if webview_gtk.available():
            return [sys.executable, "-m", "mkw_star_tracker.webview_gtk", url]
    chrome = _chromium()
    if chrome:
        profile = config.data_dir() / "window-profile"  # own profile: a real separate window we can watch
        return [chrome, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1120,900",
                "--no-first-run", "--no-default-browser-check", "--class=StarTracker"]
    return None


def open_window(url: str) -> tuple[subprocess.Popen | None, str]:
    """Open the stats page in the best window we can. Returns (process to watch, kind)."""
    cmd = window_command(url)
    if cmd and cmd[0] == sys.executable:
        return subprocess.Popen(cmd, cwd=str(Path(__file__).resolve().parent.parent)), "native"
    if cmd:
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), "app"
    webbrowser.open_new(url)
    return None, "browser"


# ---------- single instance ----------
def _instance_file() -> Path:
    return config.data_dir() / "instance.json"


def running_instance() -> str | None:
    """URL of an already-running Star Tracker, if there is one."""
    try:
        info = json.loads(_instance_file().read_text())
        url = info["url"]
        with urllib.request.urlopen(url + "api/state", timeout=1) as r:
            if r.status == 200:
                return url
    except (OSError, ValueError, KeyError):
        pass
    return None


class App:
    def __init__(self, session: Session, history: History, managed_overlay: bool = False):
        tk, _ = _import_tk()
        self.tk = tk
        self.session, self.history = session, history
        self.cfg = config.load()
        self.saves = savefile.SaveWatcher(self.cfg.get("save_path"))
        self.license_slot = 0
        self.history_version = 0
        self._last_in_race = 0.0
        self._next_slow = 0.0
        self._suppress_until_menu = False
        self._hist_cache = (None, [], [])
        self.window: subprocess.Popen | None = None
        self.window_kind = ""
        self.events: list[dict] = []      # recent results for toasts/celebrations (each has an id)
        self._event_id = 0
        self._course_best: dict = {}
        self._next_fast = 0.0
        self.updater = updater.Updater(self.cfg)
        self.map_req: tuple | None = None   # (course, mirror, races) the page's map shows
        self._map_key = None
        self._outlines_v = None
        self._share = None              # transfer.Share while sending over Wi-Fi
        self._incoming = None           # transfer.Bundle received or imported, waiting for a yes
        self._xfer = {"note": "", "error": "", "busy": False}
        self._dolphin_open = False
        self._inv_cache = (None, None)  # (save mtime, slot) -> inventory
        self._inv_flags: dict = {}      # (save path, slot) -> unlock flags last seen: spots new unlocks
        self._run_better: dict = {}     # speed, Dolphin's setup and what to change (rebuilt every few seconds)
        self._next_rb = 0.0
        self._slow_toast = False        # one "the game slowed down" toast per session
        self._tweak_note = ""
        self.handoff: tuple | None = None  # (kind, start this version, fall back to this one)

        self.root = open_root()
        self.root.withdraw()  # the root only hosts the overlay; the stats window is the web page
        self.overlay = Overlay(session, managed=managed_overlay, master=self.root, cfg=self.cfg,
                               on_quit=self._overlay_menu_quit)
        self.overlay.hide()
        from .ingame import InGameHud
        self.ingame = InGameHud(session.dolphin, self.overlay.opts)   # the Shop's "Star Tracker Score" add-on
        self._refresh_codes()
        m = self.overlay.menu
        m.insert_command(0, label="Open stats window", command=self.show_window)
        m.insert_command(1, label="Customize overlay…", command=lambda: self.show_page("overlay"))
        m.entryconfigure(m.index("end"), label="Hide until next race")
        m.add_command(label="Quit Star Tracker", command=self.quit)

        self.launcher = launcher.Launcher()
        self._exe_pid = None            # the Dolphin whose executable was last remembered
        self._demo_until = 0.0         # "Try it on the game": sample states on the real overlay
        self._goto = (0, "")            # (id, page): the page jumps there once
        self._apply_overlay_opts()

        self.bridge = Bridge()
        self.server = WebServer(self.bridge)
        self.server.start()
        _instance_file().parent.mkdir(parents=True, exist_ok=True)
        _instance_file().write_text(json.dumps({"url": self.server.url, "pid": os.getpid()}))
        self.saves.refresh()
        updater.mark_started()
        log.info("Star Tracker %s started (%s), stats at %s", __version__, self.updater.kind, self.server.url)

    # ---------- overlay options ----------
    def _apply_overlay_opts(self) -> None:
        opts = overlaycfg.resolve(self.cfg)
        self.session.tight_pts = opts["tight_pts"]
        self.session.tt.tight_s = opts["tight_s"]
        self.overlay.apply_options(opts)

    def _overlay_command(self, cmd: str, body: dict) -> None:
        if cmd == "overlay_cfg":
            overlaycfg.merge(self.cfg, overlaycfg.validate(body))
        elif cmd == "overlay_profile":
            name, action = body.get("name"), body.get("action")
            if not isinstance(name, str):
                return
            if action == "save":
                overlaycfg.save_profile(self.cfg, name)
            elif action == "load":
                overlaycfg.load_profile(self.cfg, name)
            elif action == "delete":
                overlaycfg.delete_profile(self.cfg, name)
        elif cmd == "overlay_demo":
            self._demo_until = time.monotonic() + DEMO_S if body.get("on") else 0.0
        config.save(self.cfg)
        self._apply_overlay_opts()

    def _demo(self, now: float) -> bool:
        """Show sample states on the real overlay for a while (not during a race)."""
        if now >= self._demo_until:
            return False
        from .overlaycfg import demo_views
        views = demo_views()
        i = int((DEMO_S - (self._demo_until - now)) / DEMO_STEP_S) % len(views)
        self.overlay.follow_game()
        self.overlay.show()
        self.overlay.update(views[i])
        return True

    def _refresh_codes(self) -> None:
        """Bring the Shop codes in the game's Dolphin settings up to this version, so a fixed code
        reaches people who switched it on before. Writes nothing when they're already current."""
        try:
            from . import dolphincfg, patches
            paths, game_id, _ = self._dolphin()
            if paths is None:
                return
            ini = paths.game_ini(game_id)
            if not ini.exists():
                return
            old = ini.read_text(encoding="utf-8", errors="replace")
            if patches.refresh(old, game_id) != old:
                dolphincfg.apply(paths, game_id, {}, edit=lambda t: patches.refresh(t, game_id))
                log.info("Shop codes for %s brought up to date", game_id)
        except Exception:
            log.exception("refreshing Shop codes")

    def _region(self) -> str:
        save = self.saves.save if hasattr(self.saves, "save") else None
        return getattr(save, "region", "") or ""

    def _game_id(self) -> str:
        """The disc whose Dolphin settings we change: the running one, else the last one seen,
        else the save's region. (Guessing the American disc put a European player's patches in
        the wrong file, so they looked switched off once the game started.)"""
        from . import dolphincfg
        live = self.session.game_id.strip()
        if live in dolphincfg.GAME_IDS:
            if self.cfg.get("last_game_id") != live:
                self.cfg["last_game_id"] = live
                config.save(self.cfg)
            return live
        last = self.cfg.get("last_game_id")
        if last in dolphincfg.GAME_IDS:
            return last
        reg = {"USA": "E", "PAL": "P", "JPN": "J", "KOR": "K"}.get(self._region(), "E")
        return f"RMC{reg}01"

    def _remember_dolphin(self) -> None:
        """Where Dolphin is, from the running one: the Play button can start it next time."""
        self._game_id()
        d = self.session.dolphin
        if not d.hooked or d.pid == self._exe_pid:
            return
        self._exe_pid = d.pid
        exe = launcher.process_exe(d.pid)
        if exe and exe != self.cfg.get("dolphin_last_exe"):
            self.cfg["dolphin_last_exe"] = exe
            config.save(self.cfg)

    def show_page(self, page: str) -> None:
        """Open the stats window on a page (or move the open one there)."""
        self._goto = (self._goto[0] + 1, page)
        self._next_slow = 0.0
        if not (self.window and self.window.poll() is None):
            self.window, self.window_kind = open_window(f"{self.server.url}#{page}")

    # ---------- lifecycle ----------
    def show_window(self) -> None:
        if self.window and self.window.poll() is None:
            return
        self.window, self.window_kind = open_window(self.server.url)

    def quit(self) -> None:
        config.save(self.cfg)
        try:
            if self.window and self.window.poll() is None:
                self.window.terminate()
        except OSError:
            pass
        try:
            _instance_file().unlink()
        except OSError:
            pass
        self.server.stop()
        self.history.close()
        self.root.destroy()

    def _overlay_menu_quit(self) -> None:
        self.overlay.hide()
        self._last_in_race = 0.0
        self._suppress_until_menu = True

    def run(self) -> None:
        import signal
        # A terminate/interrupt (logout, kill, Ctrl+C) shuts down cleanly: window closed, instance file removed.
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(sig, lambda *_: self.root.after(0, self.quit))
            except (ValueError, OSError):
                pass
        self.root.after(250, self._wake)  # let Tk notice signals while idle
        self.show_window()
        self.tick()
        self.root.mainloop()

    def _wake(self) -> None:
        self.root.after(250, self._wake)

    def mark_history_changed(self) -> None:
        self.history_version += 1

    # ---------- main loop (Tk thread) ----------
    def tick(self) -> None:
        v = self.session.poll()
        now = time.monotonic()
        opts = self.overlay.opts
        try:
            self.ingame.model.configure(opts)
            self.ingame.tick(v, now)
        except Exception:
            log.exception("in-game HUD")
        kind_ok = not v.header or bool(opts["show_tt"] if v.tt else opts["show_gp"])
        if v.header:
            self._demo_until = 0.0  # a race started: the real thing
            if kind_ok:
                self._last_in_race = now
        elif self._suppress_until_menu:
            self._suppress_until_menu = False
        auto = bool(self.cfg.get("auto_overlay", True))
        if v.menu is not None:
            self._menu_card(v)
        in_menu = v.menu is not None and opts.get("show_menu", True) and (v.menu.get("card") or v.menu.get("last"))
        want = (auto and not self._suppress_until_menu and kind_ok
                and (v.header or in_menu or now - self._last_in_race < opts["hide_after_s"]))
        if self._demo(now):
            pass
        elif want:
            self.overlay.follow_game()  # same screen and desktop as the game
            self.overlay.show()
            self.overlay.update(v)
        else:
            self.overlay.hide()

        self.launcher.reap()
        self._commands()
        self._speeds()
        if now >= self._next_slow:  # once a second: save file, updates, window
            self._next_slow = now + 1.0
            if int(now) % 5 == 0:
                self.saves.refresh()
            if self.updater.due():
                self.updater.check()
            self._publish_outlines()
            if int(now) % 3 == 0:
                from .transfer import dolphin_running
                self._dolphin_open = dolphin_running()
            if now >= self._next_rb:
                self._next_rb = now + 5.0
                self._build_run_better()
            self._next_fast = 0.0
        if now >= self._next_fast:
            # The page's data: 4 Hz while racing, 1 Hz otherwise, and only every 5 s while no
            # stats window is looking (building it reads the save, history and updater).
            looking = now - self.bridge.page_seen < 5
            self._next_fast = now + ((0.25 if v.live else 1.0) if looking else 5.0)
            self.bridge.publish(self._snapshot(v))
            if self.window is not None and self.window.poll() is not None and self._window_closed(now):
                self.quit()  # the stats window was closed: quit, as a normal app does
                return
        self.root.after(100 if v.live else 500, self.tick)

    def _window_closed(self, now: float) -> bool:
        """Our own GTK window is its process: it exited, so it was closed. A Chrome/Edge window
        isn't: the process we start often hands the window to an Edge already running (or
        restarts itself for a new profile) and exits at once, and quitting then left Edge
        showing "refused to connect". So: closed once the page, having loaded, stops asking
        for updates. 90 s, because a minimised page may only ask once a minute."""
        if self.window_kind == "native":
            return True
        seen = self.bridge.page_seen
        return bool(seen) and now - seen > PAGE_GONE_S

    def _commands(self) -> None:
        while not self.bridge.commands.empty():
            cmd, body = self.bridge.commands.get_nowait()
            if cmd == "settings":
                self._settings(body)
            elif cmd == "license" and isinstance(body.get("slot"), int):
                self.license_slot = body["slot"]
            elif cmd == "game_path" and isinstance(body.get("path"), str):
                path = body["path"].strip().strip('"')
                self.cfg["game_path"] = path or None
                config.save(self.cfg)
                self.launcher.state(self.cfg, self._region(), force=True)
            elif cmd == "save_path" and isinstance(body.get("path"), str) and body["path"]:
                self.cfg["save_path"] = body["path"]
                config.save(self.cfg)
                self.saves = savefile.SaveWatcher(body["path"])
                self.saves.refresh()
            elif cmd == "quit":
                self.root.after(10, self.quit)
            elif cmd.startswith("overlay_"):
                self._overlay_command(cmd, body)
            elif cmd == "show_overlay":
                self._suppress_until_menu = False
            elif cmd == "update":
                self._update_command(body.get("action"))
            elif cmd == "open":
                self._open(body.get("what"))
            elif cmd == "tweaks":
                self._tweaks(body)
            elif cmd == "patch":
                self._patch(body)
            elif cmd == "transfer":
                self._transfer(body)
            elif cmd == "map" and isinstance(body.get("course"), int):
                rng = body.get("range") if body.get("range") in (1, 10, 30) else 30
                self.map_req = (body["course"], bool(body.get("mirror")), rng)
                self._publish_map()
            self._next_slow = 0.0  # publish the change right away

    def _publish_outlines(self) -> None:
        """Every course's shape (your latest driving line, one lap) for the page's track art."""
        if self._outlines_v == self.history_version:
            return
        self._outlines_v = self.history_version
        try:
            self.bridge.publish_outlines(self.history.outlines())
        except Exception:
            log.exception("course outlines failed")

    def _publish_map(self) -> None:
        """Build the requested course map (Tk thread: it reads SQLite) for /api/map."""
        if self.map_req is None:
            return
        key = (self.history_version, self.map_req)
        if key == self._map_key:
            return
        self._map_key = key
        try:
            from .coursemap import build
            m = build(self.history, *self.map_req)
        except Exception as e:
            log.exception("course map failed")
            m = {"error": str(e)}
        m["v"] = self.history_version
        self.bridge.publish_map(m)

    def _settings(self, body: dict) -> None:
        for key in ("auto_overlay", "update_checks", "star_cursor"):
            if isinstance(body.get(key), bool):
                self.cfg[key] = body[key]
        if body.get("name_lang") == "auto" or body.get("name_lang") in names.LANGS:
            self.cfg["name_lang"] = body["name_lang"]
        if body.get("update_checks") is True:
            self.updater.checked_at = 0.0  # turned back on: check soon
        if isinstance(body.get("autostart"), bool):
            from .install import set_autostart
            set_autostart(body["autostart"])
        if body.get("reset_overlay") is True:
            self.overlay.reset_layout()
        config.save(self.cfg)

    def _update_command(self, action) -> None:
        u = self.updater
        if action == "check":
            u.checked_at = 0.0
            u.check()
        elif action == "download":
            u.download()
        elif action == "skip" and u.release:
            self.cfg["skip_version"] = u.release.version
            config.save(self.cfg)
        elif action == "restart" and u.state == "ready":
            self.handoff = (u.kind, u.ready_version, __version__)
            self.root.after(10, self.quit)
        elif action == "rollback":
            prev = u.previous()
            if prev:
                try:
                    updater.switch_to(u.kind, prev)
                except Exception as e:
                    log.exception("rollback failed")
                    u.state, u.error = "error", f"Couldn't go back: {e}"
                    return
                self.handoff = (u.kind, prev, __version__)
                self.root.after(10, self.quit)

    def _open(self, what) -> None:
        """Open something outside the app. The page only names what; the targets are fixed here."""
        if what in ("ms-settings:display-advancedgraphics", "ms-settings:gaming-gamemode") and sys.platform == "win32":
            os.startfile(what)  # noqa: S606 - one of two fixed Windows settings pages
        elif what == "play":
            self._refresh_codes()
            err = self.launcher.launch(self.cfg, self._region())
            self._push({"kind": "play", "error": err})
        elif what == "data":
            _open_path(config.data_dir())
        elif what == "release":
            webbrowser.open(self.updater.release.page if self.updater.release else updater.RELEASES_PAGE)
        elif what == "issue":
            import urllib.parse
            q = urllib.parse.urlencode({"template": "bug.yml", "diagnostics": self._diagnostics()})
            webbrowser.open(f"https://github.com/{REPO}/issues/new?{q}")
        elif what == "help":
            webbrowser.open(f"https://github.com/{REPO}#readme")
        elif what == "support":
            webbrowser.open(KOFI)
        elif what == "textures":
            self._open_textures()
        elif isinstance(what, str) and what.startswith("nand:"):   # the folder of a NAND backup we found
            from . import patches
            if what[5:] in {b["folder"] for b in patches.nand_backups(Path.home() / "Downloads")}:
                _open_path(Path(what[5:]))
        elif isinstance(what, str) and what.startswith("patch:"):   # a patch's or texture pack's page: only our own list
            from . import patches
            if what[6:] in patches.links():
                webbrowser.open(what[6:])

    # ---------- move your save to another PC ----------
    def _transfer_state(self) -> dict:
        from . import transfer
        sh = self._share.status if self._share else None
        if sh and sh["closed"] and not sh["sent"] and sh["seconds_left"] == 0:
            self._share = None
        return {**self._xfer, "sending": sh, "incoming": self._incoming.preview() if self._incoming else None,
                "can_undo": transfer.can_undo(), "dolphin_open": self._dolphin_open,
                "have_save": bool(self.saves.path)}

    def _transfer(self, body: dict) -> None:
        from . import transfer
        act = body.get("action")
        self._xfer.update(note="", error="")
        try:
            if act == "send":
                if not self.saves.path:
                    raise transfer.TransferError("There's no save on this PC to send.")
                if self._share:
                    self._share.close()
                self._share = transfer.Share(transfer.pack(self.saves.path, self.history.path))
            elif act == "cancel":
                if self._share:
                    self._share.close()
                self._share = None
            elif act == "receive":
                code = str(body.get("code", ""))
                self._xfer["busy"] = True

                def go():
                    try:
                        self._incoming = transfer.unpack(transfer.receive(code))
                    except transfer.TransferError as e:
                        self._xfer["error"] = str(e)
                    finally:
                        self._xfer["busy"] = False
                threading.Thread(target=go, name="receive", daemon=True).start()
            elif act == "export":
                if not self.saves.path:
                    raise transfer.TransferError("There's no save on this PC to export.")
                from tkinter import filedialog
                name = f"Mario Kart Wii save {time.strftime('%Y-%m-%d')}{transfer.SUFFIX}"
                dest = filedialog.asksaveasfilename(title="Export your save", initialfile=name,
                                                    initialdir=str(Path.home() / "Downloads"),
                                                    defaultextension=transfer.SUFFIX,
                                                    filetypes=[("Star Tracker save", "*" + transfer.SUFFIX)])
                if dest:
                    Path(dest).write_bytes(transfer.pack(self.saves.path, self.history.path))
                    self._xfer["note"] = f"Saved to {dest}. Move that file to the other PC and import it there."
            elif act == "import":
                from tkinter import filedialog
                src = filedialog.askopenfilename(title="Import a save", initialdir=str(Path.home() / "Downloads"),
                                                 filetypes=[("Star Tracker save", "*" + transfer.SUFFIX), ("All files", "*")])
                if src:
                    self._incoming = transfer.unpack(Path(src).read_bytes())
            elif act == "install" and self._incoming:
                b = self._incoming
                out = transfer.install(b, transfer.target_path(b.title_hex), history=self.history)
                self._incoming = None
                self.mark_history_changed()
                self.saves = savefile.SaveWatcher(self.cfg.get("save_path"))
                self.saves.refresh()
                self._xfer["note"] = ("Done. Start Mario Kart Wii: it's your save from the other PC now"
                                      + (f", and {out['races_merged']} races joined your history." if out["races_merged"] else "."))
            elif act == "discard":
                self._incoming = None
            elif act == "undo":
                if transfer.undo():
                    self.saves = savefile.SaveWatcher(self.cfg.get("save_path"))
                    self.saves.refresh()
                    self._xfer["note"] = "Your previous save is back."
        except transfer.TransferError as e:
            self._xfer["error"] = str(e)
        except OSError as e:
            log.exception("transfer failed")
            self._xfer["error"] = f"That didn't work: {e}"

    # ---------- garage: unlocks ----------
    def _inventory(self, lic) -> dict | None:
        if lic is None:
            return None
        key = (self.saves.mtime, self.license_slot)
        if self._inv_cache[0] == key:
            return self._inv_cache[1]
        from . import unlocks
        inv = unlocks.inventory(lic)
        flags_key = (str(self.saves.path), self.license_slot)
        for name in unlocks.newly_unlocked(self._inv_flags.get(flags_key), lic.unlock_flags):
            self._push({"kind": "unlock", "name": name})
            log.info("unlocked: %s", name)
        self._inv_flags[flags_key] = lic.unlock_flags
        from . import picks, timetrials
        inv["picks"] = picks.guide(inv)
        inv["tt"] = timetrials.board(lic)
        self._inv_cache = (key, inv)
        return inv

    # ---------- run better: speed, Dolphin's settings, what to change ----------
    def _speeds(self) -> None:
        """Races the speed meter finished: keep them, and say so once if the game slowed down."""
        while self.session.speeds:
            course, race, sp = self.session.speeds.pop(0)
            try:
                self.history.add_speed(course, race, sp)
            except Exception:
                log.exception("could not save race speed")
            log.info("race speed: %.1f%% (worst %.0f%%, %.1f%% of the time slow, %d dips)",
                     sp.avg, sp.worst, sp.slow_share, sp.dips)
            if (sp.avg < 97 or sp.slow_share > 5) and not self._slow_toast:
                self._slow_toast = True
                self._push({"kind": "slow", "avg": round(sp.avg), "dips": sp.dips})
            self._next_rb = 0.0

    def _dolphin(self):
        from . import dolphincfg, gamewin
        d = self.session.dolphin
        exe = None
        if d.hooked and sys.platform.startswith("linux"):
            try:
                exe = os.readlink(f"/proc/{d.pid}/exe")
            except OSError:
                exe = None
        paths = dolphincfg.paths(exe)
        game_id = self._game_id()
        live = dolphincfg.live(gamewin.titles(d.pid)) if d.hooked else {}
        return paths, game_id, live

    def _build_run_better(self) -> None:
        from . import dolphincfg, tweaks
        try:
            paths, game_id, live = self._dolphin()
            speeds = self.history.speeds(10)
            if paths is None:
                self._run_better = {"found": False, "speeds": speeds, "system": tweaks.system_advice(sys.platform, False)}
                return
            eff = dolphincfg.effective(paths, game_id)
            rec = tweaks.recommend(eff, live, speeds, hyprland=bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")))
            self._rec = rec
            from . import patches
            ini = paths.game_ini(game_id)
            text = ini.read_text(encoding="utf-8", errors="replace") if ini.exists() else ""
            tex = {"on": eff.get("Video_Settings.HiresTextures") == "True",
                   "pack": patches.installed_pack(patches.texture_dirs(paths.load, game_id)[0]),
                   "install": getattr(self, "_pack", None),
                   "found": [{"path": str(p), "name": p.name, "mb": round(p.stat().st_size / 1e6)}
                             for p in patches.packs_in(Path.home() / "Downloads")],
                   "files": patches.textures_installed(paths.load, game_id),
                   "folder": str(patches.texture_dirs(paths.load, game_id)[0]), "packs": patches.TEXTURE_PACKS}
            self._run_better = {"found": True, "game_id": game_id, "file": str(ini),
                                "live": live, "speeds": speeds, "can_undo": dolphincfg.can_undo(),
                                "note": self._tweak_note, **tweaks.public(rec),
                                "patches": patches.status(text, game_id), "textures": tex,
                                "wiilink": {**{k: patches.WIILINK[k] for k in ("title", "why", "author", "source", "guide", "glyph", "cat")},
                                            "on": patches.WIILINK["name"] in dolphincfg.gecko_state(text)[1],
                                            "certs": patches.wii_certs_ready(paths),
                                            "console": patches.console_imported(paths),
                                            "backups": patches.nand_backups(Path.home() / "Downloads"),
                                            "busy": getattr(self, "_wiilink_busy", False),
                                            "private": {"server": self.cfg.get("private_wfc") or "",
                                                        "on": patches.PRIVATE["name"] in dolphincfg.gecko_state(text)[1],
                                                        "source": patches.PRIVATE["source"]}},
                                "cheats_on": eff.get("Core.EnableCheats") == "True"}
        except Exception:
            log.exception("run better check failed")

    def _patch(self, body: dict) -> None:
        """Switch one game patch (a Gecko code) or custom textures on or off, in the game's own settings file."""
        from . import dolphincfg, patches
        paths, game_id, _ = self._dolphin()
        on = bool(body.get("on"))
        try:
            if paths is None:
                raise OSError("Dolphin's settings folder wasn't found")
            if body.get("id") in ("pack_zip", "pack_folder", "pack_remove") or str(body.get("id")).startswith("pack_found:"):
                self._pack_command(body["id"], paths, game_id)
                return
            if body.get("id") == "wiilink":
                self._wiilink(paths, game_id, on)
                return
            if body.get("id") == "private_wfc":
                server = None
                if on:
                    server = patches.clean_server(body.get("server") or self.cfg.get("private_wfc"))
                    self.cfg["private_wfc"] = server
                self._wiilink(paths, game_id, on, server=server or "-")
                return
            if body.get("id") == "textures":
                dolphincfg.apply(paths, game_id, {("Video_Settings", "HiresTextures"): "True" if on else "False"})
            else:
                p = patches.by_id(str(body.get("id")))
                if p is None or game_id not in p["codes"]:
                    return
                sets = {("Core", "EnableCheats"): "True"} if on else {}
                def edit(t: str) -> str:
                    new = patches.switch(t, p["id"], game_id, on)
                    n = patches.code_lines(new)
                    if on and n > patches.CODE_LINES_MAX:
                        raise ValueError(f"with this one on, your add-ons would need {n} lines of game code and Dolphin "
                                         f"only has room for about {patches.CODE_LINES_MAX}. Switch another one off first")
                    return new
                dolphincfg.apply(paths, game_id, sets, edit=edit)
            log.info("game patch %s %s for %s", body.get("id"), "on" if on else "off", game_id)
            self._tweak_note = ("Saved. Restart Mario Kart Wii in Dolphin to see it (stop the game, start it again)."
                                if self.session.dolphin.hooked else "Saved. It applies the next time you start Mario Kart Wii.")
        except (OSError, ValueError) as e:
            log.exception("patch failed")
            self._tweak_note = f"Couldn't change Dolphin's settings: {e}"
        self._build_run_better()

    def _pack_command(self, what: str, paths, game_id: str) -> None:
        """Install a texture pack the player downloaded (zip or folder), or remove the one we installed."""
        from . import dolphincfg, patches, pick
        dest = patches.texture_dirs(paths.load, game_id)[0]
        if what == "pack_remove":
            removed = patches.remove_pack(dest)
            self._pack = {"note": "Texture pack removed: the game uses its own textures again." if removed else
                          "Nothing to remove: that folder wasn't filled by Star Tracker."}
            self._build_run_better()
            return
        if (getattr(self, "_pack", None) or {}).get("busy"):
            return
        start = str(Path.home() / "Downloads")
        title = "Pick the texture pack you downloaded" if what == "pack_zip" else "Pick the unzipped texture pack folder"

        def install(src: str) -> None:
            self._pack = {"busy": True, "done": 0, "total": 0, "note": f"Installing {Path(src).name}…"}
            self.root.after(0, self._build_run_better)
            try:
                n = patches.install_pack(Path(src), dest, progress=lambda d, t: self._pack.update(done=d, total=t))
                dolphincfg.apply(paths, game_id, {("Video_Settings", "HiresTextures"): "True"})
                self._pack = {"note": f"Installed {n:,} textures and switched custom textures on. Restart the game in Dolphin to see them."}
                log.info("texture pack %s installed: %d textures", Path(src).name, n)
            except (patches.PackError, OSError, ValueError) as e:
                log.exception("texture pack install failed")
                self._pack = {"note": f"Couldn't install it: {e}", "error": True}
            self.root.after(0, self._build_run_better)

        def tk_pick() -> None:   # no system picker here (Windows: Tk's is the native one); runs on the Tk thread
            from tkinter import filedialog
            src = (filedialog.askopenfilename(title=title, initialdir=start,
                                              filetypes=[("Zip archive", "*.zip"), ("All files", "*")])
                   if what == "pack_zip" else filedialog.askdirectory(title=title, initialdir=start))
            if src:
                threading.Thread(target=install, args=(src,), name="texture-pack", daemon=True).start()

        def go() -> None:   # off the Tk thread: the picker can stay open as long as the player likes
            if what.startswith("pack_found:"):   # one the page listed from Downloads: only from our own list
                src = what[len("pack_found:"):]
                if src not in {str(p) for p in patches.packs_in(Path(start))}:
                    return
            else:
                src = pick.ask("file" if what == "pack_zip" else "folder", title, start)
                if src is None:
                    self.root.after(0, tk_pick)
                    return
            if src:
                install(src)
        threading.Thread(target=go, name="texture-pack", daemon=True).start()

    def _wiilink(self, paths, game_id: str, on: bool, server: str | None = None) -> None:
        """Online play: download WiiLink's current code for this disc (off the Tk thread) and switch it on.
        With a server, the code comes from that private server instead. The two patch the same spots in
        the game, so switching one on takes the other out."""
        from . import dolphincfg, patches
        src = patches.PRIVATE if server else patches.WIILINK
        other = patches.WIILINK if server else patches.PRIVATE
        name, author = src["name"], src["author"]
        if not on:
            dolphincfg.apply(paths, game_id, {}, edit=lambda t: dolphincfg.set_gecko(t, name, author, [], False))
            self._tweak_note = "Online play switched off. Restart the game in Dolphin."
            self._build_run_better()
            return
        if getattr(self, "_wiilink_busy", False):
            return
        self._wiilink_busy = True

        def go():
            try:
                code = patches.fetch_wiilink(game_id, server=server)
                def strip_old(t):   # always the fresh code: drop an older copy, and the other server's code
                    t = dolphincfg.drop_gecko(dolphincfg.drop_gecko(t, name), other["name"])
                    return dolphincfg.set_gecko(t, name, author, code, True)
                dolphincfg.apply(paths, game_id, {("Core", "EnableCheats"): "True"}, edit=strip_old)
                self._tweak_note = ("Online play is set up. Restart the game in Dolphin, then pick "
                                    "Wii Wi-Fi Connection in the game's menu.")
                if server:
                    self._tweak_note = (f"Your private server ({server}) is set up. Restart the game in Dolphin, then pick "
                                        "Wii Wi-Fi Connection, and add your friends' friend codes.")
                log.info("%s code installed for %s (%d lines)", name, game_id, len(code))
            except (OSError, ValueError) as e:
                log.exception("online code download failed")
                self._tweak_note = f"Couldn't get {'the private server' if server else 'WiiLink'}'s code: {e}"
            finally:
                self._wiilink_busy = False
            self.root.after(0, self._build_run_better)
        threading.Thread(target=go, name="wiilink", daemon=True).start()
        self._build_run_better()

    def _open_textures(self) -> None:
        paths, game_id, _ = self._dolphin()
        if paths is None:
            return
        from . import patches
        d = patches.texture_dirs(paths.load, game_id)[0]
        d.mkdir(parents=True, exist_ok=True)
        _open_path(d)

    def _tweaks(self, body: dict) -> None:
        """Apply chosen recommendations to the game's Dolphin settings file, or undo the last time."""
        from . import dolphincfg
        self._build_run_better()
        paths, game_id, _ = self._dolphin()
        try:
            if body.get("action") == "undo":
                f = dolphincfg.undo()
                self._tweak_note = "Put back as it was. Restart the game to use it." if f else ""
            elif body.get("action") == "apply" and paths is not None:
                ids = set(body.get("ids") or []) if isinstance(body.get("ids"), list) else set()
                chosen = [c for c in getattr(self, "_rec", {}).get("changes", []) if c["id"] in ids]
                if chosen:
                    sets, lines = {}, {}
                    for c in chosen:
                        sets.update(c["sets"])
                        for sec, ls in c["lines"].items():
                            lines.setdefault(sec, []).extend(ls)
                    dolphincfg.apply(paths, game_id, sets, lines)
                    log.info("applied Dolphin tweaks for %s: %s", game_id, ", ".join(c["id"] for c in chosen))
                    self._tweak_note = ("Saved. Restart Mario Kart Wii in Dolphin to use it (stop the game, start it again)."
                                        if self.session.dolphin.hooked else "Saved. It applies the next time you start Mario Kart Wii.")
        except (OSError, ValueError) as e:
            log.exception("tweaks failed")
            self._tweak_note = f"Couldn't change Dolphin's settings: {e}"
        self._build_run_better()

    def _setup(self, lic, hist) -> dict:
        """The first-run checklist: what's working, and how to fix what isn't."""
        d = self.session.dolphin
        gid = self.session.game_id if d.hooked else ""
        region = {"RMCE01": "USA", "RMCP01": "PAL", "RMCJ01": "Japan", "RMCK01": "Korea"}.get(gid, "")
        err = self.session.last_error
        if sys.platform == "win32":
            hook_help = ("Press Play, or open Dolphin and start Mario Kart Wii. If Dolphin runs as administrator, "
                         "run Star Tracker as administrator too.")
        elif sys.platform == "darwin":
            hook_help = "Press Play, or open Dolphin and start Mario Kart Wii. On macOS, Star Tracker has to be started with sudo."
        else:
            hook_help = "Press Play, or open Dolphin and start Mario Kart Wii. Star Tracker finds it on its own within a few seconds."
        if err and "ermission" in err:
            hook_help = ("Dolphin was found, but its memory can't be read. Run Star Tracker as the same user as "
                         "Dolphin" + (" (and as administrator if Dolphin is)." if sys.platform == "win32" else "."))
        steps = [
            {"id": "dolphin", "ok": d.hooked, "title": "Dolphin is running", "help": hook_help},
            {"id": "game", "ok": bool(region),
             "title": f"Mario Kart Wii ({region}) is running" if region else "Mario Kart Wii is running",
             "help": "Start Mario Kart Wii in Dolphin. US, PAL, Japanese and Korean copies all work."},
            {"id": "save", "ok": bool(lic), "title": "Save file found",
             "help": self.saves.error or "Play once in Dolphin so the game creates its save. "
                     "If yours is somewhere unusual, set its path below in the Progress section."},
            {"id": "race", "ok": bool(hist), "title": "First Grand Prix tracked",
             "help": "Start any Grand Prix. The overlay appears at the top of the screen when the race begins."},
        ]
        return {"done": bool(hist), "steps": steps}

    def _diagnostics(self) -> str:
        """Plain facts for a bug report. No names, friend codes or paths."""
        d = self.session.dolphin
        home = str(Path.home())
        err = (self.session.last_error or "none").replace(home, "~")
        save_err = (self.saves.error or "").replace(home, "~")
        lines = [
            f"Star Tracker {__version__} ({self.updater.kind})",
            f"OS: {platform.platform()} ({platform.machine()})",
            f"Python: {platform.python_version()}",
            f"Dolphin: {'attached via ' + str(getattr(d, 'method', '')) if d.hooked else 'not attached'}",
            f"Game: {self.session.game_id or 'not detected'}",
            f"Save file: {'found' if self.saves.save else 'not found'}{' (' + save_err + ')' if save_err else ''}",
            f"Stats window: {self.window_kind or 'none'}",
            f"Last problem: {err}",
        ]
        if self.session.history_error:
            lines.append(f"History: {self.session.history_error.replace(home, '~')}")
        return "\n".join(lines)

    # ---------- names in the game's language ----------
    def lang(self) -> str:
        """The language for game names: the setting, or the game's own (disc region + Wii language)."""
        setting = self.cfg.get("name_lang", "auto")
        if setting in names.LANGS:
            return setting
        now = time.monotonic()
        if now >= getattr(self, "_wii_lang_at", 0):
            self._wii_lang_at = now + 30
            from . import dolphincfg
            p = dolphincfg.paths(self.cfg.get("dolphin_last_exe"))
            self._wii_lang = names.wii_language(p.game_settings.parent / "Wii" / "shared2" / "sys" / "SYSCONF") if p else None
        save = self.saves.save
        gid = self.session.game_id.strip() or (f"RMC{({'USA': 'E', 'PAL': 'P', 'JPN': 'J', 'KOR': 'K'}).get(save.region, 'E')}01"
                                               if save else "RMCE01")
        return names.auto_lang(gid, getattr(self, "_wii_lang", None))

    def _auto_lang(self) -> str:
        keep = self.cfg.get("name_lang")
        self.cfg["name_lang"] = "auto"
        try:
            return self.lang()
        finally:
            self.cfg["name_lang"] = keep

    def show(self, kind: str, name: str) -> str:
        return names.show(kind, name, self.lang())

    def cup_label(self, cup: int, cls: int) -> str:
        return f"{self.show('cup', CUP_NAMES[cup])} {CLASS_LABELS[cls]}"

    # ---------- the overlay in the menus: what to do next ----------
    def _menu_card(self, v) -> None:
        """Adds to v.menu what the overlay shows there: the cup just left, the next target, the setup."""
        m = v.menu
        if m.get("last"):
            m["last_label"] = self.cup_label(m["last"]["cup"], m["last"]["cls"])
        save = self.saves.save
        lic = save.licenses[max(0, min(self.license_slot, len(save.licenses) - 1))] if save and save.licenses else None
        key = (tuple(sorted((k, v_) for k, v_ in m.items() if k.startswith(("mode", "class", "mirror", "course", "character", "vehicle")))),
               self.saves.mtime, self.license_slot, self.lang())
        if getattr(self, "_card_key", None) != key:
            self._card_key = key
            try:
                self._card = self._card_for(m, lic) if lic else None
            except Exception:   # the overlay just shows less
                log.exception("menu card")
                self._card = None
        m["card"] = self._card

    def _card_for(self, m: dict, lic) -> dict | None:
        from .coach import CUP_COURSES
        from .hud import RANK_SHORT
        inv = self._inventory(lic)
        mode = m["mode"]
        if mode in (2, 5) and inv:   # Time Trials: the closest target, or the course picked
            rows = inv["tt"]["rows"]
            course = m["course"]
            row = rows[course] if 0 <= course < len(rows) and rows[course]["next"] else None
            if row is None:
                timed = [r for r in rows if r["ms"] and r["next"]]
                row = min(timed, key=lambda r: r["next"]["gap_ms"]) if timed else next((r for r in rows if r["next"]), None)
            if not row:
                return {"number": "★", "word": "every ghost", "sub": "all expert ghosts beaten", "state": "gold"}
            nx = row["next"]
            p = inv["picks"].get(row["course_id"], [None] * 4)[2]
            sub = f"{nx['name'].lower()} {nx['time']}" + (f" · {self.show('vehicle', p['yours'][1])}" if p else "")
            number = f"{nx['gap_ms'] / 1000:.2f}" if nx["gap_ms"] is not None else nx["time"]
            return {"number": number, "word": self.show("course", row["course"]), "sub": sub, "state": "tight"}
        # Grand Prix (or anything else): the next cup to 3-star, in the class being picked if there is one
        cls = 3 if m["mirror"] else m["class"]
        classes = [cls] if 0 <= cls < 4 else [0, 1, 2, 3]
        todo = [c for c in lic.cups if c.engine_class in classes and not c.three_stars]
        if not todo:
            if 0 <= cls < 4:
                return {"number": "3★", "word": f"all {CLASS_LABELS[cls]}", "sub": "every cup at 3 stars", "state": "gold"}
            return None
        best = min(todo, key=lambda c: (c.rank if c.completed else 9, c.engine_class, c.cup))
        number = RANK_SHORT[best.rank] if best.completed and best.rank < len(RANK_SHORT) else "–"
        sub = ""
        w = None
        if inv:
            from .picks import cup_pick
            w = cup_pick(inv["picks"], CUP_COURSES[best.cup], best.engine_class)
        bad = False
        if w:
            d, veh = w
            sub = f"{self.show('vehicle', veh)} · {self.show('character', d)}"
            have_c, have_v = names.character_name(m["character"]), names.vehicle_name(m["vehicle"])
            if have_v and have_c and (have_c, have_v) != (d, veh) and mode == 0:
                sub, bad = f"take {sub}", True
        return {"number": number, "word": self.cup_label(best.cup, best.engine_class), "sub": sub,
                "state": "gold", "sub_bad": bad}

    # ---------- snapshot for the page ----------
    def _snapshot(self, v) -> dict:
        d = self.session.dolphin
        save = self.saves.save
        lic = None
        if save and save.licenses:
            self.license_slot = max(0, min(self.license_slot, len(save.licenses) - 1))
            lic = save.licenses[self.license_slot]
            self.session.tt_best = {t.course: t.ms for t in lic.time_trials}  # what a Time Trial run has to beat
        gp = bool(v.header) and not v.tt
        self._remember_dolphin()
        play = {k: v_ for k, v_ in self.launcher.state(self.cfg, save.region if save else "").items() if k != "cmd"}
        state = {
            "play": play,
            "dolphin": "racing" if gp else ("connected" if d.hooked else "waiting"),
            "window": self.window_kind,
            "overlay": overlaycfg.state(self.cfg) | {"demo": time.monotonic() < self._demo_until},
            "goto": {"id": self._goto[0], "page": self._goto[1]},
            "names": names.table(self.lang()),
            "lang": {"setting": self.cfg.get("name_lang", "auto") if self.cfg.get("name_lang") in names.LANGS else "auto",
                     "auto": self._auto_lang(), "options": names.LANGS},
            "settings": {"auto_overlay": bool(self.cfg.get("auto_overlay", True)),
                         "update_checks": bool(self.cfg.get("update_checks", True)),
                         "star_cursor": bool(self.cfg.get("star_cursor", True))},
            "save": {"ok": bool(lic), "error": self.saves.error},
            "licenses": [{"slot": i, "name": l.name} for i, l in enumerate(save.licenses)] if save else [],
            "slot": self.license_slot,
            "license": (self._license(lic) | self._hours()) if lic else None,
            "live": self._live(v) if gp else None,
            "tt_live": {"course": v.course, "course_id": v.course_id, "headline": v.headline, "label": v.headline_label,
                        "sub": v.sub, "status": v.status, "slack": v.slack_s, "pace": v.pace, "target": v.tt_target,
                        "finished": v.finished} if v.tt else None,
        }
        hist, courses = self._history()
        state["history"], state["courses"] = hist, courses
        state["outlines_v"] = self.history_version
        state["inventory"] = self._inventory(lic)
        state["transfer"] = self._transfer_state()
        state["run_better"] = self._run_better
        if state["live"] is not None and self.session.speed.samples:
            from .perf import measure
            sp = measure(self.session.speed.samples[-120:])  # the last ~12 s
            state["live"]["speed"] = round(sp.avg) if sp else None
        state["events"] = self.events[-20:]
        state["coach"] = self._coach(lic, hist)
        state["update"] = self.updater.status()
        state["app"] = {"version": __version__, "os": _os_name(),
                        "autostart": _autostart() if sys.platform == "win32" else None}
        state["setup"] = self._setup(lic, hist)
        state["diagnostics"] = self._diagnostics()
        if self.session.history_error:
            state["history_error"] = self.session.history_error
        return state

    def _hours(self) -> dict:
        """Hours played (Dolphin's own count) and hours racing (Star Tracker's race log)."""
        from . import dolphincfg
        key = (self.history_version, int(time.monotonic() // 30))   # Dolphin updates its count as you play
        if getattr(self, "_hours_key", None) != key:
            self._hours_key = key
            ms = dolphincfg.time_played_ms(dolphincfg.paths(self.cfg.get("dolphin_last_exe")))
            try:
                racing = self.history.race_seconds()
            except Exception:
                racing = 0.0
            self._hours_cache = {"hours_played": None if ms is None else round(ms / 3_600_000, 1),
                                 "hours_racing": round(racing / 3600, 1)}
        return self._hours_cache

    @staticmethod
    def _license(lic) -> dict:
        def fmt(ms):
            m, rest = divmod(ms, 60000)
            return f"{m}:{rest / 1000:06.3f}"
        return {
            "name": lic.name, "vr": lic.vr, "races": lic.races, "wins": lic.firsts,
            "km": f"{lic.distance_km:,.0f}", "friend_code": lic.friend_code,
            "three_star_count": lic.three_star_count,
            "cups": [[{"completed": c.completed, "rank": c.rank, "trophy": c.trophy}
                      for c in lic.cups[cls * 8:(cls + 1) * 8]] for cls in range(4)],
            "tt": [{"course": course_name(t.course), "time": fmt(t.ms)}
                   for t in sorted(lic.time_trials, key=lambda t: t.course)],
        }

    @staticmethod
    def _live(v) -> dict:
        k = int(v.header.split("race ")[1].split(" ")[0]) - 1 if "race " in v.header else 0
        done = [c for c in v.cup if c[0] in ("ok", "fail")]
        finished_now = v.cup[k][0] in ("ok", "fail") if k < len(v.cup) else False
        return {
            "cup_name": v.header.split(",")[0], "course": v.course, "course_id": v.course_id,
            "race": k + 1, "status": v.status,
            "best_rank": v.best_rank, "rank_line": v.rank_line,
            "cups": [{"state": s, "score": sc} for s, sc in v.cup],
            "races_done": len(done),
            "races_left": 4 - k - (1 if finished_now else 0),
            "hidden_so_far": sum(int(sc) for _, sc in done if sc.lstrip("-").isdigit()),
            # the race right now, as the overlay shows it
            "headline": v.headline, "label": v.headline_label, "sub": v.sub, "margin": v.margin,
            "slack": v.slack_s, "pace": v.pace, "limit": v.finish_by,
            "losses": [{"name": n, "pts": p} for n, p in v.losses], "bonus": v.bonus_total,
            "position": v.position,
        }

    # ---------- events for toasts and celebrations ----------
    def add_events(self, events, cup_key) -> None:
        for ev in events:
            if ev[0] == "race_done":
                res = ev[1]
                ok = res.position == 1 and res.best_score >= THREE_STAR_RACE_SCORE
                prev_best = self._course_best.get(res.course_id)
                self._push({"kind": "race", "course": course_name(res.course_id), "course_id": res.course_id,
                            "hidden": res.best_score, "position": res.position, "ok": ok})
                if prev_best is not None and res.best_score > prev_best:
                    self._push({"kind": "best", "course": course_name(res.course_id), "hidden": res.best_score,
                                "prev": prev_best})
                self._course_best[res.course_id] = max(prev_best or res.best_score, res.best_score)
            elif ev[0] == "cup_done":
                cup, eclass, mirror = cup_key or (0, 0, False)
                cls = 3 if mirror else eclass
                self._push({"kind": "cup", "name": f"{CUP_NAMES[cup]} Cup {CLASS_LABELS[cls]}",
                            "cup": cup, "cls": cls, "rank": ev[3], "hidden": ev[1], "points": ev[2]})
        self._next_fast = 0.0

    def _push(self, e: dict) -> None:
        self._event_id += 1
        e["id"] = self._event_id
        e["at"] = time.time()
        self.events = (self.events + [e])[-40:]

    def _coach(self, lic, hist) -> dict | None:
        """Next target, if the coach module is there (cached with history)."""
        key = (self.history_version, self.saves.mtime, self.license_slot)
        if getattr(self, "_coach_cache", (None,))[0] == key:
            return self._coach_cache[1]
        target = None
        try:
            from . import coach
            cups = self.history.recent_cups(limit=500)
            stats = self.history.course_stats()
            if lic:
                target = coach.next_target(lic, cups, stats)
        except Exception:  # the page simply hides these sections
            pass
        self._coach_cache = (key, target)
        return target

    def _history(self) -> tuple[list, list]:
        if self._hist_cache[0] == self.history_version:
            return self._hist_cache[1], self._hist_cache[2]
        today = dt.date.today()
        cups = []
        for c in self.history.recent_cups(limit=40):
            when = dt.datetime.fromtimestamp(c.started_at)
            day = ("Today" if when.date() == today else "Yesterday" if when.date() == today - dt.timedelta(days=1)
                   else when.strftime("%d %b"))
            cls = 3 if c.mirror else c.engine_class
            cups.append({
                "id": c.id, "cup": c.cup, "cls": cls, "name": f"{CUP_NAMES[c.cup]} Cup {CLASS_LABELS[cls]}",
                "when": day, "status": c.status, "final_rank": c.final_rank,
                "races": [{"n": r.race_number, "course": course_name(r.course), "course_id": r.course,
                           "hidden": r.hidden, "position": r.position, "calc": r.hidden_calc,
                           "game": r.hidden_game, "points": r.points, "time_ms": r.finish_ms,
                           "frames": r.race_frames, "first_s": round(r.frames_in_first / 59.94, 1),
                           "walls": r.walls, "hits": r.hits, "falls": r.falls, "offroad": r.offroad_frames // 3,
                           "mts": r.mini_turbos, "items": r.item_hits, "rocket": r.rocket, "ai": r.ai_bonus,
                           "raw": raw_score(r, c.engine_class)}
                          for r in c.races],
                "why": _why(c),
            })
        raws: dict = {}   # (course, class) -> the scores before the game's 250 cap, where they can be worked out
        for eclass, _mirror, r in self.history.all_races():
            raws.setdefault((r.course, eclass), []).append(raw_score(r, eclass))
        courses = []
        self._course_best = {}
        mapped = self.history.mapped_courses()
        for s in self.history.course_stats():
            self._course_best[s.course] = max(self._course_best.get(s.course, s.best), s.best)
            leak, pts = max(s.avg_loss.items(), key=lambda kv: kv[1] or 0)
            courses.append({"course": course_name(s.course), "course_id": s.course, "cls": s.engine_class,
                            "races": s.races,
                            "best": s.best, "average": s.average, "share": s.share_250,
                            "leak": leak if pts else "", "leak_pts": pts or 0,
                            "raw_best": max((x for x in raws.get((s.course, s.engine_class), []) if x is not None), default=None),
                            "raw_avg": _raw_avg(raws.get((s.course, s.engine_class), [])),
                            "mapped": mapped.get((s.course, False), 0),
                            "mapped_mirror": mapped.get((s.course, True), 0)})
        self._hist_cache = (self.history_version, cups, courses)
        return cups, courses


def _os_name() -> str:
    return "windows" if sys.platform == "win32" else "mac" if sys.platform == "darwin" else "linux"


def _autostart() -> bool:
    from .install import autostart_enabled
    return autostart_enabled()


def _open_path(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 - our own data folder
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        if shutil.which(opener):
            subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def raw_score(r, eclass: int) -> int | None:
    """A race's hidden score before the game caps it at 250, so a race with points to spare shows them.
    Worked out from the stored counters; None when that doesn't agree with what was recorded
    (older races kept the clock running after the finish), so a made-up surplus never shows."""
    krt = krt_frames(r.course, eclass)
    if not krt or not r.race_frames:
        return None
    st = RaceStats(frames=r.race_frames, frames_in_first=r.frames_in_first, rocket_start=bool(r.rocket),
                   mini_turbos=r.mini_turbos, item_hits=r.item_hits, offroad_frames=r.offroad_frames,
                   wall_hits=r.walls, object_hits=r.hits, falls=r.falls, ai_bonus=r.ai_bonus)
    raw = raw_race_score(st, krt)
    if clamp(raw) != r.hidden_calc:
        return None
    return raw if raw > RACE_MAX else r.hidden


def _raw_avg(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def _why(c) -> str:
    """The first race that cost 3 stars, and what cost the most in it."""
    for r in c.races:
        if r.position != 1:
            return f"Race {r.race_number + 1}, {course_name(r.course)}: finished {r.position}."
        if r.hidden < THREE_STAR_RACE_SCORE:
            losses = {"Walls": 20 * r.walls, "Obstacle hits": 30 * r.hits, "Falls": 70 * r.falls,
                      "Off-road": r.offroad_frames // 3}
            name, pts = max(losses.items(), key=lambda kv: kv[1])
            extra = f" {name} cost {pts}." if pts else ""
            return f"Race {r.race_number + 1}, {course_name(r.course)}: {r.hidden}.{extra}"
    return ""


def run(wii_wheel: bool = False, auto_drift: bool = False, save_path: str | None = None,
        managed_overlay: bool = False) -> None:
    existing = running_instance()
    if existing:  # already running: just bring the stats window back
        open_window(existing)
        return
    if save_path:
        cfg = config.load()
        cfg["save_path"] = save_path
        config.save(cfg)
    history = History(config.data_dir() / "history.db")
    app_ref: dict = {}

    def license_name() -> str:
        app = app_ref.get("app")
        save = app.saves.save if app else None
        return save.licenses[app.license_slot].name if save and save.licenses else ""

    recorder = Recorder(history, license_name)
    session = Session(wii_wheel, auto_drift, recorder=recorder)
    app = App(session, history, managed_overlay)
    app_ref["app"] = app
    orig = recorder.handle

    def handle(events, game_id=""):
        orig(events, game_id)
        app.add_events(events, session.tracker.cup_key)
        app.mark_history_changed()
    recorder.handle = handle
    app.run()
    if app.handoff:  # an update or a step back: start that version, and come back here if it fails
        updater.hand_over(*app.handoff)
