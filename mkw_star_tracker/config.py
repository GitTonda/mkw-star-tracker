"""Overlay settings (position, scale, opacity) saved per OS convention."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULTS = {"x": 0, "y": 0, "manual_pos": False, "scale": 1.0, "alpha": 1.0, "expanded": False,
            "save_path": None, "auto_overlay": True, "star_cursor": True, "name_lang": "auto",
            "update_checks": True, "skip_version": None,
            "rel_x": None, "rel_y": None,  # before 1.2: offset on the game window (now `anchor`)
            "anchor": None}                # [fx, fy]: the overlay's top-centre on the game, as fractions


def config_path() -> Path:
    if sys.platform == "win32":
        base = Path((os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path((os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"))
    return base / "mkw-star-tracker" / "config.json"


def data_dir() -> Path:
    """Where the race history lives (kept apart from settings)."""
    if sys.platform == "win32":
        base = Path((os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path((os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"))
    return base / "mkw-star-tracker"


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(config_path().read_text()))
    except (OSError, ValueError):
        pass
    if not cfg.get("opaque_v1"):
        # 1.3.1: a see-through overlay made compositors that blur (Hyprland, KDE) re-blur the
        # game behind it every frame, and Windows composite it as a layered window: lag. Opaque.
        cfg["alpha"], cfg["opaque_v1"] = 1.0, True
    return cfg


def save(cfg: dict) -> None:
    try:
        p = config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, indent=2))
    except OSError:
        pass
