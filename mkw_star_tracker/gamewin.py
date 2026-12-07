"""Where Dolphin's game window is: its rectangle on the desktop, whether it's
fullscreen, and which virtual desktop it's on. The overlay uses this to sit on
the same monitor and desktop as the game.

Backends, cheapest first: Hyprland (its IPC socket), sway (swaymsg), any X11
desktop (Xlib through ctypes), Windows (user32). Anything else returns None and
the overlay falls back to the top of the screen. Called about once a second
while you race, never from a hot path.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from dataclasses import dataclass, field

GAME_HINTS = ("Mario Kart", "RMC")  # Dolphin puts the game's name and ID in the render window's title


@dataclass(frozen=True)
class GameWindow:
    x: int
    y: int
    w: int
    h: int
    fullscreen: bool = False
    desktop: str | None = None   # virtual desktop / workspace, where the system has per-desktop windows
    showing: bool = True         # that desktop is on screen right now
    handle: int = field(default=0, compare=False)  # Windows: the window's HWND

    @property
    def rect(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.w, self.h


def _pick(cands: list[tuple[str, GameWindow]]) -> GameWindow | None:
    """The render window: one whose title names the game, else the biggest."""
    global last_titles
    last_titles = [c[0] for c in cands]
    if not cands:
        return None
    titled = [c for c in cands if any(h in c[0] for h in GAME_HINTS)]
    return max(titled or cands, key=lambda c: c[1].w * c[1].h)[1]


# ---------- Hyprland ----------
def _hypr(cmd: str) -> object:
    sig = os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    path = os.path.join(base, "hypr", sig, ".socket.sock")
    if not os.path.exists(path):
        path = os.path.join("/tmp", "hypr", sig, ".socket.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        s.connect(path)
        s.sendall(f"j/{cmd}".encode())
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    return json.loads(data)


def _hyprland(pid: int) -> GameWindow | None:
    clients, monitors = _hypr("clients"), _hypr("monitors")
    showing = set()
    for m in monitors:
        showing.add(m["activeWorkspace"]["id"])
        if m.get("specialWorkspace", {}).get("id"):
            showing.add(m["specialWorkspace"]["id"])
    cands = []
    for c in clients:
        if c.get("pid") != pid or not c.get("mapped", True) or c.get("hidden"):
            continue
        ws = c["workspace"]["id"]
        (x, y), (w, h) = c["at"], c["size"]
        cands.append((c.get("title", ""), GameWindow(x, y, w, h, bool(c.get("fullscreen")), str(ws), ws in showing)))
    return _pick(cands)


# ---------- sway ----------
def _sway(pid: int) -> GameWindow | None:
    def msg(t: str):
        return json.loads(subprocess.run(["swaymsg", "-r", "-t", t], capture_output=True, text=True,
                                         timeout=1).stdout)
    visible = {w["name"] for w in msg("get_workspaces") if w.get("visible")}
    cands = []

    def walk(node, ws):
        if node.get("type") == "workspace":
            ws = node.get("name")
        if node.get("pid") == pid and node.get("visible") is not False:
            r = node["rect"]
            cands.append((node.get("name") or "", GameWindow(r["x"], r["y"], r["width"], r["height"],
                                                             bool(node.get("fullscreen_mode")), ws, ws in visible)))
        for child in node.get("nodes", []) + node.get("floating_nodes", []):
            walk(child, ws)
    walk(msg("get_tree"), None)
    return _pick(cands)


# ---------- X11 (any window manager) ----------
class _X11:
    """Just enough Xlib: list the managed windows, read their pid, title and position."""

    def __init__(self) -> None:
        import ctypes
        import ctypes.util
        c = ctypes
        lib = c.util.find_library("X11")
        if not lib:
            raise OSError("libX11 not found")
        x = self.x = c.CDLL(lib)
        x.XOpenDisplay.restype = c.c_void_p
        x.XOpenDisplay.argtypes = [c.c_char_p]
        x.XDefaultRootWindow.restype = c.c_ulong
        x.XDefaultRootWindow.argtypes = [c.c_void_p]
        x.XInternAtom.restype = c.c_ulong
        x.XInternAtom.argtypes = [c.c_void_p, c.c_char_p, c.c_int]
        x.XGetWindowProperty.argtypes = [c.c_void_p, c.c_ulong, c.c_ulong, c.c_long, c.c_long, c.c_int, c.c_ulong,
                                         c.POINTER(c.c_ulong), c.POINTER(c.c_int), c.POINTER(c.c_ulong),
                                         c.POINTER(c.c_ulong), c.POINTER(c.c_void_p)]
        x.XFree.argtypes = [c.c_void_p]
        x.XTranslateCoordinates.argtypes = [c.c_void_p, c.c_ulong, c.c_ulong, c.c_int, c.c_int,
                                            c.POINTER(c.c_int), c.POINTER(c.c_int), c.POINTER(c.c_ulong)]
        x.XGetGeometry.argtypes = [c.c_void_p, c.c_ulong, c.POINTER(c.c_ulong), c.POINTER(c.c_int),
                                   c.POINTER(c.c_int), c.POINTER(c.c_uint), c.POINTER(c.c_uint),
                                   c.POINTER(c.c_uint), c.POINTER(c.c_uint)]
        x.XSetErrorHandler.argtypes = [c.c_void_p]
        self._handler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)(lambda d, e: 0)  # ignore vanished windows
        x.XSetErrorHandler(c.cast(self._handler, c.c_void_p))
        self.d = x.XOpenDisplay(None)
        if not self.d:
            raise OSError("can't open the X display")
        self.root = x.XDefaultRootWindow(self.d)
        self.atom = {n: x.XInternAtom(self.d, n.encode(), 0) for n in
                     ("_NET_CLIENT_LIST", "_NET_WM_PID", "_NET_WM_NAME", "UTF8_STRING", "_NET_WM_STATE",
                      "_NET_WM_STATE_FULLSCREEN")}
        self.c = c

    def _prop(self, win: int, name: str, kind: int = 0) -> tuple[int, bytes]:
        c = self.c
        typ, fmt, n, after, data = c.c_ulong(), c.c_int(), c.c_ulong(), c.c_ulong(), c.c_void_p()
        if self.x.XGetWindowProperty(self.d, win, self.atom[name], 0, 1 << 16, 0, kind, c.byref(typ), c.byref(fmt),
                                     c.byref(n), c.byref(after), c.byref(data)) != 0 or not data.value:
            return 0, b""
        try:
            size = {8: 1, 16: c.sizeof(c.c_short), 32: c.sizeof(c.c_long)}.get(fmt.value, 1)
            return fmt.value, c.string_at(data.value, n.value * size)
        finally:
            self.x.XFree(data)

    def _longs(self, win: int, name: str) -> list[int]:
        import array
        fmt, raw = self._prop(win, name)
        if fmt != 32 or not raw:
            return []
        a = array.array("L" if self.c.sizeof(self.c.c_long) == 8 else "I")
        a.frombytes(raw[: len(raw) - len(raw) % a.itemsize])
        return list(a)

    def find(self, pid: int) -> GameWindow | None:
        c = self.c
        fs_atom = self.atom["_NET_WM_STATE_FULLSCREEN"]
        cands = []
        for win in self._longs(self.root, "_NET_CLIENT_LIST"):
            wpid = self._longs(win, "_NET_WM_PID")[:1]
            if wpid and wpid != [pid]:
                continue
            title = self._prop(win, "_NET_WM_NAME", self.atom["UTF8_STRING"])[1].decode("utf-8", "replace")
            if not wpid and not ("Dolphin" in title and "RMC" in title):  # no pid on it: only Dolphin's own title
                continue
            rw, gx, gy, w, h, bw, depth = (c.c_ulong(), c.c_int(), c.c_int(), c.c_uint(), c.c_uint(),
                                          c.c_uint(), c.c_uint())
            if not self.x.XGetGeometry(self.d, win, c.byref(rw), c.byref(gx), c.byref(gy), c.byref(w), c.byref(h),
                                       c.byref(bw), c.byref(depth)):
                continue
            x, y, child = c.c_int(), c.c_int(), c.c_ulong()
            self.x.XTranslateCoordinates(self.d, win, self.root, 0, 0, c.byref(x), c.byref(y), c.byref(child))
            fs = fs_atom in self._longs(win, "_NET_WM_STATE")
            # Override-redirect windows show on every X11 desktop, so the desktop doesn't matter here.
            cands.append((title, GameWindow(x.value, y.value, w.value, h.value, fs)))
        return _pick(cands)


_x11: _X11 | None = None
_x11_failed = False


def _xlib(pid: int) -> GameWindow | None:
    global _x11, _x11_failed
    if _x11_failed:
        return None
    if _x11 is None:
        try:
            _x11 = _X11()
        except OSError:
            _x11_failed = True
            return None
    return _x11.find(pid)


# ---------- Windows ----------
def _windows(pid: int) -> GameWindow | None:
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    cands = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid or not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
            return True
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        rc = wintypes.RECT()
        u.GetClientRect(hwnd, ctypes.byref(rc))
        pt = wintypes.POINT(0, 0)
        u.ClientToScreen(hwnd, ctypes.byref(pt))
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w > 0 and h > 0:
            mon = u.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST

            class MI(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
            mi = MI(cbSize=ctypes.sizeof(MI))
            fs = False
            if u.GetMonitorInfoW(mon, ctypes.byref(mi)):
                m = mi.rcMonitor
                fs = (pt.x, pt.y, w, h) == (m.left, m.top, m.right - m.left, m.bottom - m.top)
            cands.append((buf.value, GameWindow(pt.x, pt.y, w, h, fs, handle=hwnd or 0)))
        return True
    u.EnumWindows(each, 0)
    return _pick(cands)


last_titles: list[str] = []


def titles(pid: int | None) -> list[str]:
    """Titles of Dolphin's windows, e.g. 'Dolphin 2609 | JIT64 SC | OpenGL | HLE | Mario Kart Wii (RMCE01)'."""
    find(pid)
    return list(last_titles)


def find(pid: int | None) -> GameWindow | None:
    """The game's window, or None if it can't be found here."""
    if not pid:
        return None
    try:
        if sys.platform == "win32":
            return _windows(pid)
        if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return _hyprland(pid)
        if os.environ.get("SWAYSOCK"):
            return _sway(pid)
        if os.environ.get("DISPLAY") and sys.platform != "darwin":
            return _xlib(pid)
    except Exception:  # a window system hiccup must never break the overlay
        return None
    return None


def foreground() -> tuple[int, int]:
    """Windows: (window handle, process id) of the window that has the keyboard, or (0, 0)."""
    if sys.platform != "win32":
        return 0, 0
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return 0, 0
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd, pid.value
