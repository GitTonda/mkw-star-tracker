"""What you can change about the overlay: one flat set of options, checked before use.

Kept in config.json under "overlay" (only what differs from the defaults is kept meaningful:
anything missing falls back to DEFAULTS). Size and opacity stay where they always were
(cfg["scale"], cfg["alpha"]) and the dragged position too (manual_pos / anchor): the overlay's
mouse handling writes those. resolve() hands out all of it together. Pure: no Tk.
"""
from __future__ import annotations

import re

from . import style

PALETTE_KEYS = ("good", "tight", "bad", "gold", "plate", "ink", "line")
THEMES = {
    "delta": {"good": style.GOOD, "tight": style.TIGHT, "bad": style.BAD, "gold": style.GOLD,
              "plate": style.PLATE, "ink": style.INK, "line": style.LINE},
    # Okabe-Ito: blue / yellow / vermilion read apart with every common colour-vision deficiency
    "colorblind": {"good": "#56B4E9", "tight": "#F0E442", "bad": "#D55E00", "gold": "#F2C94C",
                   "plate": style.PLATE, "ink": style.INK, "line": style.LINE},
    "contrast": {"good": "#00E676", "tight": "#FFD600", "bad": "#FF1744", "gold": "#FFD54F",
                 "plate": "#000000", "ink": "#FFFFFF", "line": "#FFFFFF"},
    "mono": {"good": "#F4F5F7", "tight": "#A7ADB8", "bad": "#6C7380", "gold": "#F2C94C",
             "plate": style.PLATE, "ink": style.INK, "line": style.LINE},
}
THEME_NAMES = {"delta": "Delta", "colorblind": "Colour-blind", "contrast": "High contrast", "mono": "Mono"}
FLASHES = ("wall", "hit", "fall", "offroad", "result", "lap", "tt_result")
LOSS_FLASH = {"Walls": "wall", "Hits": "hit", "Falls": "fall", "Off-road": "offroad"}

# name: (default, allowed values or (min, max))
SPEC = {
    "theme": ("delta", tuple(THEMES)),
    "font": ("condensed", ("condensed", "sans")),
    "slant": (4, (0, 12)),
    "block_w": (6, (2, 16)),
    "border": (True, bool),
    "shape": ("standard", ("standard", "compact", "stacked")),
    "place": ("top", ("top", "top-left", "top-right", "bottom", "custom")),
    "gp_number": ("points", ("points", "seconds", "projected")),
    "tt_number": ("slack", ("slack", "projected")),
    "show_word": (True, bool),
    "show_sub": (True, bool),
    "show_cup": (True, bool),
    "show_mt": (False, bool),   # the in-game Mini-turbo Meter (Shop) is the usual way now
    "show_gp": (True, bool),
    "show_tt": (True, bool),
    "show_menu": (True, bool),
    "menu_last_s": (8, (3, 30)),
    "animations": (True, bool),
    "flash_s": (2.0, (0.5, 6.0)),
    "hold_s": (0.5, (0.0, 2.0)),
    "tight_pts": (15, (0, 60)),
    "tight_s": (0.3, (0.0, 2.0)),
    "hide_after_s": (45, (5, 300)),
}
DEFAULTS = {k: d for k, (d, _) in SPEC.items()} | {"colors": {}, "flash": {f: True for f in FLASHES}}
OUTER = {"scale": (1.0, (0.6, 2.5)), "alpha": (1.0, (0.3, 1.0))}   # top-level cfg keys
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
NAME = re.compile(r"^[\w .'-]{1,32}$")

PRESETS = {  # built-in profiles: a starting point, applied over the defaults
    "Default": {},
    "Minimal": {"shape": "compact", "border": False, "show_sub": False, "show_cup": False,
                "flash": {f: f in ("result", "tt_result") for f in FLASHES}},
    "Colour-blind": {"theme": "colorblind"},
    "High contrast": {"theme": "contrast", "slant": 0, "block_w": 10},
    "Stacked": {"shape": "stacked"},
}


def _check(value, rule, default):
    """value if it fits the rule (clamped for numbers), else None."""
    if rule is bool:
        return value if isinstance(value, bool) else None
    if isinstance(rule, tuple) and len(rule) == 2 and all(isinstance(x, (int, float)) for x in rule):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        v = max(rule[0], min(rule[1], value))
        return round(v) if isinstance(default, int) else float(v)
    return value if value in rule else None


def validate(patch) -> dict:
    """Only known options with sane values; the rest is dropped (the page can't break the config)."""
    out: dict = {}
    if not isinstance(patch, dict):
        return out
    for k, (default, rule) in (SPEC | OUTER).items():
        if k in patch:
            v = _check(patch[k], rule, default)
            if v is not None:
                out[k] = v
    if isinstance(patch.get("colors"), dict):
        out["colors"] = {k: v for k, v in patch["colors"].items()
                         if k in PALETTE_KEYS and (v is None or (isinstance(v, str) and HEX.match(v)))}
    if isinstance(patch.get("flash"), dict):
        out["flash"] = {k: v for k, v in patch["flash"].items() if k in FLASHES and isinstance(v, bool)}
    return out


