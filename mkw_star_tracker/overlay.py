"""Floating HUD for the 3-star chase (Tkinter, stdlib), drawn on one canvas.

overlay mode (default): borderless override-redirect window. Window managers,
  including tiling ones (i3, bspwm, Hyprland/sway via XWayland), leave such
  windows unmanaged: never tiled, positioned by us, drawn on top.
managed mode: a normal window titled "mkw-star-tracker" for WM float/pin rules.

Design: read at a glance, out of the corner of your eye.
    +34 points to spare               ★ ★ ☆ ☆     <- margin, cup stars
    ━━━━━━━━━━━━━━━━━━━●━━━━━━━|━━━━━━━━━━━     <- slack track: you vs the limit
    On pace for 1:38.21, limit 1:40.37
    Walls −20   Off-road −30          Bonus +41
Star gold means 3 stars are alive; the panel dims when the cup is lost.
"""
from __future__ import annotations

import json
import logging
import math
import os
import subprocess
import sys
import time

from . import aa, config, gamewin, scheme
from .view import BEHIND, DONE, OK, WAITING, WARN, Session, View

APP_ID = "mkw-star-tracker"
HYPRLAND = bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
# Windows composites a see-through always-on-top window over the game on every repaint, and
# frequent repaints there make the game stutter. So on Windows: no slides, no breathing star,
# and the slider moves in 0.1 s steps: a few repaints a second instead of ~40.
LIGHT = sys.platform == "win32"
log = logging.getLogger(__name__)

# Tokens: Material 3 Expressive, in Mornye's tonal greens (mornye.com).
# Star gold is the one added role, for stars and trophies.
BG = "#11140F"           # window background
SURFACE = "#1D211A"      # surface container: cards, the overlay
HIGH = "#282B24"         # surface container high
EDGE = "#43483E"         # outline variant
TRACK = "#3E4A35"        # secondary container: inactive track, tonal chips
INK = "#E1E4D9"          # on surface
INK_2 = "#C3C8BB"        # on surface variant
INK_3 = "#8D9286"        # outline
PRIMARY = "#A9D291"
PILL = "#C5EFAB"         # filled primary pill
ON_PRIMARY = "#173807"
PRIMARY_CONT = "#2D4F1C"
ON_SEC = "#D8E7CB"
TERT_CONT = "#1E4E4F"
ON_TERT = "#BBEBEC"
ERR_CONT = "#93000A"
ON_ERR = "#FFDAD6"
GOLD = "#F2D46D"         # stars
ORANGE = "#F2C46D"       # tight
ROSE = "#FFB4AB"         # short (M3 error)
KEY = "#ff00fe"  # transparent colour key (Windows) for rounded corners

STATUS_COLOR = {OK: PRIMARY, DONE: ON_PRIMARY, WARN: ORANGE, BEHIND: ROSE, WAITING: INK_3}


def set_palette(theme: "scheme.Theme") -> None:
    """Point the colour tokens at a Material You theme (desktop wallpaper scheme).
    Drawing code reads these module-level names at draw time, so a new theme
    takes effect on the next redraw."""
    global BG, SURFACE, HIGH, EDGE, TRACK, INK, INK_2, INK_3, PRIMARY, PILL, ON_PRIMARY, PRIMARY_CONT
    global ON_SEC, TERT_CONT, ON_TERT, ERR_CONT, ON_ERR, GOLD, ORANGE, ROSE, STATUS_COLOR
    r = theme.roles
    BG, SURFACE, HIGH = r["surface"], r["surfaceContainer"], r["surfaceContainerHigh"]
    EDGE, TRACK = r["outlineVariant"], r["secondaryContainer"]
    INK, INK_2, INK_3 = r["onSurface"], r["onSurfaceVariant"], r["outline"]
    PRIMARY = r["pace"]                       # "on pace" green, harmonized to the scheme
    PILL, ON_PRIMARY, PRIMARY_CONT = r["primary"], r["onPrimary"], r["primaryContainer"]
    ON_SEC = r["onSecondaryContainer"]
    TERT_CONT, ON_TERT = r["tertiaryContainer"], r["onTertiaryContainer"]
    ERR_CONT, ON_ERR = r["errorContainer"], r["onErrorContainer"]
    GOLD, ORANGE, ROSE = r["star"], r["tight"], r["error"]
    STATUS_COLOR = {OK: PRIMARY, DONE: ON_PRIMARY, WARN: ORANGE, BEHIND: ROSE, WAITING: INK_3}

SANS = ("Google Sans Flex", "Google Sans", "Figtree", "Inter", "Adwaita Sans", "Segoe UI Variable Text",
        "Segoe UI", "SF Pro Text", ".AppleSystemUIFont", "Helvetica Neue", "Noto Sans", "Cantarell",
        "Ubuntu", "DejaVu Sans", "Helvetica")

