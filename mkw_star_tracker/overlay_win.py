"""The overlay's window, platform by platform: Tk setup, DPI, never taking focus from
the game (X11 window type, Windows no-activate), and where to put it on the game.
No drawing here (that's overlay.py)."""
from __future__ import annotations

import os
import sys

APP_ID = "mkw-star-tracker"
HYPRLAND = bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))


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
    from . import fonts
    fonts.load()  # before Tk makes any font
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
    place = (cfg.get("overlay") or {}).get("place", "top")
    bx, by, bw, bh = (game.x, game.y, game.w, game.h) if game else screen
    x = bx + pad if place == "top-left" else bx + bw - w - pad if place == "top-right" else bx + (bw - w) // 2
    y = by + bh - h - pad if place == "bottom" else by + pad
    return x, y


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
