"""Grand Prix star-rank math, mirroring RaceManagerPlayer::updateGpRankScore
(PAL 0x805368F8, US 0x80531DB0) and RaceConfig::Player::computeGpRank as the game's
own machine code does them. The time and first-place terms are run in an emulator and
compared (tools/check_rank.py); bonuses, penalties, the clamp and the rank tables were
checked against the disassembly and a memory dump.

Pure functions only: no memory access here.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

FPS = 59.94
RACE_MIN, RACE_MAX = -50, 250
THREE_STAR_RACE_SCORE = RACE_MAX  # 4 races x 250 = 1000 needed for 3 stars
POINTS_FOR_WIN = 15
GP_POINTS = (15, 12, 10, 8, 7, 6, 5, 4, 3, 2, 1, 0)  # RaceConfig.cpp points table

# RaceConfig::Player::computeGpRank (doldecomp src/system/RaceConfig.cpp):
# rank = min(a + b, 7); 0/1/2 = 3/2/1 stars, 3..7 = A..E
PERF_THRESHOLDS = (1000, 700, 400, 200, 0)
POINT_THRESHOLDS = (60, 52, 40, 20)
RANK_NAMES = ("3 stars", "2 stars", "1 star", "A", "B", "C", "D", "E")


@dataclass
class RaceStats:
    frames: int = 0               # RaceManagerPlayer.frameCounter
    frames_in_first: int = 0      # RaceManagerPlayer.framesInFirstPlace
    rocket_start: bool = False    # GpStats.startBoostSuccessful
    mini_turbos: int = 0          # GpStats.mtCount
    item_hits: int = 0            # RaceStats.hitOthersWithItemsCount
    offroad_frames: int = 0       # GpStats.offroadFrames
    wall_hits: int = 0            # GpStats +0xC
    object_hits: int = 0          # GpStats.objectCollisionCount
    falls: int = 0                # GpStats.oobCount
    ai_bonus: int = 0             # GpStats +0x18
    wii_wheel: bool = False
    auto_drift: bool = False


def _f32(x: float) -> float:
    """x rounded to single precision, as the Wii's fmuls/fdivs leave it."""
    return struct.unpack(">f", struct.pack(">f", x))[0]


def time_term(frames: int, krt: int) -> int:
    """1000 * (krt - frames) / krt in single precision (fmuls, fdivs), truncated (fctiwz).
    Each step in double then rounded once to single gives the same bits as the Wii's
    single-precision operation (a product of two singles is exact in double; for division,
    double has more than 2 x 24 + 2 bits, so rounding twice can't differ)."""
    return int(_f32(_f32(1000.0 * _f32(krt - frames)) / _f32(krt)))


def first_place_term(frames_in_first: int, krt: int) -> int:
    return frames_in_first * 150 // krt   # mulli, divwu: both non-negative


def other_terms(s: RaceStats) -> int:
    """Everything except the two time-based terms."""
    return (
        (25 if s.rocket_start else 0)
        + s.mini_turbos * 2
        + s.item_hits * 5
        - s.offroad_frames // 3
        - s.wall_hits * 20
        - s.object_hits * 30
        - s.falls * 70
        + (10 if s.wii_wheel else 0)
        + (25 if s.auto_drift else 0)
        + s.ai_bonus
    )


def raw_race_score(s: RaceStats, krt: int) -> int:
    return time_term(s.frames, krt) + first_place_term(s.frames_in_first, krt) + other_terms(s)


def clamp(score: int) -> int:
    return max(RACE_MIN, min(RACE_MAX, score))


def projected_score(s: RaceStats, krt: int, finish_frame: int, stay_first: bool = True) -> int:
    """Raw score if you finish at `finish_frame`, staying 1st from now on (or
    not, with stay_first=False) and collecting nothing else."""
    gained = max(0, finish_frame - s.frames) if stay_first else 0
    return (
        time_term(finish_frame, krt)
        + first_place_term(s.frames_in_first + gained, krt)
        + other_terms(s)
    )


def latest_finish_frame(s: RaceStats, krt: int, target: int = THREE_STAR_RACE_SCORE) -> int | None:
    """Latest finish frame that still reaches `target`, or None if even
    finishing right now would fall short."""
    lo = s.frames
    if projected_score(s, krt, lo) < target:
        return None
    hi = lo
    step = max(1, krt)
    while projected_score(s, krt, hi + step) >= target:
        hi += step
    hi += step  # projected(hi) < target, projected(lo) >= target
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if projected_score(s, krt, mid) >= target:
            lo = mid
        else:
            hi = mid
    return lo