BASE_W = 284          # panel width at scale 1.0
SLACK_RANGE = (-4.0, 8.0)  # seconds shown on the slack track (behind .. ahead)


def _import_tk():
    try:
        import tkinter as tk
        import tkinter.font as tkfont
        return tk, tkfont
    except ImportError:
        hint = {
            "linux": "Arch: sudo pacman -S tk   Debian/Ubuntu: sudo apt install python3-tk   "
                     "Fedora: sudo dnf install python3-tkinter",
            "darwin": "use the python.org installer or: brew install python-tk",
        }.get(sys.platform, "reinstall Python with the 'tcl/tk' option ticked")
        sys.exit(f"Tkinter is not available. Install it: {hint}\n"
                 "Or use the terminal view: python -m mkw_star_tracker --terminal")


def signed(n: int) -> str:
    return f"{n:+d}".replace("-", "−")  # real minus sign


def dpi_aware() -> None:
    """Windows: draw at the screen's real resolution instead of being bitmap-stretched
    (blurry at 125-150 % scaling), and make Tk's coordinates match the game window's
    (user32 reports physical pixels to a DPI-aware process). Must run before Tk starts."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()  # Windows 7/8: system aware
        except (AttributeError, OSError):
            pass


def open_root(class_name: str = APP_ID):
    """Create the Tk root, with a clear message when there's no display."""
    tk, _ = _import_tk()
    dpi_aware()
    try:
        return tk.Tk(className=class_name)
    except tk.TclError as e:
        msg = str(e)
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            msg += "\nTk needs X11. On Wayland make sure XWayland is running (DISPLAY is not set)."
        sys.exit(f"Cannot open a window: {msg}")


# ---------- never take focus from the game ----------
# Dolphin ignores the controller while its window isn't focused (unless "background input"
# is on), so an overlay that grabs focus when it appears at the start of a race costs you
# the start. On X11/XWayland a notification-type window isn't given focus (an untyped
# override-redirect one is, on Hyprland); on Windows, Tk's deiconify activates the window,
# so it is marked no-activate and the game is handed focus straight back.
def _win_hwnd(root) -> int:
    return int(root.wm_frame(), 16)


def _win_user32():
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    long_ptr = ctypes.c_ssize_t
    get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
    set_ = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
    get.restype, get.argtypes = long_ptr, [wintypes.HWND, ctypes.c_int]
    set_.restype, set_.argtypes = long_ptr, [wintypes.HWND, ctypes.c_int, long_ptr]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               ctypes.c_int, wintypes.UINT]
    u.GetForegroundWindow.restype = wintypes.HWND
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    return u, get, set_


