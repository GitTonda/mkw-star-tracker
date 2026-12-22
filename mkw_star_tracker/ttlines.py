"""Racing lines for the 3D course map: your Time Trial runs, and the ghost you race against.

A ghost file holds controller inputs, not positions, so a ghost's line can't be read from the
disc or a download: it's recorded here, from the ghost's kart in Dolphin's memory, while you race
it. What the ghost is comes from its RKG header (the game's own ghost type), or failing that
from its finish time matching a staff ghost's.
"""
from __future__ import annotations

import math

from .krt import course_name
from .timetrials import TIMES

STEP = 300.0        # keep a point at most this often (course units)
MAX_POINTS = 2500   # per run, three laps
KINDS = ("you", "staff", "expert", "wr", "ghost")
LABELS = {"you": "Your best", "staff": "Staff ghost", "expert": "Expert staff ghost",
          "wr": "World record", "ghost": "Ghost"}
RKG_KIND = {0x01: "you", 0x02: "wr", 0x25: "staff", 0x26: "expert"}


def ghost_kind(course: int, rkg_type: int, ghost_ms: int) -> str:
    if rkg_type in RKG_KIND:
        return RKG_KIND[rkg_type]
    staff = TIMES.get(course_name(course))
    if staff and ghost_ms:
        if ghost_ms == staff[0]:
            return "staff"
        if ghost_ms == staff[2]:
            return "expert"
    return "ghost"


def _add(path: list, p) -> None:
    if p is None or len(path) >= MAX_POINTS:
        return
    q = (round(p[0]), round(p[1]), round(p[2]))
    if not path or math.dist(path[-1], q) >= STEP:
        path.append(q)


class LineRecorder:
    """Feed it every Time Trial snapshot; update() returns the lines to keep, as
    (course, mirror, kind, finish_ms, path) with path = [(x, y, z), ...]."""

    def __init__(self) -> None:
        self.key = None
        self.mine: list = []
        self.ghost: list = []
        self.ghost_info = ("ghost", 0)
        self._last_timer = 0
        self._done = False
        self._ghost_sent = 0

    def _reset(self, key) -> list:
        out = self._ghost_line() if len(self.ghost) > self._ghost_sent * 1.1 and self._ghost_sent else []
        self.key, self.mine, self.ghost = key, [], []
        self.ghost_info, self._last_timer, self._done, self._ghost_sent = ("ghost", 0), 0, False, 0
        return out

    def _ghost_line(self) -> list:
        kind, ms = self.ghost_info
        if len(self.ghost) < 8 or not ms:
            return []
        return [(self.key[0], self.key[1], kind, ms, list(self.ghost))]

    def update(self, s) -> list:
        key = (s.course_id, s.mirror)
        out = []
        restarted = s.stage == 2 and not s.finished and s.race_timer < self._last_timer
        if key != self.key or restarted or (s.stage <= 1 and (self.mine or self.ghost)):
            out += self._reset(key)
        if s.stage < 2:
            return out
        if s.ghost_ms or s.ghost_type:
            self.ghost_info = (ghost_kind(s.course_id, s.ghost_type, s.ghost_ms), s.ghost_ms)
        if not s.finished:
            self._last_timer = s.race_timer
            _add(self.mine, s.pos)
        _add(self.ghost, s.ghost_pos)   # the ghost drives on after you finish
        if s.finished and not self._done and s.finish_ms:
            self._done = True
            if len(self.mine) >= 8:
                out.append((key[0], key[1], "you", s.finish_ms, list(self.mine)))
            g = self._ghost_line()
            if g:
                self._ghost_sent = len(self.ghost)
                out += g
        return out
