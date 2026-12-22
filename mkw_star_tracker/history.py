"""Race and cup history in SQLite (stdlib). Writes happen only when a race or a
cup ends, never while racing."""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cups (
    id INTEGER PRIMARY KEY,
    started_at REAL NOT NULL,
    ended_at REAL,
    game_id TEXT,
    license_name TEXT,
    cup INTEGER NOT NULL,
    engine_class INTEGER NOT NULL,
    mirror INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'playing',      -- playing | complete | abandoned
    hidden_total INTEGER,
    points_total INTEGER,
    final_rank INTEGER                           -- 0 = 3 stars .. 7 = E
);
CREATE TABLE IF NOT EXISTS races (
    id INTEGER PRIMARY KEY,
    cup_id INTEGER NOT NULL REFERENCES cups(id),
    race_number INTEGER NOT NULL,
    course INTEGER NOT NULL,
    finished_at REAL NOT NULL,
    position INTEGER,
    points INTEGER,
    hidden_calc INTEGER,
    hidden_game INTEGER,
    race_frames INTEGER,
    frames_in_first INTEGER,
    walls INTEGER, hits INTEGER, falls INTEGER, offroad_frames INTEGER,
    mini_turbos INTEGER, item_hits INTEGER, rocket INTEGER, ai_bonus INTEGER,
    UNIQUE (cup_id, race_number)
);
CREATE INDEX IF NOT EXISTS races_course ON races(course);
-- where things went wrong: a thinned driving line and placed events, per race
CREATE TABLE IF NOT EXISTS race_traces (
    cup_id INTEGER NOT NULL REFERENCES cups(id),
    race_number INTEGER NOT NULL,
    course INTEGER NOT NULL,
    engine_class INTEGER NOT NULL,
    mirror INTEGER NOT NULL DEFAULT 0,
    finished_at REAL NOT NULL,
    path TEXT NOT NULL,      -- JSON [[x, z], ...]
    events TEXT NOT NULL,    -- JSON [[kind, x, z, lap, points, count], ...]
    PRIMARY KEY (cup_id, race_number)
);
CREATE INDEX IF NOT EXISTS race_traces_course ON race_traces(course, mirror);
-- the 3D map's Time Trial runs: yours (the latest 20 per course and your best) and each ghost raced
CREATE TABLE IF NOT EXISTS tt_runs (
    id INTEGER PRIMARY KEY,
    course INTEGER NOT NULL,
    mirror INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL,      -- you | staff | expert | wr | ghost
    finish_ms INTEGER NOT NULL,
    recorded_at REAL NOT NULL,
    path TEXT NOT NULL,      -- JSON [[x, y, z, frame], ...] (frame = race clock; missing in 1.13.0 lines)
    events TEXT NOT NULL DEFAULT '[]'   -- JSON [[frame, "mt" | "smt", x, y, z], ...]
);
CREATE INDEX IF NOT EXISTS tt_runs_course ON tt_runs(course, mirror);
-- 1.13.0 kept one line per kind here; moved into tt_runs when the history opens
CREATE TABLE IF NOT EXISTS tt_lines (
    course INTEGER NOT NULL,
    mirror INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL,
    finish_ms INTEGER NOT NULL,
    recorded_at REAL NOT NULL,
    path TEXT NOT NULL,      -- JSON [[x, y, z], ...]
    PRIMARY KEY (course, mirror, kind)
);
CREATE TABLE IF NOT EXISTS race_speed (
    finished_at REAL NOT NULL,
    course INTEGER, race_number INTEGER,
    avg REAL, worst REAL, slow_share REAL, dips INTEGER, seconds REAL
);
"""


@dataclass
class RaceRow:
    race_number: int
    course: int
    position: int
    points: int
    hidden_calc: int
    hidden_game: int | None
    race_frames: int
    frames_in_first: int
    walls: int
    hits: int
    falls: int
    offroad_frames: int
    mini_turbos: int
    item_hits: int
    rocket: bool
    ai_bonus: int
    finish_ms: int = 0       # the race clock at the finish, as the game shows it (0 on races before 1.7)

    @property
    def hidden(self) -> int:
        return self.hidden_game if self.hidden_game is not None else self.hidden_calc


@dataclass
class CupSummary:
    id: int
    started_at: float
    cup: int
    engine_class: int
    mirror: bool
    status: str
    final_rank: int | None
    hidden_total: int | None
    points_total: int | None
    races: list[RaceRow]


@dataclass
class CourseStats:
    course: int
    engine_class: int
    races: int
    best: int
    average: float
    share_250: float            # 0..1
    avg_loss: dict[str, float]  # per category, points lost per race


class History:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(races)")}
        if "finish_ms" not in cols:   # added in 1.7
            self.db.execute("ALTER TABLE races ADD COLUMN finish_ms INTEGER")
        move_tt_lines(self.db)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # ---------- writes ----------
    def start_cup(self, cup: int, engine_class: int, mirror: bool, game_id: str = "",
                  license_name: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO cups (started_at, game_id, license_name, cup, engine_class, mirror) "
            "VALUES (?, ?, ?, ?, ?, ?)", (time.time(), game_id, license_name, cup, engine_class, int(mirror)))
        self.db.commit()
        return cur.lastrowid

    def add_race(self, cup_id: int, r: RaceRow) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO races (cup_id, race_number, course, finished_at, position, points, "
            "hidden_calc, hidden_game, race_frames, frames_in_first, walls, hits, falls, offroad_frames, "
            "mini_turbos, item_hits, rocket, ai_bonus, finish_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cup_id, r.race_number, r.course, time.time(), r.position, r.points, r.hidden_calc,
             r.hidden_game, r.race_frames, r.frames_in_first, r.walls, r.hits, r.falls,
             r.offroad_frames, r.mini_turbos, r.item_hits, int(r.rocket), r.ai_bonus, r.finish_ms or None))
        self.db.commit()

    def add_trace(self, cup_id: int, race_number: int, course: int, engine_class: int, mirror: bool,
                  trace) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO race_traces (cup_id, race_number, course, engine_class, mirror, finished_at, "
            "path, events) VALUES (?,?,?,?,?,?,?,?)",
            (cup_id, race_number, course, engine_class, int(mirror), time.time(),
             json.dumps(trace.path, separators=(",", ":")),
             json.dumps([e.as_list() for e in trace.events], separators=(",", ":"))))
        self.db.commit()

    def traces(self, course: int, mirror: bool = False, engine_class: int | None = None,
               limit: int = 30) -> list[tuple[list, list]]:
        """The latest races on a course that have a map: [(path, [Event, ...]), ...], newest first.
        50cc, 100cc and 150cc share a layout; Mirror is its own map."""
        from .trace import Event
        q, args = "SELECT path, events FROM race_traces WHERE course = ? AND mirror = ?", [course, int(mirror)]
        if engine_class is not None:
            q += " AND engine_class = ?"
            args.append(engine_class)
        q += " ORDER BY finished_at DESC LIMIT ?"
        args.append(limit)
        out = []
        for r in self.db.execute(q, args).fetchall():
            try:
                out.append((json.loads(r["path"]), [Event.from_list(e) for e in json.loads(r["events"])]))
            except (ValueError, IndexError, TypeError):
                continue
        return out

    def add_tt_run(self, course: int, mirror: bool, kind: str, finish_ms: int, path: list,
                   events: list = (), recorded_at: float | None = None) -> bool:
        """Keep a Time Trial run for the 3D map. A ghost is kept once (the same ghost raced again
        replaces it only if recorded further: you may have finished ahead of it); your own runs
        are kept up to KEEP_RUNS per course, plus your fastest. True if kept."""
        return add_tt_run(self.db, course, mirror, kind, finish_ms, path, events, recorded_at)

    def tt_runs(self, course: int, mirror: bool = False) -> list[dict]:
        """Every kept run on a course, fastest first: {"id", "kind", "ms", "at", "path", "events"}."""
        out = []
        for r in self.db.execute("SELECT id, kind, finish_ms, recorded_at, path, events FROM tt_runs "
                                 "WHERE course = ? AND mirror = ? ORDER BY finish_ms, recorded_at",
                                 (course, int(mirror))):
            try:
                out.append({"id": r[0], "kind": r[1], "ms": r[2], "at": r[3],
                            "path": json.loads(r[4]), "events": json.loads(r[5])})
            except ValueError:
                continue
        return out

    def outlines(self) -> dict[str, list]:
        """"course" or "course m" (Mirror) -> that course's shape from your latest race on it."""
        from .coursemap import outline
        out = {}
        for r in self.db.execute(
                "SELECT course, mirror, path FROM race_traces t WHERE finished_at = "
                "(SELECT MAX(finished_at) FROM race_traces u WHERE u.course = t.course AND u.mirror = t.mirror)"):
            try:
                pts = outline(json.loads(r["path"]))
            except (ValueError, TypeError, IndexError):
                continue
            if pts:
                out[f"{r['course']}{' m' if r['mirror'] else ''}"] = pts
        return out

    def add_speed(self, course: int, race_number: int, speed) -> None:
        self.db.execute("INSERT INTO race_speed VALUES (?,?,?,?,?,?,?,?)",
                        (time.time(), course, race_number, speed.avg, speed.worst, speed.slow_share,
                         speed.dips, speed.seconds))
        self.db.commit()

    def speeds(self, limit: int = 10) -> list[dict]:
        """The latest races' speed, newest first."""
        return [{"at": r[0], "course": r[1], "avg": round(r[2], 1), "worst": round(r[3], 1),
                 "slow_share": round(r[4], 1), "dips": r[5]}
                for r in self.db.execute("SELECT finished_at, course, avg, worst, slow_share, dips FROM race_speed "
                                         "ORDER BY finished_at DESC LIMIT ?", (limit,))]

    def mapped_courses(self) -> dict[tuple[int, bool], int]:
        """(course, mirror) -> races with a map."""
        return {(r[0], bool(r[1])): r[2] for r in self.db.execute(
            "SELECT course, mirror, COUNT(*) FROM race_traces GROUP BY course, mirror")}

    def finish_cup(self, cup_id: int, status: str, hidden_total: int | None = None,
                   points_total: int | None = None, final_rank: int | None = None) -> None:
        self.db.execute(
            "UPDATE cups SET ended_at = ?, status = ?, hidden_total = ?, points_total = ?, final_rank = ? "
            "WHERE id = ?", (time.time(), status, hidden_total, points_total, final_rank, cup_id))
        self.db.commit()

    # ---------- reads ----------
    def _races(self, cup_id: int) -> list[RaceRow]:
        rows = self.db.execute(
            "SELECT race_number, course, position, points, hidden_calc, hidden_game, race_frames, "
            "frames_in_first, walls, hits, falls, offroad_frames, mini_turbos, item_hits, rocket, ai_bonus, "
            "COALESCE(finish_ms, 0) finish_ms FROM races WHERE cup_id = ? ORDER BY race_number", (cup_id,)).fetchall()
        return [RaceRow(**dict(r)) for r in rows]

    def recent_cups(self, limit: int = 20, cup: int | None = None,
                    engine_class: int | None = None) -> list[CupSummary]:
        q, args = "SELECT * FROM cups WHERE 1=1", []
        if cup is not None:
            q += " AND cup = ?"
            args.append(cup)
        if engine_class is not None:
            q += " AND engine_class = ?"
            args.append(engine_class)
        q += " AND EXISTS (SELECT 1 FROM races WHERE races.cup_id = cups.id)"
        q += " ORDER BY started_at DESC LIMIT ?"
        args.append(limit)
        return [CupSummary(r["id"], r["started_at"], r["cup"], r["engine_class"], bool(r["mirror"]),
                           r["status"], r["final_rank"], r["hidden_total"], r["points_total"],
                           self._races(r["id"]))
                for r in self.db.execute(q, args).fetchall()]

    def course_stats(self, engine_class: int | None = None, min_races: int = 1) -> list[CourseStats]:
        q = ("SELECT r.course, c.engine_class, COUNT(*) n, "
             "MAX(COALESCE(r.hidden_game, r.hidden_calc)) best, "
             "AVG(COALESCE(r.hidden_game, r.hidden_calc)) avg, "
             "AVG(COALESCE(r.hidden_game, r.hidden_calc) >= 250) share, "
             "AVG(r.walls) * 20 walls, AVG(r.hits) * 30 hits, AVG(r.falls) * 70 falls, "
             "AVG(r.offroad_frames / 3) offroad "
             "FROM races r JOIN cups c ON c.id = r.cup_id")
        args = []
        if engine_class is not None:
            q += " WHERE c.engine_class = ?"
            args.append(engine_class)
        q += " GROUP BY r.course, c.engine_class HAVING n >= ? ORDER BY avg ASC"
        args.append(min_races)
        return [CourseStats(r["course"], r["engine_class"], r["n"], r["best"], r["avg"], r["share"],
                            {"Walls": r["walls"], "Hits": r["hits"], "Falls": r["falls"],
                             "Off-road": r["offroad"]})
                for r in self.db.execute(q, args).fetchall()]

    def all_races(self) -> list[tuple[int, bool, RaceRow]]:
        """Every race with its class and mirror flag, for numbers the stats query can't do in SQL."""
        rows = self.db.execute(
            "SELECT c.engine_class, c.mirror, r.race_number, r.course, r.position, r.points, r.hidden_calc, "
            "r.hidden_game, r.race_frames, r.frames_in_first, r.walls, r.hits, r.falls, r.offroad_frames, "
            "r.mini_turbos, r.item_hits, r.rocket, r.ai_bonus, COALESCE(r.finish_ms, 0) finish_ms "
            "FROM races r JOIN cups c ON c.id = r.cup_id").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            cls, mirror = d.pop("engine_class"), bool(d.pop("mirror"))
            out.append((cls, mirror, RaceRow(**d)))
        return out

    def race_seconds(self) -> float:
        """Time spent racing in the races logged here (race clock, finish line to finish line)."""
        r = self.db.execute("SELECT COALESCE(SUM(race_frames), 0) FROM races").fetchone()
        return (r[0] or 0) / 60.0

    def totals(self) -> dict:
        r = self.db.execute(
            "SELECT (SELECT COUNT(*) FROM races) races, "
            "(SELECT COUNT(*) FROM cups WHERE status = 'complete') cups, "
            "(SELECT COUNT(*) FROM cups WHERE status = 'complete' AND final_rank = 0) three_star, "
            "(SELECT COUNT(*) FROM races WHERE COALESCE(hidden_game, hidden_calc) >= 250 "
            "AND position = 1) perfect").fetchone()
        return dict(r)