def win_no_activate(root) -> None:
    """Clicking or showing the overlay never makes it the active window; no taskbar button."""
    GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = -20, 0x08000000, 0x00000080
    u, get, set_ = _win_user32()
    hwnd = _win_hwnd(root)
    style = get(hwnd, GWL_EXSTYLE)
    if style & (WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW) != WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW:
        set_(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def win_raise(root, force: bool = False) -> None:
    """Back on top of everything without activating (Tk's raise can activate). Restacking a
    window over a fullscreen game can make it hitch, so only when the overlay lost its
    always-on-top flag, unless forced (the game just went fullscreen or came back)."""
    GWL_EXSTYLE, WS_EX_TOPMOST = -20, 0x8
    HWND_TOPMOST, SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_NOOWNERZORDER = -1, 0x1, 0x2, 0x10, 0x200
    u, get, _ = _win_user32()
    hwnd = _win_hwnd(root)
    if not force and get(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST:
        return
    u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER)


def win_map_quietly(root) -> None:
    """deiconify, then give the foreground back to whoever had it (the game)."""
    u, _, _ = _win_user32()
    before = u.GetForegroundWindow()
    root.deiconify()
    root.update_idletasks()
    win_no_activate(root)
    if before and u.GetForegroundWindow() == _win_hwnd(root):
        u.SetForegroundWindow(before)


def anchor_on(game, x: int, y: int, w: int) -> list[float]:
    """Where the overlay sits on the game window, as fractions of it: its top-centre point.
    Fractions survive the game changing size (windowed <-> fullscreen, another monitor)."""
    return [round((x + w / 2 - game.x) / max(game.w, 1), 4), round((y - game.y) / max(game.h, 1), 4)]


def position(cfg: dict, game, w: int, h: int, pad: int, screen: tuple[int, int, int, int]) -> tuple[int, int]:
    """Top-left corner for a w x h overlay: where you dragged it on the game, else centred
    at the top of the game, else at the top of the screen."""
    anchor = cfg.get("anchor")
    if cfg.get("manual_pos") and game and anchor:
        x = game.x + anchor[0] * game.w - w / 2
        y = game.y + anchor[1] * game.h
        x = min(max(x, game.x), max(game.x + game.w - w, game.x))  # keep it on the game
        y = min(max(y, game.y), max(game.y + game.h - h, game.y))
        return round(x), round(y)
    if cfg.get("manual_pos") and (not game or not anchor):  # no game window, or not converted yet
        return int(cfg["x"]), int(cfg["y"])
    if game:
        return game.x + (game.w - w) // 2, game.y + pad
    mx, my, mw, _ = screen
    return mx + (mw - w) // 2, my + pad


def adopt_old_position(cfg: dict, game, w: int) -> bool:
    """Settings from before anchors: turn a dragged position into an anchor on the game.
    A position saved while no game window was known (rel_x unset) pinned the overlay to
    one spot of the screen for good; if that spot isn't on the game, follow the game again."""
    if not cfg.get("manual_pos") or cfg.get("anchor") or not game:
        return False
    if cfg.get("rel_x") is not None:
        x, y = game.x + int(cfg["rel_x"]), game.y + int(cfg["rel_y"])
    else:
        x, y = int(cfg["x"]), int(cfg["y"])
    if game.x <= x + w / 2 <= game.x + game.w and game.y <= y < game.y + game.h:
        cfg["anchor"] = anchor_on(game, x, y, w)
    else:
        cfg["manual_pos"] = False
    cfg["rel_x"] = cfg["rel_y"] = None
    return True


def _pick(families: set[str], wanted: tuple[str, ...]) -> str:
    return next((f for f in wanted if f in families), wanted[-1])


def star_points(cx: float, cy: float, r: float, inner: float = 0.45) -> list[float]:
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * inner
        pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
    return pts


class Overlay:
    def __init__(self, session: Session, managed: bool = False, interval_ms: int = 100,
                 master=None, cfg: dict | None = None, on_quit=None):
        """Standalone (master=None): owns the Tk root and its own update loop.
        Inside the app: a Toplevel of `master`; the app calls update(view)."""
        tk, tkfont = _import_tk()
        self.tk = tk
        self.session, self.managed, self.interval = session, managed, interval_ms
        self.cfg = cfg if cfg is not None else config.load()
        self.embedded = master is not None
        self.on_quit = on_quit
        self.visible = True
        if self.embedded:
            self.root = tk.Toplevel(master)
        else:
            self.root = open_root()
        root = self.root
        root.title(APP_ID)
        if not managed:
            root.overrideredirect(True)
            if sys.platform.startswith("linux"):
                try:
                    root.attributes("-type", "notification")  # see "never take focus from the game"
                except tk.TclError:
                    pass
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass

        # Rounded corners where the platform supports a transparent window background
        # (Hyprland and many compositors round the window themselves).
        try:
            set_palette(scheme.load_theme())
        except Exception:
            pass  # keep the built-in palette
        self.bg, self.round = SURFACE, False
        try:
            if sys.platform == "win32":
                root.attributes("-transparentcolor", KEY)
                self.bg, self.round = KEY, True
            elif sys.platform == "darwin":
                root.attributes("-transparent", True)
                self.bg, self.round = "systemTransparent", True
        except tk.TclError:
            pass
        root.configure(bg=self.bg)
        self._set_alpha()
        # Fonts are in points, so Tk already grows them with the screen's DPI; grow the
        # pixel measurements (padding, bars, stars) with them. Windows only: X11 servers
        # often report a made-up DPI, and there fonts and pixels already agree.
        self.dpi = 1.0
        if sys.platform == "win32":
            try:
                self.dpi = max(1.0, min(3.0, root.winfo_fpixels("1i") / 96))
            except tk.TclError:
                pass
        self._screen = self._screen_box()
        self._game = None          # gamewin.GameWindow: the overlay sits on the game's screen and desktop
        self._mapped_on = None     # the desktop the overlay was last shown on
        self._mapped = True        # on screen (a new window is, once Tk is idle)
        self._parked = False       # hidden because the game's desktop isn't on screen
        if self.cfg.get("manual_pos") and not self.cfg.get("anchor"):
            root.geometry(f"+{int(self.cfg['x'])}+{int(self.cfg['y'])}")

        sans = _pick(set(tkfont.families(root)), SANS)
        self.f_hero = tkfont.Font(root, family=sans, weight="bold")
        self.f_label = tkfont.Font(root, family=sans)
        self.f_body = tkfont.Font(root, family=sans)
        self.f_small = tkfont.Font(root, family=sans)
        self.f_small_b = tkfont.Font(root, family=sans, weight="bold")
        self._apply_scale()

        self.canvas = tk.Canvas(root, bg=self.bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self._keep_fonts_loaded()
        self.sprites = aa.Sprites(root) if aa.available() else None  # smooth stars and curves

        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="Show details", command=self.toggle_expanded)
        self.menu.add_command(label="Bigger", command=lambda: self.rescale(1.1))
        self.menu.add_command(label="Smaller", command=lambda: self.rescale(1 / 1.1))
        self.menu.add_command(label="More opaque", command=lambda: self.realpha(+0.08))
        self.menu.add_command(label="More see-through", command=lambda: self.realpha(-0.08))
        self.menu.add_command(label="Reset size and position", command=self.reset_layout)
        self.menu.add_separator()
        self.menu.add_command(label="Quit", command=self.quit)

        c = self.canvas
        self._drag = None
        self._resize = None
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
        self._last = None
        self._size = None
        self._view = View()
        self._next_lift = 0.0
        self._drag_from = (0, 0)
        self._slack_disp: float | None = None  # eased slider position (glides, never jumps)
        self._anim_job = None
        self._prev_cup = None
        self._breathe_star = None
        self._margin_disp: float | None = None
        self._prev_status = None
        self._redraws = 0          # repaints, for the log: a cheap check that the overlay stays light
        self._stats_at = time.monotonic()
        self._fg = None            # Windows: who had the keyboard at the last check
        self._force_raise = True   # Windows: restack at the next raise even if still topmost
        self.root.after(80, self._breathe)

    def _keep_fonts_loaded(self) -> None:
        """Tk unloads a font when its last canvas item is deleted, and loading it
        again costs 2-4 ms (a fontconfig lookup). Each redraw deletes the items,
        so one hidden item per font keeps them all loaded: redraws go from ~16 ms
        to well under 1 ms."""
        for f in (self.f_hero, self.f_label, self.f_body, self.f_small, self.f_small_b):
            self.canvas.create_text(-500, -500, text="0+−", font=f, tags="keep")

    # ---------- settings ----------
    @property
    def s(self) -> float:
        return self.cfg["scale"]

    def u(self, n: float) -> int:
        return round(n * self.s * self.dpi)

    def _set_alpha(self) -> None:
        try:
            self.root.attributes("-alpha", max(0.3, min(1.0, self.cfg["alpha"])))
        except self.tk.TclError:
            pass

    def _apply_scale(self) -> None:
        for f, size in ((self.f_hero, 24), (self.f_label, 10), (self.f_body, 10),
                        (self.f_small, 9), (self.f_small_b, 9)):
            f.configure(size=max(6, round(size * self.s)))

    def set_scale(self, scale: float, save: bool = True) -> None:
        scale = max(0.6, min(2.5, scale))
        if abs(scale - self.cfg["scale"]) < 0.005:
            return
        self.cfg["scale"] = scale
        self._apply_scale()
        self._last = None
        self.draw(self._view)
        if save:
            config.save(self.cfg)

    def rescale(self, f: float) -> None:
        self.set_scale(self.cfg["scale"] * f)

    def realpha(self, d: float) -> None:
        self.cfg["alpha"] = max(0.3, min(1.0, self.cfg["alpha"] + d))
        self._set_alpha()
        config.save(self.cfg)

    def toggle_expanded(self) -> None:
        self.cfg["expanded"] = not self.cfg["expanded"]
        self.menu.entryconfigure(0, label="Hide details" if self.cfg["expanded"] else "Show details")
        self._last = None
        config.save(self.cfg)

    def reset_layout(self) -> None:
        for k in ("x", "y", "scale", "manual_pos", "rel_x", "rel_y", "anchor"):
            self.cfg[k] = config.DEFAULTS[k]
        self._apply_scale()
        self._last = self._size = None
        self.draw(self._view)
        config.save(self.cfg)

    # ---------- mouse: move, resize, hover ----------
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
            w = self._size[0] if self._size else self.root.winfo_width()
            self.cfg["anchor"] = anchor_on(g, self.cfg["x"], self.cfg["y"], w) if g else None
            self.cfg["rel_x"] = self.cfg["rel_y"] = None
        self._drag = self._resize = None
        config.save(self.cfg)

    def _hover_motion(self, e) -> None:
        self.canvas.configure(cursor=self._resize_cursor if self._in_grip(e.x, e.y) else "fleur")

    def _set_hover(self, on: bool) -> None:
        if self._resize:
            return
        self._hover = on
        self._last = None
        self.draw(self._view)

    def _wm_resized(self, e) -> None:
        # managed mode: follow a size the window manager gave us
        if e.widget is self.root and self._size and abs(e.width - self._size[0]) > 6:
            self.set_scale(self.cfg["scale"] * e.width / self._size[0])

    def _popup(self, e) -> None:
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def quit(self) -> None:
        config.save(self.cfg)
        if self.on_quit:
            self.on_quit()
        else:
            self.root.destroy()

    def follow(self, game) -> None:
        """Sit on the game: same screen, same desktop. `game` is a gamewin.GameWindow, or None
        if the game window can't be found (then: the top of the screen, as before)."""
        prev = self._game
        self._game = game
        if game and self._size and adopt_old_position(self.cfg, game, self._size[0]):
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
            self._fade(0)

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
                self._fade(0)
            return
        w, h = self._size
        x, y = position(self.cfg, self._game, w, h, self.u(10), self._screen)
        d = 8 if step == 0 else 0
        self.root.geometry(f"{w}x{h}+{x + d}+{y + d}")
        if step == 0:
            self.root.after(120, self._nudge, 1)
        else:
            self._fade(0)

    def _place(self, w: int, h: int) -> None:
        """Size, and position unless the window manager does that (--managed)."""
        if self.managed:
            self.root.geometry(f"{int(w)}x{int(h)}")
            return
        x, y = position(self.cfg, self._game, w, h, self.u(10), self._screen)
        self.root.geometry(f"{int(w)}x{int(h)}+{int(x)}+{int(y)}")

    def show(self) -> None:
        if not self.visible:
            self.visible = True
            if not self._parked:
                self._map()

    def _fade(self, step: int, steps: int = 7) -> None:
        """Fade in over ~200 ms (a few alpha changes, no redraws)."""
        target = max(0.3, min(1.0, self.cfg["alpha"]))
        try:
            self.root.attributes("-alpha", target * (step / steps) ** 0.6)
        except self.tk.TclError:
            return
        if step < steps and self.visible:
            self.root.after(28, lambda: self._fade(step + 1, steps))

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
    def _panel(self, w: int, h: int, outline: str, fill: str = SURFACE) -> None:
        c, r = self.canvas, (self.u(22) if self.round else 0)
        if r:
            pts = [r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h, r, h, 0, h, 0, h - r, 0, r, 0, 0]
            c.create_polygon(pts, smooth=True, fill=fill, outline=outline, tags="panel")
        else:
            c.create_rectangle(0, 0, w - 1, h - 1, fill=fill, outline=fill, tags="panel")
        c.tag_lower("panel")

    def _star_item(self, cx, cy, r, fill="", outline="", width=0.0, tags=()):
        """A star: an anti-aliased sprite when Pillow is there, else a polygon."""
        if self.sprites:
            return self.canvas.create_image(cx, cy, image=self.sprites.star(r, fill, outline, width), tags=tags)
        return self.canvas.create_polygon(star_points(cx, cy, r), fill=fill, outline=outline,
                                          width=max(1, width) if outline else 1, tags=tags)

    def _set_star_size(self, item, cx, cy, r, fill, outline, width) -> None:
        if self.sprites:
            self.canvas.itemconfigure(item, image=self.sprites.star(r, fill, outline, width))
        else:
            self.canvas.coords(item, *star_points(cx, cy, r))

    def _round_rect(self, x0, y0, x1, y1, r, fill, outline="", **kw):
        if self.sprites and not outline:
            items = aa.rounded_rect(self.canvas, self.sprites, x0, y0, x1, y1, r, fill, tags=kw.get("tags", ()))
            return items[0]
        r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
               x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.canvas.create_polygon(pts, smooth=True, fill=fill, outline=outline, **kw)

    def _chip(self, x, y, text, fg, bg, right=False):
        """M3 assist chip: 8 px corners, tonal fill. Returns its right (or left) edge."""
        u = self.u
        t = self._text(0, 0, text, self.f_small_b, fg)
        tw = self.f_small_b.measure(text)
        lh = self.f_small_b.metrics("linespace")
        padx, pady = u(9), u(4)
        x0 = x - tw - 2 * padx if right else x
        self.canvas.coords(t, x0 + padx, y + pady)
        self._round_rect(x0, y, x0 + tw + 2 * padx, y + lh + 2 * pady, u(8), bg)
        self.canvas.tag_raise(t)
        return (x0 if right else x0 + tw + 2 * padx), y + lh + 2 * pady

    def _text(self, x, y, t, font, fill, anchor="nw", width=0):
        return self.canvas.create_text(x, y, text=t, font=font, fill=fill, anchor=anchor, width=width)

    def _stars(self, right: float, cy: float, v: View) -> None:
        r, gap = self.u(8), self.u(3)
        self._breathe_star = None
        pops = []
        for i, (state, score) in enumerate(v.cup):
            cx = right - r - (3 - i) * (2 * r + gap)
            done = v.status == DONE
            tag = f"ostar{i}"
            if state == "ok":
                style = (ON_PRIMARY if done else GOLD, "", 0.0)
            elif state == "fail":
                style = ("", ROSE, max(1.0, self.u(1.2)))
            elif state == "current":
                style = ("", ROSE if v.status == BEHIND else GOLD, max(1.0, self.u(1.6)))
            else:  # pending / unknown
                style = (TRACK, INK_3 if state == "unknown" else "", 1.0 if state == "unknown" else 0.0)
            item = self._star_item(cx, cy, r, *style, tags=(tag,))
            if state == "current":
                self._breathe_star = (item, cx, cy, r, style)
            prev = self._prev_cup[i][0] if self._prev_cup else None
            if state in ("ok", "fail") and prev not in (None, state):
                pops.append((item, cx, cy, r, style))
        self._prev_cup = tuple(v.cup)
        if pops:  # a race result just landed: pop its star
            self._pop(pops)

    def _pop(self, stars, step: int = 0) -> None:
        """Scale a star in from 30% with a small overshoot, ~250 ms."""
        seq = (0.3, 0.62, 0.9, 1.1, 1.16, 1.05, 1.0)
        for item, cx, cy, r, style in stars:
            try:
                self._set_star_size(item, cx, cy, r * seq[step], *style)
            except self.tk.TclError:
                return  # redrawn meanwhile
        if step + 1 < len(seq):
            self.root.after(36, lambda: self._pop(stars, step + 1))

    def _breathe(self) -> None:
        """The current race's star breathes (scale 0.86-1.0, ~1.8 s). Moves one
        polygon's points, no redraw, ~12 fps: costs next to nothing."""
        if LIGHT:
            return  # a still star: no repaints between updates
        if self.visible and self._breathe_star:
            item, cx, cy, r, style = self._breathe_star
            k = 0.93 + 0.07 * math.cos(time.monotonic() * 2 * math.pi / 1.8)
            try:
                self._set_star_size(item, cx, cy, r * k, *style)
            except self.tk.TclError:
                pass
        self.root.after(80, self._breathe)

    def _bar(self, xa: float, xb: float, y: float, h: float, color: str) -> None:
        """A rounded track segment from xa to xb, h thick, centred on y."""
        if xb - xa <= 0.5:
            return
        if self.sprites:
            aa.pill_line(self.canvas, self.sprites, xa, y, xb, y, h, color)
            return
        if xb - xa < h:
            self.canvas.create_oval(xa, y - h / 2, xb, y + h / 2, fill=color, outline="")
        else:
            self.canvas.create_line(xa + h / 2, y, xb - h / 2, y, fill=color, width=h, capstyle="round")

    def _slack_track(self, x0: float, x1: float, y: float, v: View) -> float:
        """M3 Expressive slider: a thick track, a slim handle where your pace
        finishes, a stop dot + flag at the limit. Left is faster."""
        c, u = self.canvas, self.u
        h, gap = u(14), u(5)
        lo, hi = SLACK_RANGE
        pos = lambda sl: x0 + (hi - max(lo, min(hi, sl))) / (hi - lo) * (x1 - x0)  # noqa: E731
        tick, dot = pos(0.0), pos(self._slack_disp if self._slack_disp is not None else v.slack_s)
        y += u(12)  # room for the flag above the track
        color = STATUS_COLOR.get(v.status, PRIMARY)
        a, b = min(tick, dot), max(tick, dot)
        self._bar(x0, a - gap, y, h, TRACK)
        if dot < tick:  # ahead: the margin between your pace and the limit
            self._bar(dot + gap, tick, y, h, color)
            self._bar(tick + gap / 2, x1, y, h, TRACK)
        else:           # behind: the overrun past the limit
            self._bar(tick, dot - gap, y, h, color)
            self._bar(dot + gap, x1, y, h, TRACK)
        # stop indicator at the limit, and a small flag above it
        sr = u(2)
        if self.sprites:
            c.create_image(tick, y, image=self.sprites.circle(2 * sr, ON_PRIMARY if dot < tick else INK))
        else:
            c.create_oval(tick - sr, y - sr, tick + sr, y + sr, fill=ON_PRIMARY if dot < tick else INK, outline="")
        top = y - h / 2 - u(3)
        c.create_line(tick, top, tick, top - u(11), fill=INK_2, width=max(1, u(1.6)), capstyle="round")
        c.create_polygon(tick, top - u(11), tick + u(8), top - u(8.5), tick, top - u(6), fill=INK_2, outline="")
        # the handle
        if self.sprites:
            aa.pill_line(c, self.sprites, dot, y - u(13), dot, y + u(13), max(2, u(4)), INK)
        else:
            c.create_line(dot, y - u(13), dot, y + u(13), fill=INK, width=max(2, u(4)), capstyle="round")
        return y + u(14)

    def _ease_slack(self, target: float | None) -> None:
        """Move the displayed slider position 35% of the way per frame; keep
        animating at ~30 fps only until it arrives."""
        if target is None:
            self._slack_disp = None
            return
        if LIGHT or self._slack_disp is None or abs(target - self._slack_disp) > 6:
            self._slack_disp = target          # first frame or a big jump: no slide
        else:
            self._slack_disp += (target - self._slack_disp) * 0.35
            if abs(target - self._slack_disp) < 0.02:
                self._slack_disp = target
        if self._slack_disp != target and self._anim_job is None and self.visible:
            self._anim_job = self.root.after(33, self._anim_frame)

    def _ease_margin(self, target) -> None:
        """The big number counts toward its new value (~200 ms) instead of jumping."""
        if target is None:
            self._margin_disp = None
            return
        if LIGHT or self._margin_disp is None or abs(target - self._margin_disp) > 400:
            self._margin_disp = float(target)
        else:
            self._margin_disp += (target - self._margin_disp) * 0.4
            if abs(target - self._margin_disp) < 0.5:
                self._margin_disp = float(target)
        if self._margin_disp != target and self._anim_job is None and self.visible:
            self._anim_job = self.root.after(33, self._anim_frame)

    def _burst(self) -> None:
        """A cup finished with 3 stars: ~1 s of stars flying out of the card."""
        import random
        if not self.visible or not self._size:
            return
        w, h = self._size
        cx, cy = w * 0.5, h * 0.45
        parts = []
        for i in range(14):
            ang = random.uniform(0, 2 * math.pi)
            speed = random.uniform(2.5, 6.0) * self.s
            parts.append([cx, cy, math.cos(ang) * speed, math.sin(ang) * speed - 1.5,
                          random.uniform(4, 8) * self.s, None])

        def step(frame=0):
            for p in parts:
                if p[5] is not None:
                    self.canvas.delete(p[5])
                if frame < 30:
                    p[0] += p[2]
                    p[1] += p[3]
                    p[3] += 0.25 * self.s          # a little gravity
                    r = p[4] * (1 - frame / 34)
                    p[5] = self._star_item(p[0], p[1], max(1.0, r), GOLD)
            if frame < 30 and self.visible:
                self.root.after(33, lambda: step(frame + 1))
        step()

    def apply_theme(self, theme) -> None:
        """Re-colour live when the desktop scheme changes."""
        set_palette(theme)
        if not self.round:
            self.bg = SURFACE
            try:
                self.root.configure(bg=self.bg)
                self.canvas.configure(bg=self.bg)
            except self.tk.TclError:
                pass
        self._last = None
        self.draw(self._view)

    def _anim_frame(self) -> None:
        self._anim_job = None
        if self.visible:
            self.draw(self._view)

    def draw(self, v: View) -> None:
        self._view = v
        self._ease_slack(v.slack_s)
        self._ease_margin(v.margin)
        if v.status == DONE and self._prev_status not in (None, DONE):
            self.root.after(120, self._burst)
        self._prev_status = v.status
        shown = v if self.cfg["expanded"] else (v.headline, v.headline_label, v.sub, v.rank_line,
                                                  v.losses, v.bonus_total, v.cup, v.status,
                                                  None if self._slack_disp is None
                                                  else round(self._slack_disp, 1 if LIGHT else 2),
                                                  None if self._margin_disp is None else round(self._margin_disp),
                                                  bool(v.header))
        key = (repr(shown), self.cfg["expanded"], self.s, self._hover)
        if key == self._last:
            return
        self._last = key
        self._redraws += 1
        c, u = self.canvas, self.u
        # Delete everything except the font keep-alives (see _keep_fonts_loaded).
        c.addtag_all("old")
        c.dtag("keep", "old")
        c.delete("old")
        px, py = u(16), u(14)

        if not v.header:  # idle: a small quiet pill
            cy = py + u(6)
            self._star_item(px + u(6), cy, u(6), "", INK_3, max(1.0, u(1.2)))
            tb = c.bbox(self._text(px + u(18), cy, v.sub or "Waiting", self.f_body, INK_2, "w"))
            w, h = tb[2] + px, cy + u(6) + py
            if self.cfg["expanded"] and v.details:
                tb = c.bbox(self._text(px, h - u(4), "\n".join(v.details), self.f_small, INK_3,
                                       width=u(BASE_W) - 2 * px))
                w, h = max(w, tb[2] + px), tb[3] + py
            self._finish(w, h, SURFACE)
            return

        w = u(BASE_W)
        lost = False  # the score always shows; the rank line says what's at stake
        done = v.status == DONE   # cup complete: the whole card turns into the primary pill
        accent = STATUS_COLOR.get(v.status, PRIMARY)
        hero_fill = accent
        ink2 = PRIMARY_CONT if done else INK_2

        # Row 1: hero value + caption, cup stars on the right.
        head = v.headline
        if v.margin is not None and self._margin_disp is not None:
            m = round(self._margin_disp)
            head = f"{m:+d}"
        hero = self._text(px, py - u(3), head, self.f_hero, hero_fill)
        hb = c.bbox(hero)
        stars_left = w - px - 4 * self.u(16) - 3 * self.u(3)
        self._stars(w - px, hb[1] + (hb[3] - hb[1]) / 2, v)
        y = hb[3] + u(6)
        if v.headline_label:
            cap_w = self.f_label.measure(v.headline_label)
            if hb[2] + u(6) + cap_w <= stars_left - u(8):
                self._text(hb[2] + u(6), hb[3] - u(7), v.headline_label, self.f_label, ink2, "sw")
            else:  # no room beside the number: put the caption under it
                y = c.bbox(self._text(px, hb[3] - u(4), v.headline_label, self.f_label, ink2))[3] + u(6)

        # Row 2: slack track (only once there's a pace to project).
        if v.slack_s is not None and not lost:
            y = self._slack_track(px + u(2), w - px - u(2), y + u(4), v) + u(4)

        # Row 3: one plain sentence.
        if v.sub:
            sb = c.bbox(self._text(px, y, v.sub, self.f_body, ink2, width=w - 2 * px))
            y = sb[3] + u(8)

        # Row 4: what has cost you points, and the bonus total.
        if v.losses or v.bonus_total:
            gap = u(5)
            chip_w = lambda t: self.f_small_b.measure(t) + 2 * u(9)  # noqa: E731
            row_h = self.f_small_b.metrics("linespace") + 2 * u(4)
            lx, bottom = px, y
            for name, pts in v.losses:
                label = f"{name} {signed(pts)}"
                if lx > px and lx + chip_w(label) > w - px:   # wrap to a new row
                    lx, y = px, y + row_h + gap
                lx, bottom = self._chip(lx, y, label, ON_ERR, ERR_CONT)
                lx += gap
            if v.bonus_total:
                label = f"Bonus {signed(v.bonus_total)}"
                if lx > px and lx + chip_w(label) > w - px:
                    y += row_h + gap
                _, bottom = self._chip(w - px, y, label,
                                       PILL if done else ON_SEC, PRIMARY_CONT if done else TRACK, right=True)
            y = bottom + u(4)

        # When 3 stars is no longer the outcome: why, and the best rank still possible.
        if v.rank_line:
            y += u(4)
            sy = y + self.f_small.metrics("linespace") / 2
            self._star_item(px + u(5), sy, u(5), "", ROSE, max(1.0, u(1.1)))
            y = c.bbox(self._text(px + u(15), y, v.rank_line, self.f_small, ink2,
                                  width=w - 2 * px - u(15)))[3] + u(2)

        # Details (double-click): where you are and the raw numbers.
        if self.cfg["expanded"]:
            y += u(8)
            c.create_line(px, y, w - px, y, fill=EDGE)
            y += u(8)
            head = f"{v.header}\n{v.course}" + (f"\n{v.cup_line}" if v.cup_line else "")
            y = c.bbox(self._text(px, y, head, self.f_small, INK_2, width=w - 2 * px))[3] + u(6)
            if v.details:
                y = c.bbox(self._text(px, y, "\n".join(v.details), self.f_small, INK_3,
                                      width=w - 2 * px))[3]

        h = y + py - u(4)
        self._finish(w, h, EDGE, PILL if done else SURFACE)

    def _finish(self, w: int, h: int, outline: str, fill: str = SURFACE) -> None:
        c, u = self.canvas, self.u
        # An outline only where corners are ours to round; elsewhere the
        # compositor may clip it.
        self._panel(w, h, outline if self.round else fill, fill)
        # Resize grip, only while the pointer is over the HUD.
        g = u(14)
        self._grip_box = (w - g - u(4), h - g - u(4), w, h)
        if self._hover or self._resize:
            for i in range(3):
                d = u(4) + i * u(4)
                c.create_line(w - u(5) - d, h - u(5), w - u(5), h - u(5) - d, fill=INK_3, width=max(1, u(1.2)))
        c.configure(width=w, height=h)
        if (w, h) != self._size:  # override-redirect windows don't auto-resize everywhere
            self._size = (w, h)
            self._place(w, h)

    def update(self, v: View) -> None:
        """Draw a view; also re-assert topmost now and then."""
        if not self.visible or not self._mapped:
            return
        self.draw(v)
        now = time.monotonic()
        if not self.managed and now >= self._next_lift:
            # Some WMs drop topmost when another window goes fullscreen. Restacking
            # costs the compositor a little, so only every few seconds.
            if sys.platform == "win32":
                try:
                    win_raise(self.root, force=self._force_raise)
                    self._force_raise = False
                except Exception:
                    self.root.lift()
            else:
                self.root.lift()
            self._next_lift = now + 3.0

    def tick(self) -> None:
        v = self.session.poll()
        self.follow_game()
        self.update(v)
        # Poll fast only while a race is running; menus and loading screens are slow.
        self.root.after(self.interval if v.live else 500, self.tick)

    def run(self) -> None:
        self.tick()
        self.root.mainloop()


def run(session: Session, managed: bool = False) -> None:
    Overlay(session, managed).run()
