"""UI-independent view model: what to show. Both the terminal view and the
overlay draw a `View`."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from .dolphin import Dolphin, DolphinError, InvalidPointer
from .game import REGION_NAMES, Game, Snapshot
from .perf import SpeedMeter
from .trace import RaceTrace
from .krt import CLASS_NAMES, course_name, krt_frames
from .rank import (
    RaceStats,
    FPS, GP_POINTS, POINTS_FOR_WIN, RANK_NAMES, THREE_STAR_RACE_SCORE, clamp, fmt_time, gp_rank,
    PaceTracker, latest_finish_frame, projected_finish_frame, projected_score, raw_race_score,
)

_log = logging.getLogger(__name__)

CUP_NAMES = ("Mushroom", "Flower", "Star", "Special", "Shell", "Banana", "Leaf", "Lightning")

# status values (colour of the current race)
WAITING, OK, WARN, BEHIND, DONE = "waiting", "ok", "warn", "behind", "done"
INPUT_BONUSES = {0: (False, False), 10: (True, False), 25: (False, True), 35: (True, True)}


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def race_points(position: int) -> int:
    return GP_POINTS[position - 1] if 1 <= position <= len(GP_POINTS) else POINTS_FOR_WIN


@dataclass
class RaceResult:
    race_number: int
    course_id: int
    position: int
    score: int                     # our computed, clamped
    raw_base: int = 0              # our raw score without Wheel/auto-drift bonuses
    game_delta: int | None = None  # what the game actually added
    stats: RaceStats | None = None  # counters at the finish line
    recorded: bool = False         # handed to the recorder already
    trace: RaceTrace | None = None  # where things went wrong, if the kart's position was readable
    finish_ms: int = 0             # the race clock at the finish line, from the game
    shown: int | None = None       # the score shown at the finish line: it stays on screen unchanged

    @property
    def best_score(self) -> int:
        return self.game_delta if self.game_delta is not None else self.score

    @property
    def ok(self) -> bool:
        return self.position == 1 and self.best_score >= THREE_STAR_RACE_SCORE


class Tracker:
    """Remembers per-race results within the current cup."""

    def __init__(self) -> None:
        self.cup_key: tuple | None = None
        self.results: dict[int, RaceResult] = {}
        self.race_start_rank: dict[int, int] = {}
        self.race_start_points: dict[int, int] = {}
        self.input_bonus: int | None = None  # detected Wheel/auto-drift bonus (0/10/25/35)
        self.pace = PaceTracker()
        self.proj: list[int] = []   # recent projected finish frames, smoothed before showing
        self._proj_key = None
        self.trace = RaceTrace()
        self._trace_key: tuple | None = None
        # Events for the history recorder: ("race_done", RaceResult, cup_key),
        # ("cup_done", hidden_total, points_total, rank), ("cup_abandoned",)
        self.events: list[tuple] = []
        self.cup_closed = False
        self.game_id = ""

    def drain_events(self) -> list[tuple]:
        ev, self.events = self.events, []
        return ev

    def _flush(self, upto: int) -> None:
        """Hand finished races before `upto` to the recorder, even if the game's
        own number never showed up (e.g. the tracker started mid-race)."""
        for i in sorted(self.results):
            r = self.results[i]
            if i < upto and not r.recorded:
                r.recorded = True
                self.events.append(("race_done", r, self.cup_key))
                self._maybe_cup_done()

    def _maybe_cup_done(self) -> None:
        if self.cup_closed or not all(i in self.results and self.results[i].recorded for i in range(4)):
            return
        rs = [self.results[i] for i in range(4)]
        hidden = sum(r.best_score for r in rs)
        points = sum(race_points(r.position) for r in rs)
        self.events.append(("cup_done", hidden, points, gp_rank(hidden, points)))
        self.cup_closed = True

    def update(self, s: Snapshot) -> None:
        self.game_id = s.game_id
        key = (s.cup_id, s.engine_class, s.mirror)
        if key != self.cup_key or (s.race_number == 0 and s.stage <= 1):
            if key != self.cup_key or self.results:
                self._flush(4)
                if self.results and not self.cup_closed:
                    self.events.append(("cup_abandoned",))
                self.cup_closed = False
            self.results.clear()
            self.race_start_rank.clear()
            self.race_start_points.clear()
            self.cup_key = key
        k = s.race_number
        self._flush(k)  # earlier races of this cup that never got the game's number
        if (self.cup_key, k, s.course_id) != self._trace_key or s.stage <= 1:
            self.trace, self._trace_key = RaceTrace(), (self.cup_key, k, s.course_id)
        if s.stage == 2 and not s.finished and s.race_timer:
            self.pace.add((self.cup_key, k, s.course_id), s.race_timer, s.race_completion)
            self.trace.add(s)
        if s.stage <= 1:  # intro / countdown: (re)record the starting totals
            self.race_start_rank[k] = s.gp_rank_score
            self.race_start_points[k] = s.gp_points
            self.results.pop(k, None)
        krt = krt_frames(s.course_id, s.engine_class)
        if s.finished and krt:
            res = self.results.get(k)
            if res is None:
                st = s.stats
                base = raw_race_score(st, krt) - (10 if st.wii_wheel else 0) - (25 if st.auto_drift else 0)
                trace = self.trace.finish()
                res = self.results[k] = RaceResult(k, s.course_id, s.position,
                                                   clamp(raw_race_score(st, krt)), base,
                                                   stats=st, trace=None if trace.empty else trace)
            res.position = s.position
            if not res.finish_ms and s.finish_ms:
                res.finish_ms = s.finish_ms
            start = self.race_start_rank.get(k)
            if start is not None and s.gp_rank_score != start and res.game_delta is None:
                res.game_delta = s.gp_rank_score - start
                self._calibrate(res)
                if not res.recorded:
                    res.recorded = True
                    self.events.append(("race_done", res, self.cup_key))
                    self._maybe_cup_done()

    def steady(self, proj: int, krt: int, race: int, course: int) -> int:
        """A projected finish, kept within reason and smoothed: the median of the last few,
        so a single odd frame can't swing the number shown."""
        key = (self.cup_key, race, course)
        if key != self._proj_key:
            self._proj_key, self.proj = key, []
        proj = max(krt // 2, min(krt * 3, proj))
        self.proj = (self.proj + [proj])[-7:]
        return sorted(self.proj)[len(self.proj) // 2]

    def summary(self) -> dict | None:
        """The cup being played, for the menus: how far it got and how it ended."""
        if not self.results or self.cup_key is None:
            return None
        cup, eclass, mirror = self.cup_key
        races = [self.results.get(i) for i in range(4)]
        marks = ["ok" if r and r.ok else "fail" if r else "pending" for r in races]
        done = [r for r in races if r is not None]
        hidden = sum(r.shown if r.shown is not None else r.best_score for r in done)
        points = sum(race_points(r.position) for r in done)
        complete = len(done) == 4
        return {"cup": cup, "cls": 3 if mirror else eclass, "races": len(done), "marks": marks,
                "complete": complete, "rank": gp_rank(hidden, points) if complete else None}

    def _calibrate(self, res: RaceResult) -> None:
        """The game's own number reveals the Wheel/auto-drift bonus we can't read:
        when neither score was clamped, the difference is exactly 0, 10, 25 or 35."""
        if res.game_delta is None or not (-50 < res.game_delta < 250):
            return
        diff = res.game_delta - res.raw_base
        if diff in INPUT_BONUSES:
            self.input_bonus = diff

    def prior_failure(self, s: Snapshot) -> str | None:
        k = s.race_number
        for i in range(k):
            r = self.results.get(i)
            if r is None:
                continue
            if r.position != 1:
                return f"Race {i + 1} finished {ordinal(r.position)}"
            if r.best_score < THREE_STAR_RACE_SCORE:
                return f"Race {i + 1} scored {r.best_score}"
        # Races we didn't watch: fall back to the game's cumulative totals.
        if k > 0 and all(i not in self.results for i in range(k)):
            pts = self.race_start_points.get(k, s.gp_points)
            if pts < POINTS_FOR_WIN * k:
                return f"Lost a race ({pts} of {POINTS_FOR_WIN * k} points)"
            start = self.race_start_rank.get(k, s.gp_rank_score)
            if start < THREE_STAR_RACE_SCORE * k:
                return f"Cup is {THREE_STAR_RACE_SCORE * k - start} short"
        return None

    def totals_before(self, s: Snapshot) -> tuple[int, int]:
        """(hidden score, GP points) from the races before the current one."""
        k = s.race_number
        perf = self.race_start_rank.get(k)
        pts = self.race_start_points.get(k)
        res = self.results.get(k)
        watched = [self.results[i] for i in range(k) if i in self.results]
        if len(watched) == k:  # every earlier race seen: trust their own scores
            perf = sum(r.best_score for r in watched)
            pts = sum(race_points(r.position) for r in watched)
        if perf is None:
            perf = s.gp_rank_score - (res.game_delta if res and res.game_delta is not None else 0)
        if pts is None:
            # After the finish the game adds this race's points at some point;
            # it has if the total is more than the earlier races could give.
            pts = s.gp_points
            if s.finished and pts > POINTS_FOR_WIN * k:
                pts -= race_points(s.position)
        return perf, pts


@dataclass
class View:
    status: str = WAITING
    headline: str = ""                # big value: "+34", "1:40.37", "250"
    headline_label: str = ""          # caption beside it: "points to spare", "finish by", ...
    sub: str = ""                     # one plain sentence under it
    rank_line: str = ""               # shown only when 3 stars is no longer the outcome
    best_rank: int = 0                # 0 = 3 stars ... 7 = E (game's own scale)
    losses: list[tuple[str, int]] = field(default_factory=list)  # nonzero penalties
    bonus_total: int = 0
    cup: list[tuple[str, str]] = field(default_factory=lambda: [("pending", "")] * 4)
    cup_line: str = ""                # "Cup total before this race 416 of 500"
    header: str = ""                  # "Leaf Cup 50cc, race 2 of 4"
    course: str = ""
    details: list[str] = field(default_factory=list)  # expanded-mode lines
    source: str = ""
    position: int = 0
    finish_by: str = ""               # latest finish time that keeps 250 (HUD clock)
    pace: str = ""                    # projected finish time (HUD clock)
    slack_s: float | None = None      # seconds between projected finish and limit (+ = ahead)
    margin: int | None = None         # projected race score minus 250
    live: bool = False                # a race is running: poll fast
    course_id: int = -1
    race: int = 0                     # 1-4
    finished: bool = False            # this race is over (results screen)
    gone: bool = False                # 3 stars can't happen any more this cup
    tt: bool = False                  # a Time Trial (ttview): slack_s against tt_target
    tt_target: str = ""               # "expert 1:33.702"
    tt_flash: tuple = (0, "", "")     # (sequence, text, status): a new sequence flashes once
    menu: dict | None = None          # in the menus: what's being set up, and the cup just left (Session)

    @property
    def banner(self) -> str:
        return f"{self.headline} {self.headline_label} {self.sub}".strip()


def build_view(s: Snapshot, t: Tracker, source: str = "", tight_pts: int = 15) -> View:
    v = View(source=source)
    if not s.in_gp:
        v.sub = "Waiting for a Grand Prix"
        return v
    krt = krt_frames(s.course_id, s.engine_class)
    cls = ("Mirror" if s.mirror else CLASS_NAMES[s.engine_class]) if 0 <= s.engine_class < 3 else "?"
    cup = CUP_NAMES[s.cup_id] if 0 <= s.cup_id < len(CUP_NAMES) else "?"
    v.header = f"{cup} Cup {cls}, race {s.race_number + 1} of 4"
    v.course = course_name(s.course_id)
    v.course_id = s.course_id
    v.position = s.position
    v.race = s.race_number + 1
    v.finished = s.finished
    v.live = s.stage in (1, 2) and not s.finished

    # Cup strip: per-race hidden scores.
    for i in range(4):
        r = t.results.get(i)
        if r is not None:
            sc = r.shown if (i == s.race_number and r.shown is not None) else r.best_score
            ok = r.position == 1 and sc >= THREE_STAR_RACE_SCORE
            v.cup[i] = ("ok" if ok else "fail", str(sc))
            src = "confirmed by the game" if r.game_delta is not None else "calculated"
            v.details.append(f"Race {i + 1}, {course_name(r.course_id)}: {r.best_score} ({src})")
        elif i < s.race_number:
            v.cup[i] = ("unknown", "?")
        elif i == s.race_number:
            v.cup[i] = ("current", "")
    # One unwatched earlier race: its score is the game's running total minus the rest.
    unknown = [i for i, (st_, _) in enumerate(v.cup) if st_ == "unknown"]
    start = t.race_start_rank.get(s.race_number)
    if len(unknown) == 1 and start is not None:
        known = sum(t.results[i].best_score for i in range(s.race_number) if i in t.results)
        sc = start - known
        v.cup[unknown[0]] = ("ok" if sc >= THREE_STAR_RACE_SCORE else "fail", str(sc))

    if krt is None:
        v.status, v.headline, v.sub = WARN, "?", "No target time for this course"
        return v
    st = s.stats
    res_now = t.results.get(s.race_number)
    if s.finished and res_now is not None and res_now.stats is not None:
        st = res_now.stats   # after the finish the counters can still move: show the race as it ended
    # The score uses frameCounter, which includes the countdown; the HUD clock
    # starts at GO. Show every time on the HUD clock.
    off = st.frames - s.race_timer if s.stage == 2 and 0 < s.race_timer <= st.frames else 0
    hud = lambda f, dec=2: fmt_time(f - off, dec)  # noqa: E731
    v.losses = [(label, pts) for label, pts in (
        ("Walls", -20 * st.wall_hits),
        ("Hits", -30 * st.object_hits),
        ("Falls", -70 * st.falls),
        ("Off-road", -(st.offroad_frames // 3)),
    ) if pts]
    v.bonus_total = ((25 if st.rocket_start else 0) + 2 * st.mini_turbos + 5 * st.item_hits
                     + st.ai_bonus + (10 if st.wii_wheel else 0) + (25 if st.auto_drift else 0))
    v.details += [
        f"Race time {hud(st.frames)}, {fmt_time(st.frames_in_first, 2)} in 1st, target {hud(krt)}",
        f"Rocket start {'yes' if st.rocket_start else 'no'}, {st.mini_turbos} mini-turbos, "
        f"{st.item_hits} item hits, AI bonus {st.ai_bonus}",
    ]
    perf_before, pts_before = t.totals_before(s)
    remaining = 3 - s.race_number
    if s.race_number:
        v.cup_line = (f"Before this race: {perf_before} of {THREE_STAR_RACE_SCORE * s.race_number} "
                      f"hidden, {pts_before} of {POINTS_FOR_WIN * s.race_number} points")
    first = s.position in (0, 1)

    settled = True
    if s.finished:
        raw = raw_race_score(st, krt)
        res = t.results.get(s.race_number)
        score = res.best_score if res else clamp(raw)
        if res is not None:   # what showed at the finish line stays: no jump when the game's number lands
            if res.shown is None:
                res.shown = score
            score = res.shown
        v.headline, v.headline_label = str(score), "of 250"
        confirmed = res is not None and res.game_delta is not None and res.game_delta == score
        if s.position != 1:
            v.status, v.sub = BEHIND, f"Finished {ordinal(s.position)}, a 3-star cup needs every win"
        elif score < THREE_STAR_RACE_SCORE:
            v.status, v.sub = BEHIND, f"{THREE_STAR_RACE_SCORE - score} points short this race"
        else:
            v.status, v.sub = OK, "Race secured" + (", confirmed by the game" if confirmed else "")
        this_perf = score
    else:
        lf = latest_finish_frame(st, krt)
        proj = None
        if s.stage == 2:
            race_proj = (t.pace.project(s.race_timer, s.race_completion, s.lap_count)
                         if t.pace.key == (t.cup_key, s.race_number, s.course_id) and s.race_timer else None)
            if race_proj is None:  # not enough recent history yet: whole-race average
                race_proj = projected_finish_frame(s.race_timer or st.frames, t.pace.completion(s.race_completion),
                                                   s.lap_count)
            if race_proj is not None:
                proj = t.steady(race_proj + (off if s.race_timer else 0), krt, s.race_number, s.course_id)
        v.finish_by = hud(lf) if lf is not None else ""
        if proj is None:
            # Not enough of the race done to project a pace yet.
            v.headline, v.headline_label = (v.finish_by, "finish by") if lf else ("", "")
            v.sub = "Pace shows partway into lap 1"
            v.status = OK if first or s.stage < 2 else WARN
            this_perf = THREE_STAR_RACE_SCORE if lf else clamp(raw_race_score(st, krt))
            settled = False  # start-of-race shuffle: don't judge position yet
        else:
            proj_score = projected_score(st, krt, proj, stay_first=first)
            margin = proj_score - THREE_STAR_RACE_SCORE
            v.margin, v.pace = margin, hud(proj, 1)
            v.slack_s = round((lf - proj) / FPS, 1) if lf is not None else round(-(proj - st.frames) / FPS, 1)
            v.headline = f"{margin:+d}"
            v.headline_label = "points to spare" if margin >= 0 else "points short"
            v.sub = (f"On pace for {v.pace}, limit {v.finish_by}" if lf is not None
                     else f"On pace for {v.pace}, 250 is out of reach")
            v.status = BEHIND if margin < 0 else (OK if margin >= tight_pts and first else WARN)
            this_perf = clamp(proj_score)
            settled = True
        if not first and s.stage == 2:
            v.sub = f"You're {ordinal(s.position)}, get back to 1st"

    # Final rank: the game's own formula, with the remaining races assumed perfect.
    best = gp_rank(perf_before + this_perf + THREE_STAR_RACE_SCORE * remaining,
                   pts_before + race_points((s.position or 1) if settled else 1)
                   + POINTS_FOR_WIN * remaining)
    v.best_rank = best
    fail = t.prior_failure(s)
    v.gone = bool(fail) or (not s.finished and s.stage == 2 and latest_finish_frame(st, krt) is None)
    if fail:
        v.rank_line = f"{fail}, best now {RANK_NAMES[best]}"
    elif best:
        v.rank_line = (f"Best now {RANK_NAMES[best]}" if s.finished
                       else f"At this pace the cup ends at {RANK_NAMES[best]}")
    elif s.finished and s.race_number == 3:
        v.status, v.headline, v.headline_label, v.sub = DONE, "3 stars", "", "Cup complete"
    return v


class Session:
    """Owns the Dolphin connection; poll() never raises and is cheap to call."""

    RETRY_S = 2.0  # how often to look for Dolphin / a booted game

    def __init__(self, wii_wheel: bool = False, auto_drift: bool = False, recorder=None) -> None:
        self.tight_pts = 15     # overlay option: under this many points to spare is yellow
        self.recorder = recorder  # history.Recorder, or None to keep nothing
        self.dolphin = Dolphin()
        self.game = Game(self.dolphin, wii_wheel, auto_drift)
        self.tracker = Tracker()
        self._manual_input = wii_wheel or auto_drift
        self._next_hook = 0.0
        self._idle = View(sub="Waiting for Dolphin")
        self.history_error = ""
        self.last_error = ""   # the latest problem reading Dolphin, for the setup guide and bug reports
        self.game_id = ""
        self.speed = SpeedMeter()  # how fast the game really runs, race by race
        self.speeds: list[tuple] = []  # finished races: (course_id, race_number, Speed), drained by the app
        from . import ttview
        self.tt = ttview.TTTracker()
        self.tt_best: dict[int, int] = {}  # course id -> best Time Trial ms from the save, set by the app
        self._in_menu = False
        self._menu_since: float | None = None
        self._last_cup: dict | None = None   # the cup the player last left, shown for a while in the menus
        self._last_cup_at = 0.0

    def mini_turbo(self):
        """The drift's mini-turbo charge (game.MiniTurbo) for the overlay's fast meter, or None.
        One 6-byte read; never raises, so a bad read only blanks the meter until the next poll."""
        if not self.dolphin.hooked:
            return None
        try:
            return self.game.mini_turbo()
        except Exception:
            return None

    def poll(self) -> View:
        d = self.dolphin
        try:
            if not d.hooked:
                if time.monotonic() < self._next_hook:
                    return self._idle
                self._next_hook = time.monotonic() + self.RETRY_S
                d.hook()
                self.game.invalidate()
                self.game_id = ""
                _log.info("attached to Dolphin (pid %s, %s)", d.pid, d.method)
            if not self.game_id.strip():  # the ID is blank until the game has booted
                self._read_game_id()
            snap = self.game.snapshot()
            region = REGION_NAMES.get(snap.game_id, snap.game_id)
            if snap.in_menu:
                return self._menu(snap)
            if self._menu_since is not None and not self._in_menu:   # how long loads take, to tune the holds
                _log.info("race objects were gone %.1f s (a load)", time.monotonic() - self._menu_since)
            self._in_menu, self._menu_since = False, None
            if snap.in_tt:  # Time Trials leave the Grand Prix cup alone
                from . import ttview
                self.tt.update(snap, self.tt_best)
                return ttview.build(snap, self.tt, f"{region}, pid {d.pid}, {d.method}")
            self.tracker.update(snap)
            self._measure(snap)
            events = self.tracker.drain_events()
            if events and self.recorder is not None:
                try:
                    self.recorder.handle(events, snap.game_id)
                except Exception as e:  # history must never break the overlay
                    self.history_error = f"{type(e).__name__}: {e}"
                    _log.exception("could not save race history")
            if self.tracker.input_bonus is not None and not self._manual_input:
                self.game.wii_wheel, self.game.auto_drift = INPUT_BONUSES[self.tracker.input_bonus]
            return build_view(snap, self.tracker, f"{region}, pid {d.pid}, {d.method}", self.tight_pts)
        except InvalidPointer:
            self.game.invalidate()
            return View(sub="Not in a race")
        except DolphinError as e:
            d.unhook()
            self._problem(str(e))
            self._idle = View(sub="Waiting for Dolphin", details=[str(e)])
            return self._idle
        except Exception as e:  # never kill the UI
            d.unhook()
            self._problem(f"{type(e).__name__}: {e}", exc=True)
            self._idle = View(sub="Something went wrong reading the game",
                              details=[f"{type(e).__name__}: {e}"])
            return self._idle

    MENU_HOLD_S = 1.5        # the race objects are gone this long: it's the menus, not a scene change
    MENU_HOLD_CUP_S = 6.0    # mid-cup, the load between two races looks the same: wait a little longer

    def _menu(self, s: Snapshot) -> View:
        """The menus: what the player is choosing, and (for a while) how the cup just left went.
        Between Grand Prix races the race objects vanish too, so a short gap is a loading screen."""
        now = time.monotonic()
        if self._menu_since is None:
            self._menu_since = now
        summary = self.tracker.summary()
        mid_cup = bool(summary and not summary["complete"])
        if now - self._menu_since < (self.MENU_HOLD_CUP_S if mid_cup else self.MENU_HOLD_S):
            return View(sub="Loading")   # the overlay keeps what it showed
        if not self._in_menu:   # just came out of a race
            self._in_menu = True
            tr = self.tracker
            if tr.results and not tr.cup_closed:   # quit mid-cup: the cup is over, history says so now
                tr._flush(4)
                if not tr.cup_closed:   # (a 4th race flushed now may have completed it)
                    tr.events.append(("cup_abandoned",))
                tr.cup_closed = True
                events = tr.drain_events()
                if self.recorder is not None:
                    try:
                        self.recorder.handle(events, s.game_id)
                    except Exception:
                        _log.exception("couldn't record the cup you left")
            if summary:
                self._last_cup, self._last_cup_at = summary, now
        m = {k: getattr(s, "menu_" + k) for k in ("mode", "class", "mirror", "cup", "course", "character", "vehicle")}
        if m != getattr(self, "_menu_logged", None):   # what the menus read as, once per change (bug reports)
            self._menu_logged = dict(m)
            _log.info("menu: %s", m)
        m["last"], m["last_age"] = self._last_cup, time.monotonic() - self._last_cup_at if self._last_cup else None
        return View(sub="In the menus", menu=m)

    def _measure(self, s: Snapshot) -> None:
        if s.in_gp and s.stage == 2 and not s.finished and s.race_timer:
            self.speed.add((self.tracker.cup_key, s.race_number, s.course_id), time.monotonic(), s.race_timer)
        elif self.speed.samples:
            key = self.speed.key
            result = self.speed.finish()
            if result and key:
                self.speeds.append((key[2], key[1], result))

    def _problem(self, msg: str, exc: bool = False) -> None:
        """Remember the latest error and log it once (not every retry)."""
        if msg != self.last_error:
            self.last_error = msg
            (_log.exception if exc else _log.info)("dolphin: %s", msg)

    def _read_game_id(self) -> None:
        try:
            gid = self.dolphin.game_id().strip()
        except DolphinError:
            return
        if gid and gid != self.game_id:
            self.game_id = gid
            _log.info("game detected: %s", gid)