def merge(cfg: dict, patch: dict) -> None:
    """Apply a validated patch to the app config (in place)."""
    o = cfg.setdefault("overlay", {})
    if not isinstance(o, dict):
        o = cfg["overlay"] = {}
    for k, v in patch.items():
        if k in OUTER:
            cfg[k] = v
        elif k == "colors":
            cols = {**o.get("colors", {}), **v}
            o["colors"] = {c: x for c, x in cols.items() if x}   # None/"" resets a colour to the theme
        elif k == "flash":
            o["flash"] = {**o.get("flash", {}), **v}
        elif k == "place":
            o["place"] = v
            if v != "custom":  # a preset spot: forget the dragged one
                cfg["manual_pos"], cfg["anchor"] = False, None
        else:
            o[k] = v


def resolve(cfg: dict) -> dict:
    """Every option, defaults filled in, plus the palette with the theme and your colours applied."""
    saved = validate(cfg.get("overlay") or {})
    r = {**DEFAULTS, **saved}
    r["flash"] = {**DEFAULTS["flash"], **saved.get("flash", {})}
    r["colors"] = saved.get("colors", {})
    for k, (d, rule) in OUTER.items():
        v = _check(cfg.get(k, d), rule, d)
        r[k] = d if v is None else v
    if cfg.get("manual_pos"):
        r["place"] = "custom"
    elif r["place"] == "custom":
        r["place"] = "top"
    r["palette"] = {**THEMES[r["theme"]], **{k: v for k, v in r["colors"].items() if v}}
    return r


def profile_of(cfg: dict) -> dict:
    """What a saved profile keeps: everything but where the overlay sits."""
    r = resolve(cfg)
    return {k: r[k] for k in list(SPEC) + ["colors", "flash", "scale", "alpha"] if k != "place"}


def profiles(cfg: dict) -> dict:
    p = cfg.get("overlay_profiles")
    return p if isinstance(p, dict) else {}


def save_profile(cfg: dict, name: str) -> bool:
    name = (name or "").strip()
    if not NAME.match(name) or name in PRESETS:
        return False
    cfg.setdefault("overlay_profiles", {})[name] = profile_of(cfg)
    return True


def delete_profile(cfg: dict, name: str) -> bool:
    return profiles(cfg).pop(name, None) is not None


def load_profile(cfg: dict, name: str) -> bool:
    """Replace the options (not the position) with a built-in or saved profile."""
    if name in PRESETS:
        patch = {**{k: v for k, v in DEFAULTS.items() if k != "place"}, **OUTER_DEFAULTS, **PRESETS[name]}
        patch["colors"] = {k: None for k in PALETTE_KEYS}
    elif name in profiles(cfg):
        patch = dict(profiles(cfg)[name])
        patch["colors"] = {k: patch.get("colors", {}).get(k) for k in PALETTE_KEYS}
    else:
        return False
    patch.pop("place", None)
    merge(cfg, validate(patch))
    return True


OUTER_DEFAULTS = {k: d for k, (d, _) in OUTER.items()}


def state(cfg: dict) -> dict:
    """For the page: the options, profiles and the choices it can offer."""
    return {"opts": resolve(cfg), "profiles": sorted(profiles(cfg)), "presets": list(PRESETS),
            "themes": [{"id": k, "name": THEME_NAMES[k], "palette": v} for k, v in THEMES.items()],
            "defaults": {**DEFAULTS, **OUTER_DEFAULTS}}


def demo_views() -> list:
    """Sample states for "Try it on the game": a Grand Prix race going well, a wall, falling
    short, the cup's three stars, then a Time Trial lap. Consecutive views of one race share
    a header, so the overlay's flashes (a wall, a lap) fire just as they would in a race."""
    from .view import BEHIND, DONE, OK, WARN, View
    cup = [("ok", ""), ("current", ""), ("pending", ""), ("pending", "")]
    gp = dict(header="Demo Cup 150cc, race 2 of 4", course_id=-2, race=2, cup=cup, pace="1:40.37",
              finish_by="1:42.10")
    tt = dict(header="Demo Time Trial", course_id=-3, tt=True, sub="vs expert", tt_target="expert 1:24.661")
    return [
        View(status=OK, headline="+34", margin=34, slack_s=1.73, **gp),
        View(status=WARN, headline="+9", margin=9, slack_s=0.41, losses=[("Walls", -25)], **gp),
        View(status=BEHIND, headline="−12", margin=-12, slack_s=-0.55, losses=[("Walls", -25)], **gp),
        View(status=DONE, headline="3★", finished=True, **{**gp, "cup": [("ok", "")] * 4}),
        View(status=OK, headline="+0.42", headline_label="spare", slack_s=0.42, pace="1:24.241", **tt),
        View(status=WARN, headline="+0.12", headline_label="spare", slack_s=0.12, pace="1:24.541",
             tt_flash=(1, "Lap 2 0:28.104 +0.12", WARN), **tt),
    ]
