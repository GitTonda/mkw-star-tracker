"""Star Tracker's score inside the game's own HUD.

The Shop's "Star Tracker Score" add-on (patches.HUD with the score part) adds a HUD control that draws
whatever text sits in a small mailbox inside the code itself (magic STRKHUD1, see tools/hudcodes.py):

  +0x00  "STRKHUD1"
  +0x08  heartbeat: we count it up on every tick; when it stops changing for ~1.5 s the game hides the text
  +0x0C  (the game's own copy of the last heartbeat)
  +0x10  (the game's count of frames since it changed)
  +0x14  the text: UTF-16 with a colour escape in front, 0-terminated, at most MAX_CHARS characters

The mailbox is found by looking for the magic in Dolphin's code area. That window is the only memory
Star Tracker ever writes (DolphinBase.allow_write).
"""
from __future__ import annotations

import logging
import struct

from .dolphin import DolphinError
from .hud import BAD, GOLD, GOOD, HIDDEN, TIGHT, Hud, HudModel

log = logging.getLogger(__name__)

MAGIC = b"STRKHUD1"
CODE_AREA = (0x80001800, 0x80003000)   # Dolphin's Gecko code handler and code list
TEXT_AT, TEXT_BYTES = 0x14, 64
MAX_CHARS = TEXT_BYTES // 2 - 5       # room for the colour escape (4) and the terminator
RESCAN_S = 3.0

# The game's own text colours (BMG escape 1A 08 00 0001 00xx).
COLOURS = {GOOD: 0x33, TIGHT: 0x30, BAD: 0x40, GOLD: 0x13}
WHITE = 0x02
# The race timer's big digits, as the speedometer draws them.
BIG = {**{str(d): 0x2460 + d for d in range(10)}, ".": 0x246B, "-": 0x246D, "\u2212": 0x246D}


def encode(text: str, colour: int) -> list[int]:
    """Text for the HUD control: colour escape, then the characters (digits as the HUD's big digits)."""
    chars = [BIG.get(c, ord(c)) for c in text][:MAX_CHARS]
    return [0x1A, 0x0800, 0x0001, colour] + chars + [0]


def line(h: Hud) -> tuple[str, int]:
    """What the game shows for a Hud, and its colour: the flash while there is one, else the number."""
    if h.mode == HIDDEN:
        return "", WHITE
    if h.flash:
        return h.flash, COLOURS.get(h.flash_state, WHITE)
    return h.number, COLOURS.get(h.state, WHITE)


def pack(units: list[int]) -> bytes:
    data = b"".join(struct.pack(">H", u) for u in units)
    return data.ljust(TEXT_BYTES, b"\0")[:TEXT_BYTES]


class InGameHud:
    """Feeds the mailbox from the same HudModel as the overlay window."""

    def __init__(self, dolphin, opts: dict | None = None) -> None:
        self.dolphin = dolphin
        self.model = HudModel(opts)
        self.box: int | None = None
        self._beat = 0
        self._written: bytes | None = None
        self._next_scan = 0.0
        self._pid = None
        self.text = ""   # what we last asked the game to show (for the app and tests)

    def configure(self, opts: dict) -> None:
        self.model.configure(opts)

    def find(self) -> int | None:
        lo, hi = CODE_AREA
        try:
            data = self.dolphin.read(lo, hi - lo)
        except DolphinError:
            return None
        at = data.find(MAGIC)
        return None if at < 0 or at % 4 else lo + at

    def tick(self, v, now: float, text: str | None = None, colour: int | None = None) -> None:
        """Once per app tick. text/colour override what the overlay model would show (for tests in game)."""
        d = self.dolphin
        if not d.hooked:
            self.box, self._pid = None, None
            return
        if d.pid != self._pid:
            self.box, self._pid, self._written = None, d.pid, None
        if self.box is not None:
            try:
                if d.read(self.box, len(MAGIC)) != MAGIC:
                    self.box = None
            except DolphinError:
                self.box = None
        if self.box is None:
            if now < self._next_scan:
                return
            self._next_scan = now + RESCAN_S
            self.box = self.find()
            if self.box is None:
                return
            d.allow_write(self.box, TEXT_AT + TEXT_BYTES)
            self._written = None
            log.info("in-game HUD mailbox at 0x%08X", self.box)
        if text is None:
            text, colour = line(self.model.update(v, now)) if v is not None else ("", WHITE)
        self.text = text
        data = pack(encode(text, colour if colour is not None else WHITE) if text else [0])
        try:
            if data != self._written:
                d.write(self.box + TEXT_AT, data)
                self._written = data
            self._beat = (self._beat + 1) & 0xFFFFFFFF
            d.write(self.box + 8, struct.pack(">I", self._beat))
        except DolphinError as e:
            log.warning("in-game HUD: %s", e)
            self.box = None


def main() -> None:
    """Show a text in the game's HUD, to try which characters its font has:
    python -m mkw_star_tracker.ingame "+120" [colour hex]"""
    import sys
    import time

    from .dolphin import Dolphin
    text = sys.argv[1] if len(sys.argv) > 1 else "+120"
    colour = int(sys.argv[2], 16) if len(sys.argv) > 2 else COLOURS[GOOD]
    d = Dolphin()
    d.hook()
    h = InGameHud(d)
    print("showing", repr(text), "colour", hex(colour), "- Ctrl+C to stop")
    while True:
        h.tick(None, time.monotonic(), text, colour)
        if h.box is None:
            print("no mailbox yet: is the Star Tracker Score add-on on and a race running?")
        time.sleep(0.1)


if __name__ == "__main__":
    main()
