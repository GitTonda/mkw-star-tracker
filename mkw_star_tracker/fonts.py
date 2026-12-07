"""The app's own fonts (Barlow, Barlow Condensed; OFL, see fonts/OFL.txt), made visible
to this process only: nothing is installed. Call load() before Tk creates a font.

Windows: AddFontResourceExW(FR_PRIVATE). Linux and other fontconfig systems:
FcConfigAppFontAddFile on the current config, which Tk's Xft rendering uses.
If either fails, Tk falls back to the system fonts in style.SANS / style.COND."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

log = logging.getLogger(__name__)

DIR = Path(__file__).resolve().parent / "fonts"
FILES = ("BarlowCondensed-SemiBoldItalic.ttf", "BarlowCondensed-BoldItalic.ttf",
         "BarlowCondensed-ExtraBoldItalic.ttf", "Barlow-Regular.ttf", "Barlow-Medium.ttf")
_loaded: bool | None = None


def files() -> list[Path]:
    return [DIR / f for f in FILES if (DIR / f).is_file()]


def _windows(paths: list[Path]) -> int:
    import ctypes
    FR_PRIVATE = 0x10
    add = ctypes.windll.gdi32.AddFontResourceExW
    add.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
    return sum(1 for p in paths if add(str(p), FR_PRIVATE, None) > 0)


def _fontconfig(paths: list[Path]) -> int:
    import ctypes
    import ctypes.util
    name = ctypes.util.find_library("fontconfig")
    if not name:
        return 0
    fc = ctypes.CDLL(name)
    fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    fc.FcConfigAppFontAddFile.restype = ctypes.c_int
    return sum(1 for p in paths if fc.FcConfigAppFontAddFile(None, str(p).encode()))


def load() -> bool:
    """Make the bundled fonts available. True if all of them loaded. Safe to call twice."""
    global _loaded
    if _loaded is not None:
        return _loaded
    paths = files()
    try:
        n = _windows(paths) if sys.platform == "win32" else _fontconfig(paths)
    except (OSError, AttributeError) as e:
        log.info("bundled fonts not loaded (%s); using system fonts", e)
        n = 0
    _loaded = bool(paths) and n == len(FILES)
    if not _loaded:
        log.info("bundled fonts: %d of %d loaded; the rest use system fonts", n, len(FILES))
    return _loaded
