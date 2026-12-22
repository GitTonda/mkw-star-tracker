"""Racing lines for the 3D course map: your Time Trial runs, and the ghost you race against.

A ghost file holds controller inputs, not positions, so a ghost's line can't be read from the
disc or a download: it's recorded here, from the ghost's kart in Dolphin's memory, while you race
it. What the ghost is comes from its RKG header (the game's own ghost type), or failing that
from its finish time matching a staff ghost's.

Each point carries the race clock (frames since GO) so the page can play runs back side by side,
and each run keeps its mini-turbo releases. Laps, jumps and boost panels the page works out
itself from the line, the course mesh and the finish line.
"""
from __future__ import annotations

import math
import time

from .krt import course_name
from .rank import FPS
from .timetrials import TIMES

STEP = 300.0        # keep a point at most this often (course units)
MAX_POINTS = 3000   # per run, three laps
KINDS = ("you", "staff", "expert", "wr", "ghost")
LABELS = {"you": "Your run", "staff": "Staff ghost", "expert": "Expert staff ghost",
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


class _Line:
    """One kart's line: timed points and mini-turbo releases."""

    def __init__(self) -> None:
        self.path: list = []
        self.events: list = []
        self._drift = 0

    def add(self, p, frame: int, drift: int) -> None:
        if p is None:
            return
        q = (round(p[0]), round(p[1]), round(p[2]))
        if self._drift >= 2 and drift < 2:   # a charged drift let go: the mini-turbo fires here
            self.events.append((frame, "mt" if self._drift == 2 else "smt", *q))
        self._drift = drift
        if len(self.path) < MAX_POINTS and (not self.path or math.dist(self.path[-1][:3], q) >= STEP):
            self.path.append((*q, frame))


class LineRecorder:
    """Feed it every Time Trial snapshot; update() returns the runs to keep, as
    (course, mirror, kind, finish_ms, path, events): path = [(x, y, z, frame), ...],
    events = [(frame, "mt" | "smt", x, y, z), ...]."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.key = None
        self._fresh()

    def _fresh(self) -> None:
        self.mine, self.ghost = _Line(), _Line()
        self.ghost_info = ("ghost", 0)
        self._last_timer = 0
        self._done_at: float | None = None   # clock() when you crossed the line
        self._ghost_sent = 0

    def _reset(self, key) -> list:
        sent = self._ghost_sent
        out = self._ghost_run() if sent and len(self.ghost.path) > sent * 1.1 else []
        self.key = key
        self._fresh()
        return out

    def _ghost_run(self) -> list:
        kind, ms = self.ghost_info
        if len(self.ghost.path) < 8 or not ms:
            return []
        return [(self.key[0], self.key[1], kind, ms, list(self.ghost.path), list(self.ghost.events))]

    def update(self, s) -> list:
        key = (s.course_id, s.mirror)
        out = []
        restarted = s.stage == 2 and not s.finished and s.race_timer < self._last_timer
        if key != self.key or restarted or (s.stage <= 1 and (self.mine.path or self.ghost.path)):
            out += self._reset(key)
        if s.stage < 2:
            return out
        if s.ghost_ms or s.ghost_type:
            self.ghost_info = (ghost_kind(s.course_id, s.ghost_type, s.ghost_ms), s.ghost_ms)
        just_finished = False
        if s.finished:   # the clock stops for you; the ghost drives on: count frames from the wall clock
            if self._done_at is None:
                just_finished = True
                self._done_at = self.clock()
                if s.finish_ms:
                    self._last_timer = round(s.finish_ms / 1000 * FPS)
            frame = self._last_timer + round((self.clock() - self._done_at) * FPS)
        else:
            self._last_timer = frame = s.race_timer
            self.mine.add(s.pos, frame, s.drift)
        self.ghost.add(s.ghost_pos, frame, s.ghost_drift)
        if just_finished and s.finish_ms:
            if len(self.mine.path) >= 8:
                out.append((key[0], key[1], "you", s.finish_ms, list(self.mine.path), list(self.mine.events)))
            g = self._ghost_run()
            self._ghost_sent = len(self.ghost.path) if g else 0
            out += g
        return out