KEEP_RUNS = 20   # your own Time Trial runs kept per course (and your fastest, always)


def add_tt_run(db, course, mirror, kind, finish_ms, path, events=(), recorded_at=None) -> bool:
    """History.add_tt_run on a bare connection (also used when merging another PC's history)."""
    js = lambda v: json.dumps([list(p) for p in v], separators=(",", ":"))   # noqa: E731
    if kind != "you":
        row = db.execute("SELECT id, path FROM tt_runs WHERE course = ? AND mirror = ? AND kind = ? AND finish_ms = ?",
                         (course, int(mirror), kind, finish_ms)).fetchone()
        if row is not None:
            if len(path) <= len(json.loads(row[1])):
                return False
            db.execute("DELETE FROM tt_runs WHERE id = ?", (row[0],))
    elif recorded_at is not None and db.execute(
            "SELECT 1 FROM tt_runs WHERE course = ? AND mirror = ? AND kind = 'you' AND recorded_at = ?",
            (course, int(mirror), recorded_at)).fetchone():
        return False   # this very run is here already (a history merged twice)
    db.execute("INSERT INTO tt_runs (course, mirror, kind, finish_ms, recorded_at, path, events) VALUES (?,?,?,?,?,?,?)",
               (course, int(mirror), kind, finish_ms, time.time() if recorded_at is None else recorded_at,
                js(path), js(events)))
    if kind == "you":   # the latest KEEP_RUNS and the fastest stay
        db.execute("DELETE FROM tt_runs WHERE course = ? AND mirror = ? AND kind = 'you' AND id NOT IN ("
                   "SELECT id FROM tt_runs WHERE course = ? AND mirror = ? AND kind = 'you' "
                   "ORDER BY recorded_at DESC LIMIT ?) AND id != (SELECT id FROM tt_runs WHERE course = ? "
                   "AND mirror = ? AND kind = 'you' ORDER BY finish_ms, recorded_at LIMIT 1)",
                   (course, int(mirror), course, int(mirror), KEEP_RUNS, course, int(mirror)))
    db.commit()
    return True


