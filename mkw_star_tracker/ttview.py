"""Time Trial view: how a run is going against the next target on that course.

The target is the first one of staff ghost, expert unlock time, expert ghost and world record
that the save's best time hasn't beaten yet (your own best once they're all beaten). During the
run the projected finish is compared with it; each lap gets a flash with its time and how it
compares with the pace the target needs; the finish says what the run achieved."""
from __future__ import annotations

from .game import Snapshot
from .krt import course_name
from .rank import FPS, PaceTracker
from .timetrials import TIMES, fmt
from .view import BEHIND, DONE, OK, WARN, View

SHORT = ("staff", "expert unlock", "expert", "world record")
TIGHT_S = 0.3   # within this of the target either way: yellow


def target(course_id: int, best_ms: int | None) -> tuple[str, int, int]:
    """(name, ms, level) of the next target: level = targets the best time already beats (0..4)."""
    marks = TIMES.get(course_name(course_id))
    if not marks:
        return ("best", best_ms or 0, 0)
    level = sum(1 for m in marks if best_ms is not None and best_ms <= m)
    if level == 4:
        return ("best", best_ms, 4)
    return (SHORT[level], marks[level], level)


def signed_s(s: float) -> str:
    return f"+{s:.2f}" if s > 0.005 else f"−{-s:.2f}" if s < -0.005 else "0.00"


def outcome(course_id: int, ms: int, best_ms: int | None) -> tuple[str, str, str, str]:
    """(word, sub, status, flash) for a finished run against the best time it started with."""
    marks = TIMES.get(course_name(course_id), ())
    beaten = [i for i, m in enumerate(marks) if ms <= m and (best_ms is None or best_ms > m)]
    if beaten:
        i = max(beaten)
        sub, flash = (("beat staff", "Staff beaten"), ("unlocked expert", "Expert unlocked"),
                      ("beat expert", "Expert beaten"), ("world record", "World record!"))[i]
        return "new best", sub, DONE if i >= 1 else OK, flash
    if best_ms is None or ms < best_ms:
        return "new best", ("first time" if best_ms is None else f"{signed_s((ms - best_ms) / 1000)} vs best"), OK, "New best"
    return "slower", f"{signed_s((ms - best_ms) / 1000)} vs best", BEHIND, ""


class TTTracker:
    """One Time Trial run at a time: pace, lap crossings and the flashes they cause."""

    def __init__(self) -> None:
        self.key = None
        self.pace = PaceTracker()
        self.best_ms: int | None = None   # the save's best when this run started
        self.laps: list[float] = []       # frame at each lap line crossed (interpolated)
        self.tight_s = TIGHT_S            # overlay option: within this of the target is yellow
        self.flash = (0, "", "")          # (sequence, text, status): a new sequence is a new flash
        self._seq = 0
        self._prev: tuple[int, float] | None = None
        self.final_ms = 0

    def _reset(self, key, best_ms) -> None:
        self.key, self.best_ms = key, best_ms
        self.pace.reset()
        self.laps, self._prev, self.final_ms = [], None, 0

    def _flash(self, text: str, status: str) -> None:
        self._seq += 1
        self.flash = (self._seq, text, status)

    def update(self, s: Snapshot, best: dict[int, int]) -> None:
        key = s.course_id
        restarted = self._prev is not None and not s.finished and s.race_timer < self._prev[0]
        if key != self.key or restarted or (s.stage <= 1 and (self._prev is not None or self.final_ms)):
            self._reset(key, best.get(s.course_id))  # a new run: remember the best it has to beat
        if self.final_ms:
            return
        cur = (s.race_timer, s.race_completion)
        if s.stage == 2 and s.race_timer and not s.finished:
            self.pace.add(key, s.race_timer, s.race_completion)
        prev = self._prev if s.stage == 2 else None   # after the line the game's own clock is better
        while prev is not None and len(self.laps) < s.lap_count and cur[0] > prev[0]:
            line = len(self.laps) + 2.0   # completion at the next lap line (1.0 is the start)
            if not prev[1] < line <= cur[1]:
                break
            self._lap(prev[0] + (line - prev[1]) / (cur[1] - prev[1]) * (cur[0] - prev[0]), s.lap_count)
        if s.stage == 2 and s.race_timer:
            self._prev = cur
        if s.finished:  # the stage may already be "finished" (3) at the first poll after the line
            self._finish(s)

    def _finish(self, s: Snapshot) -> None:
        if s.finish_ms:
            ms = s.finish_ms          # the game's own clock
        elif len(self.laps) == s.lap_count:
            ms = round(self.laps[-1] / FPS * 1000)
        else:
            ms = round(s.stats.frames / FPS * 1000)
        if ms <= 0:
            return
        self.final_ms = ms
        if len(self.laps) == s.lap_count - 1:  # the last line wasn't seen crossed
            self._lap(ms / 1000 * FPS, s.lap_count)
        _, _, status, flash = outcome(s.course_id, ms, self.best_ms)
        if flash:
            self._flash(flash, status)

    def _lap(self, frame: float, laps: int) -> None:
        """A lap line crossed: flash the lap time and, like the big number, the seconds to spare
        against the target at that point (lap 1 alone would look slow: it has the standing start)."""
        n = len(self.laps)
        start = self.laps[-1] if self.laps else 0.0
        self.laps.append(frame)
        if n + 1 >= laps:  # the last lap is told by the finish
            return
        lap_ms = round((frame - start) / FPS * 1000)
        _, goal_ms, _ = target(self.key, self.best_ms)
        proj = self.pace.project(round(frame), n + 2.0, laps) if goal_ms else None
        if proj is None:
            self._flash(f"Lap {n + 1} {fmt(lap_ms)}", OK)
            return
        slack = (goal_ms - round(proj / FPS * 1000)) / 1000
        self._flash(f"Lap {n + 1} {fmt(lap_ms)} {signed_s(slack)}",
                    OK if slack >= self.tight_s else WARN if slack > -self.tight_s else BEHIND)


def build(s: Snapshot, t: TTTracker, source: str = "") -> View:
    v = View(source=source, tt=True)
    name = course_name(s.course_id)
    v.header = f"Time Trial, {name}"
    v.course, v.course_id, v.race = name, s.course_id, 1
    v.finished = s.finished
    v.live = s.stage in (1, 2) and not s.finished
    v.tt_flash = t.flash
    tname, goal_ms, _ = target(s.course_id, t.best_ms)
    v.tt_target = f"{tname} {fmt(goal_ms)}" if goal_ms else ""
    if s.finished and t.final_ms:
        word, sub, status, _ = outcome(s.course_id, t.final_ms, t.best_ms)
        v.status, v.headline, v.headline_label, v.sub = status, fmt(t.final_ms), word, sub
        return v
    v.sub = f"vs {tname}"
    if not goal_ms:
        v.status, v.headline, v.headline_label = OK, "", "no target"
        return v
    proj = t.pace.project(s.race_timer, s.race_completion, s.lap_count) if s.stage == 2 else None
    if proj is None:
        v.status, v.headline, v.headline_label = OK, fmt(goal_ms), "target"
        return v
    proj_ms = round(proj / FPS * 1000)
    v.pace = fmt(proj_ms)
    v.slack_s = (goal_ms - proj_ms) / 1000
    v.status = OK if v.slack_s >= t.tight_s else WARN if v.slack_s > -t.tight_s else BEHIND
    v.headline = signed_s(v.slack_s)
    v.headline_label = "spare" if v.slack_s >= 0 else "short"
    return v
