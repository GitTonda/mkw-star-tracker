"""Material You colour for Star Tracker.

Where the colours come from, first match wins:
  1. Caelestia (Material You shell for Hyprland): its wallpaper scheme in
     ~/.local/state/caelestia/scheme.json, followed live.
  2. The system accent colour (Windows registry, macOS, GNOME), turned into a
     full scheme by `generate`.
  3. A default seed.

`generate` is a compact Material 3 "tonal spot" approximation in OKLCH: tones
are mapped through CIE L* so tone 6 / 90 etc. land where Material expects, and
chroma is clipped to sRGB. Custom colours that carry meaning (on pace, tight,
star gold) are harmonized: rotated a little toward the primary hue so they sit
in any palette but keep their meaning.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_SEED = "#A9D291"

# ---------- colour maths (sRGB <-> OKLab/OKLCH) ----------


def _srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def hex_to_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def rgb_to_oklch(rgb) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_lin(c) for c in rgb)
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l_, m_, s_))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360


def oklch_to_rgb(L: float, C: float, H: float) -> tuple[float, float, float]:
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    r = 4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_
    g = -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_
    bl = -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_
    return tuple(_lin_to_srgb(v) for v in (r, g, bl))  # type: ignore[return-value]


def _in_gamut(rgb) -> bool:
    return all(-1e-4 <= c <= 1 + 1e-4 for c in rgb)


def tone(hue: float, chroma: float, t: float) -> str:
    """Colour at Material tone t (CIE L*, 0..100) with the given OKLCH hue/chroma,
    chroma reduced until it fits sRGB."""
    y = ((t + 16) / 116) ** 3 if t > 8 else t / 903.3
    L = y ** (1 / 3)
    c = chroma
    for _ in range(40):
        rgb = oklch_to_rgb(L, c, hue)
        if _in_gamut(rgb):
            return rgb_to_hex(rgb)
        c *= 0.9
    return rgb_to_hex(oklch_to_rgb(L, 0, hue))


def luminance(hex_color: str) -> float:
    r, g, b = (_srgb_to_lin(c) for c in hex_to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def harmonize(color: str, primary: str, max_deg: float = 15.0) -> tuple[float, float]:
    """Hue and chroma of `color` after rotating it toward `primary` (Material's harmonize)."""
    _, c1, h1 = rgb_to_oklch(hex_to_rgb(color))
    _, _, hp = rgb_to_oklch(hex_to_rgb(primary))
    diff = (hp - h1 + 540) % 360 - 180
    return (h1 + max(-max_deg, min(max_deg, diff * 0.5))) % 360, c1


# ---------- schemes ----------

DARK = {"accent": 80, "on": 20, "container": 30, "onContainer": 90}
LIGHT = {"accent": 40, "on": 100, "container": 90, "onContainer": 10}


def generate(seed: str = DEFAULT_SEED, mode: str = "dark") -> dict[str, str]:
    """A Material 3 tonal-spot scheme from one seed colour (role names as Caelestia)."""
    _, c, h = rgb_to_oklch(hex_to_rgb(seed))
    pal = {
        "primary": (h, max(0.085, min(c, 0.13))),
        "secondary": (h, 0.035),
        "tertiary": ((h + 60) % 360, 0.06),
        "error": (25.0, 0.15),
    }
    n_h, n_c, nv_c = h, 0.010, 0.018
    t = DARK if mode == "dark" else LIGHT
    roles: dict[str, str] = {}
    for name, (hue, chroma) in pal.items():
        cap = name[0].upper() + name[1:]
        roles[name] = tone(hue, chroma, t["accent"])
        roles[f"on{cap}"] = tone(hue, chroma, t["on"])
        roles[f"{name}Container"] = tone(hue, chroma, t["container"])
        roles[f"on{cap}Container"] = tone(hue, chroma, t["onContainer"])
    if mode == "dark":
        surf = {"background": 6, "surface": 6, "surfaceDim": 6, "surfaceBright": 24,
                "surfaceContainerLowest": 4, "surfaceContainerLow": 10, "surfaceContainer": 12,
                "surfaceContainerHigh": 17, "surfaceContainerHighest": 22, "onSurface": 90,
                "onBackground": 90, "inverseSurface": 90, "inverseOnSurface": 20}
        var = {"surfaceVariant": 30, "onSurfaceVariant": 80, "outline": 60, "outlineVariant": 30}
        roles["inversePrimary"] = tone(*pal["primary"], 40)
    else:
        surf = {"background": 98, "surface": 98, "surfaceDim": 87, "surfaceBright": 98,
                "surfaceContainerLowest": 100, "surfaceContainerLow": 96, "surfaceContainer": 94,
                "surfaceContainerHigh": 92, "surfaceContainerHighest": 90, "onSurface": 10,
                "onBackground": 10, "inverseSurface": 20, "inverseOnSurface": 95}
        var = {"surfaceVariant": 90, "onSurfaceVariant": 30, "outline": 50, "outlineVariant": 80}
        roles["inversePrimary"] = tone(*pal["primary"], 80)
    for k, tt in surf.items():
        roles[k] = tone(n_h, n_c, tt)
    for k, tt in var.items():
        roles[k] = tone(n_h, nv_c, tt)
    roles["surfaceTint"] = roles["primary"]
    roles["shadow"] = roles["scrim"] = "#000000"
    return roles


# Meaning-carrying colours, harmonized to the scheme: (name, source colour)
CUSTOM = (("pace", "#5FCB7E"), ("tight", "#E8B04A"), ("star", "#F2CC4A"))


def with_custom(roles: dict[str, str], mode: str) -> dict[str, str]:
    """Add pace / tight / star roles (+ on/container/onContainer), harmonized to primary."""
    out = dict(roles)
    t = DARK if mode == "dark" else LIGHT
    for name, src in CUSTOM:
        hue, chroma = harmonize(src, roles["primary"], 5 if name == "star" else 15)
        chroma = max(chroma, 0.12)
        cap = name[0].upper() + name[1:]
        out[name] = tone(hue, chroma, 82 if name == "star" and mode == "dark" else t["accent"])
        out[f"on{cap}"] = tone(hue, chroma, t["on"])
        out[f"{name}Container"] = tone(hue, chroma, t["container"])
        out[f"on{cap}Container"] = tone(hue, chroma, t["onContainer"])
    return out


@dataclass
class Theme:
    mode: str = "dark"
    source: str = "default"
    roles: dict = field(default_factory=dict)

    def __getitem__(self, k: str) -> str:
        return self.roles[k]


def _norm(roles: dict) -> dict[str, str]:
    return {k: (v if str(v).startswith("#") else "#" + str(v)).lower() for k, v in roles.items()
            if isinstance(v, str) and len(v.lstrip("#")) == 6}


# ---------- sources ----------

def caelestia_path() -> Path:
    state = Path((os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"))
    return state / "caelestia" / "scheme.json"


def from_caelestia(path: Path | None = None) -> Theme | None:
    p = path or caelestia_path()
    try:
        data = json.loads(p.read_text())
        roles = _norm(data.get("colours") or {})
    except (OSError, ValueError, AttributeError):
        return None
    if "primary" not in roles or "surface" not in roles:
        return None
    mode = data.get("mode", "dark") if data.get("mode") in ("dark", "light") else "dark"
    return Theme(mode, "caelestia", with_custom(roles, mode))


GNOME_ACCENTS = {"blue": "#3584e4", "teal": "#2190a4", "green": "#3a944a", "yellow": "#c88800",
                 "orange": "#ed5b00", "red": "#e62d42", "pink": "#d56199", "purple": "#9141ac",
                 "slate": "#6f8396"}
MAC_ACCENTS = {-1: "#8c8c8c", 0: "#ff5257", 1: "#f7821b", 2: "#ffc600", 3: "#62ba46", 4: "#007aff",
               5: "#a550a7", 6: "#f74f9e"}


def system_accent() -> str | None:
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
                v, _ = winreg.QueryValueEx(k, "AccentColor")  # 0xAABBGGRR
            return f"#{v & 0xFF:02x}{(v >> 8) & 0xFF:02x}{(v >> 16) & 0xFF:02x}"
        if sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "-g", "AppleAccentColor"], capture_output=True,
                                 text=True, timeout=2)
            return MAC_ACCENTS.get(int(out.stdout.strip()) if out.returncode == 0 else 4, MAC_ACCENTS[4])
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "accent-color"],
                             capture_output=True, text=True, timeout=2)
        return GNOME_ACCENTS.get(out.stdout.strip().strip("'")) if out.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError, ImportError):
        return None


def load_theme(mode: str = "dark") -> Theme:
    t = from_caelestia()
    if t:
        return t
    accent = system_accent()
    if accent:
        return Theme(mode, "system accent", with_custom(generate(accent, mode), mode))
    return Theme(mode, "default", with_custom(generate(DEFAULT_SEED, mode), mode))


class ThemeWatcher:
    """Reloads the theme when Caelestia's scheme changes (cheap mtime check);
    system accents are re-read every ~30 s."""

    def __init__(self) -> None:
        self.theme = load_theme()
        self._mtime = self._caelestia_mtime()
        self._checks = 0

    @staticmethod
    def _caelestia_mtime() -> float:
        try:
            return caelestia_path().stat().st_mtime
        except OSError:
            return 0.0

    def refresh(self) -> bool:
        """Call about every 2 s. True when the theme changed."""
        self._checks += 1
        m = self._caelestia_mtime()
        if m != self._mtime or (self.theme.source != "caelestia" and self._checks % 15 == 0):
            self._mtime = m
            new = load_theme()
            if new.roles != self.theme.roles:
                self.theme = new
                return True
        return False
