"""The data behind a course map in the stats window: your driving line, where
each mistake happened, and the spots where they pile up."""
from __future__ import annotations

from .krt import course_name
from .trace import LABEL, describe, hotspots
from .ttlines import LABELS

MAX_EVENTS = 800
OUTLINE_POINTS = 64


def outline(path: list, n: int = OUTLINE_POINTS) -> list:
    """A course's shape for the page's track art: one lap of a recorded driving line,
    resampled to n points evenly spaced along it, in whole numbers.
    The line covers three laps; lap 1 ends where it first comes back close to the start."""
    if len(path) < 8:
        return []
    xs, zs = [p[0] for p in path], [p[1] for p in path]
    span = max(max(xs) - min(xs), max(zs) - min(zs)) or 1
    sx, sz = path[0]
    end = len(path)
    for i in range(len(path) // 6, len(path)):  # skip the start itself
        if (path[i][0] - sx) ** 2 + (path[i][1] - sz) ** 2 < (span * 0.04) ** 2:
            end = i + 1
            break
    lap = path[:end]
    seg = [((lap[i + 1][0] - lap[i][0]) ** 2 + (lap[i + 1][1] - lap[i][1]) ** 2) ** 0.5 for i in range(len(lap) - 1)]
    total = sum(seg)
    if total <= 0:
        return []
    out, i, run = [], 0, 0.0
    for k in range(n):
        target = total * k / n
        while i < len(seg) - 1 and run + seg[i] < target:
            run += seg[i]
            i += 1
        f = (target - run) / seg[i] if seg[i] else 0.0
        out.append([round(lap[i][0] + (lap[i + 1][0] - lap[i][0]) * f), round(lap[i][1] + (lap[i + 1][1] - lap[i][1]) * f)])
    return out


def racing_runs(history, course: int, mirror: bool = False) -> list[dict]:
    """The 3D map's runs on a course, fastest first, each {"id", "kind", "label", "ms", "at",
    "path", "events", "show"}. Shown at first: your best, the fastest staff ghost you've raced
    and the fastest other ghost (a world record when the game says so)."""
    runs = history.tt_runs(course, mirror)
    shown = set()
    for group in (("you",), ("expert", "staff"), ("wr", "ghost")):
        best = next((r for r in runs if r["kind"] in group), None)   # fastest first already
        if best:
            shown.add(best["id"])
    best_you = next((r["id"] for r in runs if r["kind"] == "you"), None)
    for r in runs:
        r["show"] = r["id"] in shown
        r["label"] = "Your best" if r["id"] == best_you else LABELS[r["kind"]]
    return runs


def build(history, course: int, mirror: bool = False, races: int = 30) -> dict:
    rows = history.traces(course, mirror, limit=races)
    out = {"course": course_name(course), "course_id": course, "mirror": mirror, "range": races,
           "races": len(rows), "path": [], "events": [], "hotspots": [], "totals": {}, "bounds": None,
           "runs": racing_runs(history, course, mirror)}
    if not rows:
        return out
    path = rows[0][0]   # newest race: the outline
    evs = [e for _, es in rows for e in es]
    xs = [p[0] for p in path] + [e.x for e in evs]
    zs = [p[1] for p in path] + [e.z for e in evs]
    totals: dict[str, int] = {}
    counts: dict[str, int] = {}
    for e in evs:
        totals[e.kind] = totals.get(e.kind, 0) + e.points
        counts[e.kind] = counts.get(e.kind, 0) + (1 if e.kind in ("offroad", "first") else e.count)
    spots = hotspots([es for _, es in rows])
    out.update(
        path=path,
        events=[e.as_list() for e in evs[:MAX_EVENTS]],
        bounds=[min(xs), min(zs), max(xs), max(zs)],
        totals={k: {"label": LABEL[k], "points": totals[k], "count": counts[k]} for k in totals},
        hotspots=[{"x": round(h.x), "z": round(h.z), "points": h.points, "main": h.main, "label": LABEL[h.main],
                   "events": h.events, "races": h.races, "lap": h.lap, "text": describe(h, len(rows))}
                  for h in spots if h.points > 0 or h.main == "first"],
    )
    return out
