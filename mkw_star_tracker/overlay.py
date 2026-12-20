"""The race overlay: one slanted plate at the top of the game window, Delta style.
    [▮ +34  SPARE  ▮▮▯▯]  [WALL −20]
A colour block (good / tight / short), the number, a word, the cup's four races, and a
flash for two seconds when a mistake costs points. What to show comes from hud.py.

Light by design: the shapes are made once and only their text and colours change, it
repaints only when what it shows changes, and it animates only on events (a fade-in when
it appears, a colour wipe when the state changes, the flash sliding in), a few frames each.
Windows composites an always-on-top window over the game on every repaint, so this matters.

overlay mode (default): borderless override-redirect window, positioned by us and left
  alone by window managers (tiling ones included). managed mode: a normal window titled
  "mkw-star-tracker" for window-manager rules. Window plumbing lives in overlay_win.py.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time

from . import config, gamewin, overlaycfg, style
from .hud import BAD, GOLD, GOOD, HIDDEN, MENU, RACE, RESULT, TIGHT, Hud, HudModel
from .overlay_win import (APP_ID, HYPRLAND, _import_tk, _win_hwnd, _win_user32, adopt_old_position,  # noqa: F401
                          anchor_on, open_root, position, win_map_quietly, win_raise)
from .view import Session, View

log = logging.getLogger(__name__)
WORDS = ("pace", "spare", "short", "finish by", "secured", "missed", "cup", "waiting", "target", "new best", "slower")   # the label's top line
SUBS = ("race 4", "best 2 stars", "best rank E", "3 stars", "vs expert unlock", "unlocked expert")                         # its small second line  # widest sets the plate width
# Base sizes in pixels at scale 1 (u() scales them)
H, SLANT, INSET, BLOCK, PAD, GAP, CUP_W, CUP_H, CUP_GAP = 40, 4, 7, 6, 12, 6, 7, 15, 4


class Overlay:
    def __init__(self, session: Session | None, managed: bool = False, interval_ms: int = 100,
                 master=None, cfg: dict | None = None, on_quit=None):
        """Standalone (master=None): owns the Tk root and its own loop.
        Inside the app: a Toplevel of `master`; the app calls update(view)."""
        tk, tkfont = _import_tk()
        self.tk = tk
        self.session, self.managed, self.interval = session, managed, interval_ms
        self.cfg = cfg if cfg is not None else config.load()
        self.embedded = master is not None
        self.on_quit = on_quit
        self.visible = True
        self.root = root = tk.Toplevel(master) if self.embedded else open_root()
        root.title(APP_ID)
        if not managed:
            root.overrideredirect(True)
            if sys.platform.startswith("linux"):
                try:
                    root.attributes("-type", "notification")  # see overlay_win: never take focus from the game
                except tk.TclError:
                    pass
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.opts = overlaycfg.resolve(self.cfg)
        self.C = Colors(self.opts["palette"])
        self.bg = self.C.PLATE  # a solid window everywhere: see _layout
        root.configure(bg=self.bg)
        self.dpi = 1.0
        if sys.platform == "win32":  # fonts grow with DPI on their own; pixel sizes follow them
            try:
                self.dpi = max(1.0, min(3.0, root.winfo_fpixels("1i") / 96))
            except tk.TclError:
                pass
        self._set_alpha()
        self._screen = self._screen_box()
        self._game = None          # gamewin.GameWindow: the overlay sits on the game's screen and desktop
        self._mapped_on = None     # the desktop the overlay was last shown on
        self._mapped = True        # on screen (a new window is, once Tk is idle)
        self._parked = False       # hidden because the game's desktop isn't on screen
        if self.cfg.get("manual_pos") and not self.cfg.get("anchor"):
            root.geometry(f"+{int(self.cfg['x'])}+{int(self.cfg['y'])}")

        self._cond = cond = _family(tkfont.families(root), style.COND)
        self._sans = sans = _family(tkfont.families(root), style.SANS)
        self.f_num = tkfont.Font(root, family=cond, weight="bold", slant="italic")
        self.f_word = tkfont.Font(root, family=cond, slant="italic")
        self.f_flash = tkfont.Font(root, family=cond, weight="bold", slant="italic")
        self.f_sub = tkfont.Font(root, family=cond, slant="italic")
        self.f_small = tkfont.Font(root, family=sans)
        self._apply_fonts()
        self._apply_scale()

        self.canvas = c = tk.Canvas(root, bg=self.bg, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="Show details", command=self.toggle_expanded)
        self.menu.add_command(label="Bigger", command=lambda: self.rescale(1.1))
        self.menu.add_command(label="Smaller", command=lambda: self.rescale(1 / 1.1))
        self.menu.add_command(label="More opaque", command=lambda: self.realpha(+0.08))
        self.menu.add_command(label="More see-through", command=lambda: self.realpha(-0.08))
        self.menu.add_command(label="Reset size and position", command=self.reset_layout)
        self.menu.add_separator()
        self.menu.add_command(label="Quit", command=self.quit)

        self._drag = self._resize = None
        self._hover = False
        self._grip_box = (0, 0, 0, 0)
        self._resize_cursor = "size_nw_se" if sys.platform == "win32" else "bottom_right_corner"
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._motion_drag)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Motion>", self._hover_motion)
        c.bind("<Enter>", lambda e: self._set_hover(True))
        c.bind("<Leave>", lambda e: self._set_hover(False))
        c.bind("<Double-Button-1>", lambda e: self.toggle_expanded())
        c.bind("<Button-3>", self._popup)
        c.bind("<Button-2>", self._popup)  # macOS right-click
        c.bind("<MouseWheel>", lambda e: self.rescale(1.05 if e.delta > 0 else 1 / 1.05))
        c.bind("<Button-4>", lambda e: self.rescale(1.05))  # X11 wheel
        c.bind("<Button-5>", lambda e: self.rescale(1 / 1.05))
        root.bind("<Escape>", lambda e: self.quit())
        root.protocol("WM_DELETE_WINDOW", self.quit)
        if managed:
            root.bind("<Configure>", self._wm_resized)

        self.model = HudModel(self.opts)
        self.hud = Hud()
        self._view = View()
        self._last = None          # what's drawn: (hud, details); None forces a full layout
        self._size = None          # window size (row + flash + details)
        self._row_w = self._row_h = 0
        self._flash_shown = ""
        self._num_w = self._num_need = 0
        self._label_w = self._label_need = 0   # the menus show names: the label grows to fit them
        self._x_num = 0      # the number's right edge (a drawn star sits there, the digits move left)
        self._flash_need = 0
        self._wipe_job = None
        self._draw_job = None
        self._drawn_at = 0.0
        self._next_lift = 0.0
        self._drag_from = (0, 0)
        self._redraws = 0          # repaints, logged once a minute: a cheap check that it stays light
        self._mt_box = (0, 0, 0, 0)  # the mini-turbo meter's bar, set by _layout
        self._mt_shown = None        # what the meter shows now: None (hidden) or (px, ready, bike)
        self.mt_source = getattr(session, "mini_turbo", None)   # -> game.MiniTurbo | None
        self.root.after(500, self._mt_tick)
        self._stats_at = time.monotonic()
        self._fg = None            # Windows: who had the keyboard at the last check
        self._force_raise = True   # Windows: restack at the next raise even if still topmost

    # ---------- settings ----------
    def u(self, n: float) -> int:
        return round(n * self.cfg["scale"] * self.dpi)

    def _set_alpha(self) -> None:
        try:
            self.root.attributes("-alpha", max(0.3, min(1.0, self.cfg["alpha"])))
        except self.tk.TclError:
            pass

    def _apply_scale(self) -> None:
        s = self.cfg["scale"]
        for f, size in ((self.f_num, 22), (self.f_word, 10), (self.f_flash, 12), (self.f_small, 9), (self.f_sub, 8)):
            f.configure(size=max(6, round(size * s)))

    def set_scale(self, scale: float, save: bool = True) -> None:
        scale = max(0.6, min(2.5, scale))
        if abs(scale - self.cfg["scale"]) < 0.005:
            return
        self.cfg["scale"] = scale
        self._apply_scale()
        self._last = None
        self.draw(self.hud, self._view)
        if save:
            config.save(self.cfg)

    def rescale(self, f: float) -> None:
        self.set_scale(self.cfg["scale"] * f)

    def realpha(self, d: float) -> None:
        self.cfg["alpha"] = max(0.3, min(1.0, self.cfg["alpha"] + d))
        self._set_alpha()
        config.save(self.cfg)

    def apply_options(self, opts: dict | None = None) -> None:
        """New overlay options (overlaycfg): colours, fonts, shape, what to show. Redraws."""
        self.opts = opts or overlaycfg.resolve(self.cfg)
        self.C = Colors(self.opts["palette"])
        self.bg = self.C.PLATE
        self.root.configure(bg=self.bg)
        self.canvas.configure(bg=self.bg)
        self.model.configure(self.opts)
        self._apply_fonts()
        self._apply_scale()
        self._set_alpha()
        self._num_need = self._flash_need = self._label_need = 0
        self._last = self._size = None
        self.draw(self.hud, self._view)

    def _apply_fonts(self) -> None:
        fam = self._sans if self.opts["font"] == "sans" else self._cond
        slant = "roman" if self.opts["font"] == "sans" else "italic"
        for f in (self.f_num, self.f_word, self.f_flash, self.f_sub):
            f.configure(family=fam, slant=slant)

    def toggle_expanded(self) -> None:
        self.cfg["expanded"] = not self.cfg["expanded"]
        self.menu.entryconfigure(0, label="Hide details" if self.cfg["expanded"] else "Show details")
        self._last = None
        self.draw(self.hud, self._view)
        config.save(self.cfg)

    def reset_layout(self) -> None:
        for k in ("x", "y", "scale", "manual_pos", "rel_x", "rel_y", "anchor"):
            self.cfg[k] = config.DEFAULTS[k]
        self._apply_scale()
        self._last = self._size = None
        self.draw(self.hud, self._view)
        config.save(self.cfg)

    def _set_hover(self, on: bool) -> None:
        if self._resize:
            return
        self._hover = on
        self.canvas.itemconfigure("grip", state="normal" if on else "hidden")

    def quit(self) -> None:
        config.save(self.cfg)
        if self.on_quit:
            self.on_quit()
        else:
            self.root.destroy()

    # ---------- mouse, window, following the game ----------
    def _in_grip(self, x: int, y: int) -> bool:
        x0, y0, x1, y1 = self._grip_box
        return x0 <= x <= x1 and y0 <= y <= y1

    def _press(self, e) -> None:
        if self._in_grip(e.x, e.y):
            self._resize = (e.x_root, e.y_root, self.cfg["scale"], self._size[0] if self._size else 1)
        else:
            self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())
            self._drag_from = (self.root.winfo_x(), self.root.winfo_y())

    def _motion_drag(self, e) -> None:
        if self._resize:
            x0, _, scale0, w0 = self._resize
            self.set_scale(scale0 * max(0.2, (w0 + e.x_root - x0) / w0), save=False)
        elif self._drag:
            self.root.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _release(self, e) -> None:
        if self._drag and (self.root.winfo_x(), self.root.winfo_y()) != self._drag_from:
            self.cfg["x"], self.cfg["y"] = self.root.winfo_x(), self.root.winfo_y()
            self.cfg["manual_pos"] = True
            g = self._game
            # Remember where it is on the game, so it follows the game when it moves, changes
            # size or goes fullscreen. With no game window known, it stays where you put it.
            w = self._row_w or self.root.winfo_width()
            self.cfg["anchor"] = anchor_on(g, self.cfg["x"], self.cfg["y"], w) if g else None
            self.cfg["rel_x"] = self.cfg["rel_y"] = None
        self._drag = self._resize = None
        config.save(self.cfg)

    def _hover_motion(self, e) -> None:
        self.canvas.configure(cursor=self._resize_cursor if self._in_grip(e.x, e.y) else "fleur")

    def _wm_resized(self, e) -> None:
        # managed mode: follow a size the window manager gave us
        if e.widget is self.root and self._size and abs(e.width - self._size[0]) > 6:
            self.set_scale(self.cfg["scale"] * e.width / self._size[0])

    def _popup(self, e) -> None:
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def follow(self, game) -> None:
        """Sit on the game: same screen, same desktop. `game` is a gamewin.GameWindow, or None
        if the game window can't be found (then: the top of the screen, as before)."""
        prev = self._game
        self._game = game
        if game and self._row_w and adopt_old_position(self.cfg, game, self._row_w):
            config.save(self.cfg)
            prev = None  # re-place
        if game and (prev is None or game.fullscreen != prev.fullscreen):
            self._next_lift = 0.0  # just went fullscreen: get back on top now
            self._force_raise = True
        moved = (game.rect if game else None) != (prev.rect if prev else None)
        if not self.managed:
            # Hyprland and sway keep an overlay on the desktop that was showing when it appeared.
            # While the game's desktop is off screen, hide it (rather than leave it over whatever
            # you switched to); once that desktop is on screen, show it there. Only ever move it
            # while it's on screen: Hyprland ignores moves made to a hidden window.
            self._parked = bool(game and game.desktop is not None and not game.showing)
            if self.visible and self._parked:
                if self._mapped:
                    self.root.withdraw()
                    self._mapped = False
                return
            if (self.visible and game and game.desktop is not None
                    and (not self._mapped or game.desktop != self._mapped_on)):
                if self._mapped:
                    self.root.withdraw()
                self._map()  # placed on the game at the next draw, once it's on screen
                return
        if moved and self._size and self._mapped:
            self._place(*self._size)

    def follow_game(self, every: float = 1.0) -> None:
        """Look for the game's window about once a second (cheap) and follow it."""
        now = time.monotonic()
        if now < getattr(self, "_next_follow", 0.0) or self.session is None:
            return
        self._next_follow = now + every
        from . import gamewin
        d = self.session.dolphin
        if not d.hooked:
            self.follow(None)
            return
        g = gamewin.find(d.pid)
        if g is not None or self._game is None:  # not found for a moment (minimised, mid-switch): stay put
            self.follow(g)
        if sys.platform == "win32":
            self._guard_focus(d.pid)
        if now - self._stats_at >= 60 and self.visible:
            log.info("overlay: %.1f repaints/s over the last minute", self._redraws / (now - self._stats_at))
            self._redraws, self._stats_at = 0, now

    def _guard_focus(self, dolphin_pid: int) -> None:
        """Windows: if the overlay ends up with the keyboard, give it back to the game (Dolphin
        ignores the controller, and Windows may slow it down, while it isn't in front).
        Logs who has the keyboard whenever that changes, for bug reports."""
        try:
            hwnd, pid = gamewin.foreground()
            who = "Dolphin" if pid == dolphin_pid else "Star Tracker" if pid == os.getpid() else f"pid {pid}"
            if who != self._fg:
                log.info("keyboard focus: %s", who)
                self._fg = who
            g = self._game
            if pid == os.getpid() and g and g.handle and hwnd == _win_hwnd(self.root):
                _win_user32()[0].SetForegroundWindow(g.handle)
                log.info("overlay had the keyboard: gave it back to Dolphin")
        except Exception:
            pass

    def _map(self) -> None:
        """Put the overlay on screen, fading in, without taking focus from the game."""
        g = self._game
        self._mapped_on = g.desktop if g else None
        nudge = HYPRLAND and not self.managed
        if nudge:  # invisible until it's been nudged into place (see _nudge)
            self._set_alpha_now(0.0)
        self._force_raise = True
        if sys.platform == "win32" and not self.managed:
            try:
                win_map_quietly(self.root)
            except Exception:  # never let a window-system call stop the overlay's loop
                self.root.deiconify()
        else:
            self.root.deiconify()
        self._mapped = True
        self._next_lift = 0.0
        self._size = None  # re-apply geometry once mapped again
        self._last = None
        if nudge:
            self.root.after(150, self._nudge)
        else:
            self._set_alpha()

    def _set_alpha_now(self, a: float) -> None:
        try:
            self.root.attributes("-alpha", a)
        except self.tk.TclError:
            pass

    def _nudge(self, step: int = 0, tries: int = 0) -> None:
        """Hyprland shows a re-mapped override-redirect window where it last saw it and drops
        the moves Tk sends just after mapping; Tk then skips repeating an unchanged position.
        So, while it's still invisible: move it a little off and, a moment later, to the real
        spot (by more than a couple of pixels: Hyprland ignores moves that small). Then fade in."""
        if not self._mapped:
            return  # hidden again meanwhile; the next _map starts over
        if not self._size:  # not drawn yet
            if tries < 20:
                self.root.after(50, self._nudge, step, tries + 1)
            else:
                self._set_alpha()
            return
        w, h = self._size
        x, y = position(self.cfg, self._game, self._row_w or w, self._row_h or h, self.u(10), self._screen)
        d = 8 if step == 0 else 0
        self.root.geometry(f"{w}x{h}+{x + d}+{y + d}")
        if step == 0:
            self.root.after(120, self._nudge, 1)
        else:
            self._set_alpha()

    def _place(self, w: int, h: int) -> None:
        """Size, and position unless the window manager does that (--managed)."""
        if self.managed:
            self.root.geometry(f"{int(w)}x{int(h)}")
            return
        x, y = position(self.cfg, self._game, self._row_w or w, self._row_h or h, self.u(10), self._screen)
        self.root.geometry(f"{int(w)}x{int(h)}+{int(x)}+{int(y)}")

    def show(self) -> None:
        if not self.visible:
            self.visible = True
            if not self._parked:
                self._map()

    def hide(self) -> None:
        if self.visible:
            self.visible = False
            if self._mapped:
                self.root.withdraw()
                self._mapped = False

    def _screen_box(self) -> tuple[int, int, int, int]:
        """(x, y, w, h) of the screen to centre on: the focused monitor on
        Hyprland, otherwise the screen Tk reports (the primary on Windows)."""
        if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            try:
                out = subprocess.run(["hyprctl", "monitors", "-j"], capture_output=True,
                                     text=True, timeout=1).stdout
                mons = json.loads(out)
                m = next((m for m in mons if m.get("focused")), mons[0])
                sc = m.get("scale", 1) or 1
                return m["x"], m["y"], round(m["width"] / sc), round(m["height"] / sc)
            except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
                pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    # ---------- drawing ----------

    # ---------- drawing ----------
    def _layout(self) -> None:
        """Make every shape once for the current size; later updates only restyle them.
        The plate is a rectangle on purpose: Tk can't make part of a window see-through on
        Linux, and on Windows the see-through colour trick makes it a layered window that's
        composited over the game on every frame. The slant lives inside: the state bar, the
        cup marks and the flash, inset so rounded window corners never clip them.
        Three shapes (overlay options): standard [▮ +34 SPARE ▮▮▯▯], compact [▮ +34] and
        stacked (the word under the number). All make the same shapes, so draw() is shared."""
        c, u, o, C = self.canvas, self.u, self.opts, self.C
        c.delete("all")
        shape = o["shape"]
        k, block = u(o["slant"]), u(o["block_w"])
        self._num_w = max(self.f_num.measure("−888"), self._num_need)
        label_w = max(max(self.f_word.measure(w.upper()) for w in WORDS),
                      max(self.f_sub.measure(w.upper()) for w in SUBS), self._label_need)
        self._label_w = label_w
        x_bar = u(INSET)
        x_num = x_bar + block + k + u(8) + self._num_w    # the number's right edge
        cups_w = 4 * u(CUP_W) + 3 * u(CUP_GAP)
        show_cup = o["show_cup"] and shape != "compact"
        show_label = (o["show_word"] or o["show_sub"]) and shape != "compact"
        h = u(H)
        num_y = h // 2
        if shape == "stacked":
            x_word = x_bar + block + k + u(8)
            x_cup = x_num + u(10)
            h = u(H) + (u(28) if show_label else 0)
            num_y = u(H) // 2 + u(1)
            self._wy = u(H) + u(6)
            w = max(x_cup + (cups_w if show_cup else 0), x_word + (label_w if show_label else 0)) + k + u(PAD)
            flash_a = x_bar + block + k + u(2)
        else:
            x_word = x_num + u(7)
            x_cup = x_word + (label_w + u(12) if show_label else 0)
            self._wy = h // 2
            w = (x_cup + cups_w if show_cup else x_cup) + k + u(PAD)
            flash_a = x_word - u(4) if shape == "standard" else x_bar + block + k + u(2)
        # a flash covers the word and cup marks for two seconds: make sure the longest fits
        w = max(w, flash_a + self._flash_need + 2 * u(10) + k + u(INSET))
        self._row_w, self._row_h = w, h
        self._flash_area = (flash_a, w - u(INSET))
        top, bot = u(INSET), h - u(INSET)
        c.create_rectangle(0, 0, w - 1, h - 1, fill=C.PLATE, outline=C.LINE if o["border"] else C.PLATE,
                           tags=("row", "plate"))
        c.create_polygon(x_bar + k, top, x_bar + k + block, top, x_bar + block, bot, x_bar, bot,
                         fill=C.GOOD, outline="", tags=("row", "block"))
        c.create_rectangle(0, 0, 0, 0, fill=C.GOOD, outline="", state="hidden", tags=("row", "wipe"))
        self._x_num = x_num
        c.create_text(x_num, num_y, anchor="e", font=self.f_num, fill=C.INK, tags=("row", "num"))
        c.create_polygon(0, 0, 0, 0, fill=C.GOLD, outline="", state="hidden", tags=("row", "numstar"))
        self._num_y = num_y
        label_state = "normal" if show_label else "hidden"
        c.create_text(x_word, self._wy + u(1), anchor="w", font=self.f_word, fill=C.INK_2, state=label_state,
                      tags=("row", "word"))
        c.create_text(x_word, self._wy + u(8), anchor="w", font=self.f_sub, fill=C.INK_3, state="hidden",
                      tags=("row", "sub"))
        self._show_label = show_label
        cy, t, s3 = num_y, u(CUP_H) // 2, u(3) if o["slant"] else 0
        for i in range(4):
            x0 = x_cup + i * (u(CUP_W) + u(CUP_GAP))
            c.create_polygon(x0 + s3, cy - t, x0 + s3 + u(CUP_W), cy - t, x0 + u(CUP_W), cy + t, x0, cy + t,
                             fill="", outline=C.INK_3, width=max(1, u(1.4)),
                             state="normal" if show_cup else "hidden", tags=("row", f"cup{i}"))
        self._show_cup = show_cup
        # The mini-turbo meter: a thin bar along the plate's bottom edge, only while drifting.
        mt_y1 = h - max(1, u(2))
        self._mt_box = (u(INSET), mt_y1 - max(2, u(3)), w - u(INSET), mt_y1)
        self._mt_shown = None
        for tag in ("mttrack", "mtblue", "mtorange", "mttick"):
            c.create_rectangle(0, 0, 0, 0, fill=C.BG, outline="", state="hidden", tags=("mt", tag))
        c.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill=C.BAD, outline="", state="hidden", tags=("row", "flashbg"))
        c.create_text(0, h // 2, anchor="w", font=self.f_flash, fill="#FFFFFF", state="hidden", tags=("row", "flash"))
        c.create_rectangle(0, h, w, h, fill=C.PLATE, outline=C.LINE, state="hidden", tags=("detailsbg",))
        c.create_text(u(12), h + u(8), anchor="nw", font=self.f_small, fill=C.INK_2, width=w - u(24),
                      state="hidden", tags=("details",))
        g = u(12)
        for i in range(3):
            d = u(3) + i * u(3)
            c.create_line(w - u(5) - d, h - u(4), w - u(5), h - u(4) - d, fill=C.INK_3,
                          width=max(1, u(1.2)), state="normal" if self._hover else "hidden", tags=("row", "grip"))
        self._grip_box = (w - g - u(6), h - g, w, h)
        self._flash_shown = ""

    def draw(self, hud: Hud, v: View) -> None:
        details = self._details(v) if self.cfg["expanded"] else ""
        key = (hud, details, self.cfg["scale"])
        if key == self._last:
            return
        prev = self._last[0] if self._last else None
        digits, star = _split_star(hud.number)
        need = (self.f_num.measure(digits) if digits else 0) + (self._star_w() if star else 0)
        if need > self._num_w:
            self._num_need, self._last = need, None
        label = max(self.f_word.measure(hud.word.upper()) if hud.word else 0,
                    self.f_sub.measure(hud.sub.upper()) if hud.sub else 0)
        if label > self._label_w:
            self._label_need, self._last = label, None
        elif hud.mode != MENU and self._label_need:   # back in a race: the usual width again
            self._label_need, self._last = 0, None
        if self._last is None or self._last[2] != self.cfg["scale"]:
            self._layout()
            prev = None
        self._last = key
        self._redraws += 1
        c = self.canvas
        color = self.C.state.get(hud.state, self.C.GOOD)
        num_fill = self.C.INK if hud.mode == RESULT and hud.state != GOLD else color
        x, y = self._x_num, c.coords("num")[1]
        if star:  # "1★": the digit, then a drawn star in the same colour
            sw = self._star_w()
            r = sw * 0.42
            c.coords("numstar", *_star_points(x - r - self.u(1), self._num_y + self.u(1), r))
            c.itemconfigure("numstar", fill=num_fill, state="normal")
            c.itemconfigure("num", text=digits, fill=num_fill)
            c.coords("num", x - sw, y)
        else:
            c.itemconfigure("numstar", state="hidden")
            c.itemconfigure("num", text=hud.number, fill=num_fill)
            c.coords("num", x, y)
        c.itemconfigure("word", text=hud.word.upper())
        wx = c.coords("word")[0]
        if hud.sub and self._show_label:  # two lines: the word, and a small line under it
            c.coords("word", wx, self._wy - self.u(5))
            c.coords("sub", wx, self._wy + self.u(8))
            c.itemconfigure("sub", text=hud.sub.upper(), state="normal", fill=self.C.BAD if hud.sub_bad else self.C.INK_3)
        else:
            c.coords("word", wx, self._wy + self.u(1))
            c.itemconfigure("sub", state="hidden")
        if prev is None or prev.state != hud.state:
            if prev is not None and prev.mode == hud.mode == RACE:
                self._wipe(color)
            else:
                c.itemconfigure("block", fill=color)
        for i in range(4):  # no marks at all (a Time Trial): hide them
            mark = hud.cup[i] if i < len(hud.cup) else None
            fill = self.C.GOLD if mark == "ok" else self.C.BAD if mark == "x" else ""
            outline = self.C.GOLD if mark == "now" else ("" if fill else self.C.INK_3)
            c.itemconfigure(f"cup{i}", fill=fill, outline=outline,
                            state="hidden" if mark is None or not self._show_cup else "normal")
        # details under the row (double-click)
        c.itemconfigure("details", text=details, state="normal" if details else "hidden")
        dh = 0
        if details:
            bb = c.bbox("details")
            dh = bb[3] - self._row_h + self.u(10) if bb else 0
            c.coords("detailsbg", 0, self._row_h - 1, self._row_w - 1, self._row_h + dh - 1)
        c.itemconfigure("detailsbg", state="normal" if details else "hidden")
        if hud.flash != self._flash_shown:
            self._show_flash(hud.flash, hud.flash_state)
        self._resize_window(dh)

    def _star_w(self) -> int:
        """Room for a drawn star the height of the number's digits."""
        return round(self.f_num.metrics("ascent") * 0.85)

    def _details(self, v: View) -> str:
        lines = [x for x in (v.header, v.course, v.sub, v.cup_line, v.rank_line) if x] + v.details
        return "\n".join(lines) or v.sub or "Waiting for a Grand Prix"

    def _resize_window(self, details_h: int) -> None:
        w = self._row_w
        h = self._row_h + max(0, details_h)
        self.canvas.configure(width=w, height=h)
        if (w, h) != self._size:
            self._size = (w, h)
            self._place(w, h)

    def _show_flash(self, text: str, state: str) -> None:
        """A flash slides in over the word and cup marks (5 frames) and leaves them there
        after two seconds. The window never changes size: resizing makes compositors
        redraw and animate it."""
        c, u = self.canvas, self.u
        was = bool(self._flash_shown)
        self._flash_shown = text
        if not text:
            for tag in ("flashbg", "flash"):
                c.itemconfigure(tag, state="hidden")
            return
        need = self.f_flash.measure(text.upper())
        a, b = self._flash_area
        if need + 2 * u(10) + u(SLANT) > b - a:  # longer than ever before: widen the plate once
            self._flash_need, self._last = need, None
            self._layout()
            a, b = self._flash_area
        h, k, ins = self._row_h, u(SLANT), u(INSET)
        c.coords("flashbg", a + k, ins, b, ins, b - k, h - ins, a, h - ins)
        c.coords("flash", a + k + u(10), h // 2)
        dark = state in (GOOD, GOLD, TIGHT)
        fill = {GOOD: self.C.INK, GOLD: self.C.GOLD, TIGHT: self.C.TIGHT}.get(state, self.C.BAD)
        c.itemconfigure("flashbg", fill=fill, state="normal")
        c.itemconfigure("flash", text=text.upper(), fill=self.C.BG if dark else "#FFFFFF", state="normal")
        c.tag_raise("flashbg"), c.tag_raise("flash")
        if was or not self.opts["animations"]:  # already showing (off-road adding up): no new slide
            return
        steps, off = 5, u(18)
        c.move("flashbg", off, 0)
        c.move("flash", off, 0)

        def slide(i=1):
            if self._flash_shown != text:
                return
            c.move("flashbg", -off / steps, 0)
            c.move("flash", -off / steps, 0)
            if i < steps:
                self.root.after(24, slide, i + 1)
        self.root.after(16, slide)

    def _wipe(self, color: str) -> None:
        """A bar of the new state colour sweeps across the plate (8 frames), the block takes it."""
        c, u = self.canvas, self.u
        if self._wipe_job:
            self.root.after_cancel(self._wipe_job)
            self._wipe_job = None
        if not self.opts["animations"]:
            c.itemconfigure("block", fill=color)
            return
        h, w = self._row_h, self._row_w
        steps = 8

        def frame(i=1):
            f = i / steps
            a, b = (1, w * f * 2) if f <= 0.5 else (w * (f - 0.5) * 2, w - 1)
            c.coords("wipe", a, 1, min(b, w - 1), h - 1)
            c.itemconfigure("wipe", fill=color, state="normal" if i < steps else "hidden")
            if i == steps // 2:
                c.itemconfigure("block", fill=color)
            if i < steps:
                c.tag_raise("wipe", "plate")
                self._wipe_job = self.root.after(22, frame, i + 1)
            else:
                self._wipe_job = None
        frame()

    def update(self, v: View) -> None:
        """Work out what to show and draw it; also re-assert topmost now and then."""
        now = time.monotonic()
        self._view = v
        self.hud = self.model.update(v, now)
        if self.hud.mode == HIDDEN and not self.embedded:  # standalone: say why it's empty
            self.hud = Hud(word="waiting", state=GOOD)
        if not self.visible or not self._mapped:
            return
        drawn = self._last[0] if self._last else None
        event = (drawn is None or drawn.mode != self.hud.mode or drawn.state != self.hud.state
                 or bool(drawn.flash) != bool(self.hud.flash) or drawn.cup != self.hud.cup)
        if event or now - self._drawn_at >= 0.25:
            self._draw_now()
        elif not self._draw_job:  # the number moved: catch up within a quarter second
            self._draw_job = self.root.after(int((0.25 - (now - self._drawn_at)) * 1000) + 1, self._draw_now)
        if not self.managed and now >= self._next_lift:
            # Some WMs drop topmost when another window goes fullscreen. Restacking
            # costs the compositor a little, so only every few seconds.
            if sys.platform == "win32":
                try:
                    win_raise(self.root, force=self._force_raise)
                except Exception:
                    self.root.lift()
            elif self._force_raise:  # restacking makes the compositor redo the screen: only when needed
                self.root.lift()
            self._force_raise = False
            self._next_lift = now + 3.0

    def _draw_now(self) -> None:
        if self._draw_job:
            self.root.after_cancel(self._draw_job)
            self._draw_job = None
        self._drawn_at = time.monotonic()
        if self.visible and self._mapped:
            self.draw(self.hud, self._view)

    # ---------- mini-turbo meter ----------
    MT_FAST_MS, MT_SLOW_MS = 33, 250   # ~30 reads a second during a race, 4 otherwise

    def _mt_tick(self) -> None:
        """Its own quick loop: a drift charges blue in 1 to 2 seconds, too fast for the 10 Hz poll.
        Reads 6 bytes and repaints only when the bar moves by a pixel or changes colour."""
        delay, mt = self.MT_SLOW_MS, None
        try:
            if (self.mt_source is not None and self.opts.get("show_mt", True) and self.visible
                    and self._mapped and self._last is not None and self.hud.mode == RACE):
                delay = self.MT_FAST_MS
                mt = self.mt_source()
            self._mt_draw(mt)
        except Exception:   # the meter is extra: never let it stop the overlay
            log.debug("mini-turbo meter", exc_info=True)
        self.root.after(delay, self._mt_tick)

    def _mt_draw(self, mt) -> None:
        c = self.canvas
        if mt is None or not mt.drifting:
            if self._mt_shown is not None:
                c.itemconfigure("mt", state="hidden")
                self._mt_shown = None
            return
        x0, y0, x1, y1 = self._mt_box
        width = max(1, x1 - x0)
        # Steps, not pixels: every repaint of a topmost window costs the game a frame's worth of
        # compositing on Windows, so the bar moves in MT_STEPS jumps per colour (about 10 a second
        # at most) and changes colour the moment a mini-turbo is ready.
        step = int((mt.blue if mt.state == 1 else mt.orange) * MT_STEPS)
        key = (mt.state, step, mt.bike)
        if key == self._mt_shown:
            return
        self._mt_shown = key
        blue_part = mt.blue if mt.state != 1 else step / MT_STEPS
        orange_part = mt.orange if mt.state != 2 else step / MT_STEPS
        blue_w = width if mt.bike else round(width * MT_SPLIT)
        bx = x0 + round(blue_part * blue_w)
        dim = 0.55   # charging: a softer colour; ready: full strength
        blue = MT_BLUE if mt.ready else _mix(MT_BLUE, self.C.PLATE, dim)
        orange = MT_ORANGE if mt.ready == "orange" else _mix(MT_ORANGE, self.C.PLATE, dim)
        c.coords("mttrack", x0, y0, x1, y1)
        c.coords("mtblue", x0, y0, max(x0 + 1, bx), y1)
        c.itemconfigure("mtblue", fill=blue)
        c.itemconfigure("mttrack", state="normal")
        c.itemconfigure("mtblue", state="normal" if blue_part > 0 else "hidden")
        if mt.bike:
            c.itemconfigure("mtorange", state="hidden")
            c.itemconfigure("mttick", state="hidden")
        else:
            sx = x0 + blue_w
            c.coords("mtorange", sx, y0, sx + round(orange_part * (width - blue_w)), y1)
            c.itemconfigure("mtorange", fill=orange, state="normal" if orange_part > 0 else "hidden")
            c.coords("mttick", sx, y0 - self.u(1), sx + max(1, self.u(1)), y1 + self.u(1))
            c.itemconfigure("mttick", fill=self.C.INK_2, state="normal")
        c.tag_raise("mt")

    def tick(self) -> None:
        v = self.session.poll()
        self.follow_game()
        self.update(v)
        # Poll fast only while a race is running; menus and loading screens are slow.
        self.root.after(self.interval if v.live else 500, self.tick)

    def run(self) -> None:
        self.tick()
        self.root.mainloop()


# Mini-turbo spark colours, as the game shows them; a kart's bar is blue for its first 270 units
# of charge and orange for the next 300 (game.MT_MAX, game.SMT_MAX), so the split sits at 47%.
MT_BLUE, MT_ORANGE = "#3FA4FF", "#FF8A1E"
MT_SPLIT = 270 / (270 + 300)
MT_STEPS = 12   # repaints per colour while it charges


class Colors:
    """The palette the overlay draws with (overlaycfg.resolve's "palette"). The two dimmer inks
    are mixed from ink and plate, so a theme only names seven colours."""
    def __init__(self, p: dict):
        self.PLATE, self.LINE, self.INK = p["plate"], p["line"], p["ink"]
        self.GOOD, self.TIGHT, self.BAD, self.GOLD = p["good"], p["tight"], p["bad"], p["gold"]
        if (self.INK, self.PLATE) == (style.INK, style.PLATE):  # Delta's own greys
            self.INK_2, self.INK_3, self.BG = style.INK_2, style.INK_3, style.BG
        else:
            self.INK_2, self.INK_3 = _mix(self.INK, self.PLATE, 0.66), _mix(self.INK, self.PLATE, 0.4)
            self.BG = _mix("#000000", self.PLATE, 0.3)
        self.state = {GOOD: self.GOOD, TIGHT: self.TIGHT, BAD: self.BAD, GOLD: self.GOLD}


def _mix(a: str, b: str, f: float) -> str:
    """f of colour a over colour b."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * f + y * (1 - f)):02X}" for x, y in zip(ca, cb))


def _split_star(text: str) -> tuple[str, bool]:
    return (text[:-1], True) if text.endswith("★") else (text, False)


def _star_points(cx: float, cy: float, r: float, inner: float = 0.45) -> list[float]:
    import math
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * inner
        pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
    return pts


def _family(have, wanted: tuple[str, ...]) -> str:
    have = set(have)
    return next((f for f in wanted if f in have), wanted[-1])


def run(session: Session, managed: bool = False) -> None:
    Overlay(session, managed).run()