def move_tt_lines(db, src=None) -> None:
    """Lines kept by 1.13.0 (table tt_lines, one per kind) become runs. From `src` (another PC's
    history being merged) or from db's own table, which is then emptied."""
    src = src or db
    try:
        rows = src.execute("SELECT course, mirror, kind, finish_ms, recorded_at, path FROM tt_lines").fetchall()
    except sqlite3.OperationalError:
        return
    for c, m, k, ms, at, path in rows:
        try:
            pts = json.loads(path)
        except ValueError:
            continue
        if not db.execute("SELECT 1 FROM tt_runs WHERE course = ? AND mirror = ? AND kind = ? AND finish_ms = ?",
                          (c, m, k, ms)).fetchone():
            add_tt_run(db, c, bool(m), k, ms, pts, (), at)
    if src is db:
        db.execute("DELETE FROM tt_lines")


class Recorder:
    """Turns Tracker events into history rows. One DB cup per cup played."""

    def __init__(self, history: History, license_name=lambda: "") -> None:
        self.h = history
        self.license_name = license_name
        self.cup_id: int | None = None
        self.cup_key: tuple | None = None
        self.hidden = 0
        self.points = 0

    def _close(self, status: str, **kw) -> None:
        if self.cup_id is not None:
            self.h.finish_cup(self.cup_id, status, **kw)
        self.cup_id = self.cup_key = None
        self.hidden = self.points = 0

    def handle(self, events: list[tuple], game_id: str = "") -> None:
        from .view import race_points  # avoid an import cycle
        for ev in events:
            kind = ev[0]
            if kind == "race_done":
                res, key = ev[1], ev[2]
                if key != self.cup_key:
                    if self.cup_id is not None:
                        self._close("abandoned", hidden_total=self.hidden, points_total=self.points)
                    cup, eclass, mirror = key
                    self.cup_id = self.h.start_cup(cup, eclass, mirror, game_id, self.license_name())
                    self.cup_key = key
                st = res.stats
                pts = race_points(res.position)
                self.hidden += res.best_score
                self.points += pts
                self.h.add_race(self.cup_id, RaceRow(
                    race_number=res.race_number, course=res.course_id, position=res.position,
                    points=pts, hidden_calc=res.score, hidden_game=res.game_delta,
                    race_frames=st.frames if st else 0, frames_in_first=st.frames_in_first if st else 0,
                    walls=st.wall_hits if st else 0, hits=st.object_hits if st else 0,
                    falls=st.falls if st else 0, offroad_frames=st.offroad_frames if st else 0,
                    mini_turbos=st.mini_turbos if st else 0, item_hits=st.item_hits if st else 0,
                    rocket=bool(st and st.rocket_start), ai_bonus=st.ai_bonus if st else 0,
                    finish_ms=res.finish_ms))
                if res.trace is not None:
                    cup, eclass, mirror = key
                    self.h.add_trace(self.cup_id, res.race_number, res.course_id, eclass, mirror, res.trace)
            elif kind == "tt_run":
                self.h.add_tt_run(*ev[1:])
            elif kind == "cup_done":
                self._close("complete", hidden_total=ev[1], points_total=ev[2], final_rank=ev[3])
            elif kind == "cup_abandoned":
                self._close("abandoned", hidden_total=self.hidden, points_total=self.points)
