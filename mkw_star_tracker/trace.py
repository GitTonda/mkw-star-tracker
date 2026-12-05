"""Where on the course things went wrong.

While a race runs, RaceTrace keeps a thinned-out driving line and turns every
step up in the game's penalty counters into a placed event: a wall bonk, an
obstacle hit, a fall, a stretch off-road, the moment you lost 1st. hotspots()
then groups events from many races that happened close together on a course,
which is what the map draws and the list names.

Positions are the game's own course coordinates (x and z across the ground,
y up). The map is drawn top-down from x and z, so no game art is needed: your
own driving line is the outline of the course.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# points the hidden score loses per event (see rank.raw_race_score)
COST = {"wall": 20, "hit": 30, "fall": 70}
LABEL = {"wall": "Walls", "hit": "Obstacles", "fall": "Falls", "offroad": "Off-road", "first": "Lost 1st"}
STEP = 350.0         # keep a path point at most this often (units; a tick at 10 Hz covers ~500)
MAX_POINTS = 1500    # per race, after thinning
OFFROAD_GAP = 6      # ticks back on track that end an off-road stretch


@dataclass
class Event:
    kind: str            # wall | hit | fall | offroad | first
    x: float
    z: float
    lap: int             # 1-based
    points: int          # hidden score it cost (0 for "first")
    count: int = 1       # bonks in one tick, or off-road frames

    def as_list(self) -> list:
        return [self.kind, round(self.x), round(self.z), self.lap, self.points, self.count]

    @staticmethod
    def from_list(v: list) -> "Event":
        return Event(v[0], float(v[1]), float(v[2]), int(v[3]), int(v[4]), int(v[5]))


@dataclass
class RaceTrace:
    path: list[tuple[int, int]] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    _last: tuple | None = None          # (walls, hits, falls, offroad_frames, position)
    _off: list | None = None            # open off-road stretch: [x, z, lap, frames_at_start, quiet_ticks]
    _pos: tuple[float, float] | None = None

    def add(self, s) -> None:
        """One tick of a running race (stage 2, not finished)."""
        if s.pos is None:
            return
        x, _, z = s.pos
        lap = max(1, min(s.lap_count, int(s.race_completion)))
        st = s.stats
        now = (st.wall_hits, st.object_hits, st.falls, st.offroad_frames, s.position)
        if not self.path or math.dist(self.path[-1], (x, z)) >= STEP:
            self.path.append((round(x), round(z)))
        if self._last is not None:
            walls, hits, falls, offroad, position = self._last
            for kind, before, after in (("wall", walls, now[0]), ("hit", hits, now[1]), ("fall", falls, now[2])):
                n = after - before
                if 0 < n < 20:  # counters only go up; a big jump is a misread
                    # A fall is noticed after the kart has dropped: place it where it was a moment ago.
                    px, pz = self._pos if kind == "fall" and self._pos else (x, z)
                    self.events.append(Event(kind, px, pz, lap, COST[kind] * n, n))
            if now[3] > offroad:
                if self._off is None:
                    self._off = [x, z, lap, offroad, 0]
                self._off[4] = 0
            elif self._off is not None:
                self._off[4] += 1
                if self._off[4] >= OFFROAD_GAP:
                    self._close_offroad(now[3])
            if position == 1 and now[4] > 1 and s.race_completion > 1.08:  # past the start scramble
                self.events.append(Event("first", x, z, lap, 0))
        self._last = now
        self._pos = (x, z)

    def _close_offroad(self, frames_now: int) -> None:
        x, z, lap, start, _ = self._off
        frames = frames_now - start
        if frames > 0:
            self.events.append(Event("offroad", x, z, lap, frames // 3, frames))
        self._off = None

    def finish(self) -> "RaceTrace":
        if self._off is not None and self._last is not None:
            self._close_offroad(self._last[3])
        if len(self.path) > MAX_POINTS:
            step = len(self.path) / MAX_POINTS
            self.path = [self.path[int(i * step)] for i in range(MAX_POINTS)]
        return self

    @property
    def empty(self) -> bool:
        return len(self.path) < 2


# ---------- many races ----------
@dataclass
class Hotspot:
    x: float
    z: float
    kinds: dict[str, int]       # kind -> points lost there
    events: int
    races: int                  # races it happened in
    lap: int                    # the lap it happens on most

    @property
    def points(self) -> int:
        return sum(self.kinds.values())

    @property
    def main(self) -> str:
        return max(self.kinds, key=lambda k: (self.kinds[k], k != "first"))


def hotspots(races: list[list[Event]], radius: float = 1500.0, limit: int = 8) -> list[Hotspot]:
    """Group events from many races (one list per race) that happened near each other,
    worst first. Greedy: events with the most (costly) neighbours seed the groups."""
    pts = [(e, i) for i, evs in enumerate(races) for e in evs]
    left = set(range(len(pts)))
    r2 = radius * radius
    grid: dict[tuple[int, int], list[int]] = {}  # cells one radius wide: neighbours are in the 9 around
    cell = [(int(math.floor(e.x / radius)), int(math.floor(e.z / radius))) for e, _ in pts]
    for i, c in enumerate(cell):
        grid.setdefault(c, []).append(i)
    near = {}
    for i, (cx, cz) in enumerate(cell):
        e = pts[i][0]
        near[i] = [j for dx in (-1, 0, 1) for dz in (-1, 0, 1) for j in grid.get((cx + dx, cz + dz), ())
                   if (e.x - pts[j][0].x) ** 2 + (e.z - pts[j][0].z) ** 2 <= r2]
    out = []
    weight = {i: sum(max(pts[j][0].points, 1) for j in near[i]) for i in near}
    for seed in sorted(near, key=lambda i: (-weight[i], i)):  # densest spots seed the groups
        if seed not in left:
            continue
        group = [j for j in near[seed] if j in left]
        left.difference_update(group)
        kinds: dict[str, int] = {}
        laps: dict[int, int] = {}
        for j in group:
            e = pts[j][0]
            kinds[e.kind] = kinds.get(e.kind, 0) + e.points
            laps[e.lap] = laps.get(e.lap, 0) + 1
        out.append(Hotspot(sum(pts[j][0].x for j in group) / len(group),
                           sum(pts[j][0].z for j in group) / len(group),
                           kinds, len(group), len({pts[j][1] for j in group}), max(laps, key=laps.get)))
    out.sort(key=lambda h: (h.points, h.events), reverse=True)
    return out[:limit]


def describe(h: Hotspot, total_races: int) -> str:
    """'Walls cost 140 here, in 6 of 9 races (mostly lap 2).'"""
    main = h.main
    what = "You lost 1st here" if main == "first" else f"{LABEL[main]} cost {h.kinds[main]} here"
    races = f"{h.races} of {total_races} races" if total_races > 1 else "your last race"
    return f"{what}, in {races} (mostly lap {h.lap})."
