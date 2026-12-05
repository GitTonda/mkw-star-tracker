"""The data behind a course map in the stats window: your driving line, where
each mistake happened, and the spots where they pile up."""
from __future__ import annotations

from .krt import course_name
from .trace import LABEL, describe, hotspots

MAX_EVENTS = 800


def build(history, course: int, mirror: bool = False, races: int = 30) -> dict:
    rows = history.traces(course, mirror, limit=races)
    out = {"course": course_name(course), "course_id": course, "mirror": mirror, "range": races,
           "races": len(rows), "path": [], "events": [], "hotspots": [], "totals": {}, "bounds": None}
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