def gp_rank(total_perf: int, points: int) -> int:
    a = next((i for i, t in enumerate(PERF_THRESHOLDS) if total_perf >= t), 5)
    b = next((i for i, t in enumerate(POINT_THRESHOLDS) if points >= t), 4)
    return min(a + b, 7)


def fmt_time(frames: float, decimals: int = 3) -> str:
    secs = max(0.0, frames / FPS)
    m, s = divmod(secs, 60)
    return f"{int(m)}:{s:0{3 + decimals}.{decimals}f}"


class PaceTracker:
    """Projects the finish from *recent* pace instead of the whole-race average,
    which the standing start and lap-1 traffic drag down.

    - After a full lap: the time the last lap took (track sections cancel out).
    - Before that: everything since 5% into the race (skips the standing start).
    Samples are (race_timer, race_completion); completion only counts forward.

    The game's completion isn't always smooth: on some courses (Bowser's Castle) it jumps
    ahead or back for a moment, and a read can catch it mid-update. A reading that moves
    faster than any kart can is held back until it has lasted HOLD_FRAMES; the projection
    uses the last trusted completion, so one bad number can't swing it by hundreds of points.
    """

    START_SKIP = 0.05    # laps
    MIN_SPAN = 0.12      # laps of data needed before projecting
    MAX_RATE = 0.0015    # laps per frame: a lap in 11 s, far faster than any real lap
    SLACK = 0.02         # laps of jitter allowed on top of that
    MAX_BACK = 0.3       # laps a respawn can put you back
    HOLD_FRAMES = 45     # an odd reading that lasts this long is real (a respawn, a shortcut)

    def __init__(self) -> None:
        self.reset()

    def reset(self, key=None) -> None:
        self.key, self.t, self.c = key, [], []
        self.cur: float | None = None   # the last trusted completion, and when
        self.cur_t = 0
        self._odd: tuple[int, float] | None = None   # (since, value) of a reading not trusted yet

    def _trust(self, timer: int, completion: float) -> bool:
        if self.cur is None:
            return True
        move = completion - self.cur
        if -self.MAX_BACK <= move <= self.MAX_RATE * max(1, timer - self.cur_t) + self.SLACK:
            return True
        since, val = self._odd or (timer, completion)
        if self._odd is None or abs(completion - val) > 0.05:   # a new odd reading: start timing it
            self._odd = (timer, completion)
            return False
        return timer - since >= self.HOLD_FRAMES

    def add(self, key, timer: int, completion: float) -> None:
        if key != self.key or (self.t and timer < self.t[-1]):
            self.reset(key)
        if not self._trust(timer, completion):
            return
        self.cur, self.cur_t, self._odd = completion, timer, None
        if completion < 1.0 + self.START_SKIP:
            return
        if self.c and completion < self.c[-1] - self.MAX_BACK:   # a jump back that lasted: start over from here
            self.t, self.c = [], []
        if not self.c or completion > self.c[-1]:
            self.t.append(timer)
            self.c.append(completion)

    def completion(self, raw: float) -> float:
        """The completion to use now: the trusted one, if there is one."""
        return self.cur if self.cur is not None else raw

    def project(self, timer: int, completion: float, laps: int) -> int | None:
        """Projected race_timer at the finish line, or None if too little data."""
        if not self.c or laps <= 0:
            return None
        completion = self.completion(completion)
        import bisect
        i = bisect.bisect_left(self.c, completion - 1.0)  # one lap back, if we have it
        i = min(i, len(self.c) - 1)
        span = completion - self.c[i]
        if span < self.MIN_SPAN:
            return None
        rate = span / max(1, timer - self.t[i])  # laps per frame
        remaining = max(0.0, laps + 1.0 - completion)
        return round(timer + remaining / rate)


def projected_finish_frame(frames: int, race_completion: float, laps: int,
                           min_progress: float = 0.08) -> int | None:
    """Extrapolate the finish frame from current pace. race_completion is
    RaceManagerPlayer.raceCompletion (1.0 at the start line, laps+1 at the
    finish). None until enough of the race is done to be meaningful."""
    if laps <= 0:
        return None
    progress = (race_completion - 1.0) / laps
    if progress < min_progress or frames <= 0:
        return None
    return round(frames / min(progress, 1.0))
