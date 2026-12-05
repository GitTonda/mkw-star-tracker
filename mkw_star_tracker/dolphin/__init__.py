"""Read-only access to a running Dolphin's emulated RAM.
Picks the backend for this OS: Linux/Unix /proc, Windows, or macOS."""
from __future__ import annotations

import os
import sys

from .base import DolphinBase, DolphinError, InvalidPointer

if sys.platform == "win32":
    from .windows import WindowsDolphin as Dolphin
elif sys.platform == "darwin":
    from .macos import MacDolphin as Dolphin
elif os.path.isdir("/proc/self"):
    from .linux import LinuxDolphin as Dolphin
else:
    class Dolphin(DolphinBase):  # type: ignore[no-redef]
        def hook(self) -> None:
            raise DolphinError(f"unsupported OS '{sys.platform}': needs /proc (Linux), Windows or macOS")

__all__ = ["Dolphin", "DolphinBase", "DolphinError", "InvalidPointer"]
