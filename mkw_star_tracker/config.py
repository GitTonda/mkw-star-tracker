"""Star Tracker's settings, saved per OS convention."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULTS = {"save_path": None, "star_cursor": True, "name_lang": "auto", "update_checks": True,
            "skip_version": None}
# Settings of the overlay window, removed in 1.13: dropped from old files.
GONE = ("x", "y", "manual_pos", "scale", "alpha", "expanded", "auto_overlay", "rel_x", "rel_y", "anchor",
        "opaque_v1", "overlay", "overlay_profiles")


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
    for k in GONE:
        cfg.pop(k, None)
    return cfg


def save(cfg: dict) -> None:
    try:
        p = config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, indent=2))
    except OSError:
        pass
