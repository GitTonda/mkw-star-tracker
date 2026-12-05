"""Coaching helpers for the stats page: the next cup to chase and milestone badges.

Pure functions, no I/O. Inputs are the objects the rest of the app already has:
a savefile.License, History.recent_cups() and History.course_stats().
"""
from __future__ import annotations

from .krt import course_name
from .savefile import CLASSES, CUPS, RANKS

# Retail cup line-ups by course id; cup index 0..7 matches savefile.CUPS.
CUP_COURSES: tuple[tuple[int, int, int, int], ...] = (
    (8, 1, 2, 4),       # Mushroom
    (0, 5, 6, 7),       # Flower
    (9, 15, 11, 3),     # Star
    (14, 10, 12, 13),   # Special
    (16, 20, 25, 26),   # Shell
    (27, 31, 23, 18),   # Banana
    (21, 30, 29, 17),   # Leaf
    (24, 22, 19, 28),   # Lightning
)

TARGET = 250  # hidden score needed in every race for 3 stars

# CourseStats.avg_loss key -> (label, advice)
_LEAKS = {
    "Off-road": ("off-road", "Stay on the track and this cup is yours."),
    "Walls": ("walls", "Take the corners a little wider and this cup is yours."),
    "Hits": ("obstacle hits", "Give the hazards more room and this cup is yours."),
    "Falls": ("falls", "Ease off near the edges and this cup is yours."),
}


def cup_class(c) -> int:
    """Save-file class index (0..3) for a CupSummary; mirror is its own class."""
    return 3 if c.mirror else c.engine_class


def cup_name(cls: int, cup: int) -> str:
    return f"{CUPS[cup]} Cup {CLASSES[cls]}"


def _clean(r) -> bool:
    return r.hidden >= TARGET and r.position == 1


def _attempt_score(c) -> tuple[int, int]:
    """(races at 250 in 1st, total shortfall below 250) for one cup attempt."""
    clean = sum(1 for r in c.races if _clean(r))
    short = sum(max(0, TARGET - r.hidden) for r in c.races)
    return clean, short


def _chronological(history_cups) -> list:
    return sorted(history_cups, key=lambda c: c.started_at)


# ---------------------------------------------------------------- next target

def next_target(license, history_cups, course_stats) -> dict | None:
    """The cup closest to 3 stars that isn't 3 stars yet, with one concrete tip.

    Returns None when every cup is already 3 stars (or there is nothing to go on).
    """
    history_cups = list(history_cups or [])
    saved = {}
    if license is not None:
        for rec in license.cups:
            saved[(rec.engine_class, rec.cup)] = rec

    # Best attempt per (class, cup) and how recently each class was played.
    best: dict[tuple[int, int], tuple[int, int, object]] = {}
    class_recency: dict[int, int] = {}
    for i, c in enumerate(sorted(history_cups, key=lambda c: -c.started_at)):
        key = (cup_class(c), c.cup)
        class_recency.setdefault(key[0], i)
        if not c.races:
            continue
        clean, short = _attempt_score(c)
        if key not in best or (-clean, short) < (-best[key][0], best[key][1]):
            best[key] = (clean, short, c)

    keys = set(saved) | set(best)
    candidates = []
    for key in keys:
        rec = saved.get(key)
        if rec is not None and rec.three_stars:
            continue
        saved_rank = rec.rank if rec is not None and rec.completed else None
        clean, short, _ = best.get(key, (-1, float("inf"), None))
        sort_key = (
            saved_rank if saved_rank is not None else len(RANKS),
            -clean,
            short,
            class_recency.get(key[0], len(history_cups) + key[0]),
            key,
        )
        candidates.append((sort_key, key, saved_rank))
    if not candidates:
        return None

    _, (cls, cup), saved_rank = min(candidates)
    attempt = best.get((cls, cup))
    reason = _reason(saved_rank, attempt)
    leak = _biggest_leak(cls, cup, course_stats) if attempt else None
    if leak:
        course, key, pts = leak
        label, advice = _LEAKS[key]
        tip = f"On {course_name(course)} {label} {'cost' if label.endswith('s') else 'costs'} " \
              f"you about {round(pts)} a race. {advice}"
        course_out, leak_out, pts_out = course, label, round(pts, 1)
    else:
        tip = _fallback_tip(saved_rank, attempt)
        course_out, leak_out, pts_out = None, None, None

    return {"cls": cls, "cup": cup, "name": cup_name(cls, cup), "saved_rank": saved_rank,
            "reason": reason, "tip": tip, "course": course_out, "leak": leak_out,
            "leak_pts": pts_out}


def _biggest_leak(cls: int, cup: int, course_stats):
    """(course, avg_loss key, points) with the largest average loss on this cup."""
    stats_class = 2 if cls == 3 else cls   # course_stats groups mirror with 150cc
    courses = CUP_COURSES[cup]
    top = None
    for s in course_stats or []:
        if s.engine_class != stats_class or s.course not in courses:
            continue
        for key, pts in (s.avg_loss or {}).items():
            if key in _LEAKS and pts is not None and (top is None or pts > top[2]):
                top = (s.course, key, pts)
    if top is None or round(top[2]) < 1:
        return None
    return top


def _rank_phrase(rank: int) -> str:
    return RANKS[rank] if rank <= 2 else f"rank {RANKS[rank]}"


def _reason(saved_rank, attempt) -> str:
    parts = []
    if saved_rank is not None:
        parts.append(f"You have {_rank_phrase(saved_rank)} here")
    else:
        parts.append("You haven't finished this cup in the save yet")
    if attempt:
        clean, short, c = attempt
        n = len(c.races)
        run = f"your best run had {clean} of {n} race{'s' if n != 1 else ''} at 250 in 1st"
        if short:
            run += f", {short} points short in total"
        parts.append(run)
    return (", and ".join(parts) if len(parts) > 1 else parts[0]) + "."


def _fallback_tip(saved_rank, attempt) -> str:
    if attempt and attempt[1] == 0 and attempt[0] == len(attempt[2].races):
        return "Your runs here are already clean. Win all four races in one go and it's done."
    if saved_rank == 1:
        return "You have 2 stars here already; one cleaner run does it."
    if saved_rank == 2:
        return "You have 1 star here already; win every race and keep it clean for the full three."
    if saved_rank is not None:
        return (f"Your best here is rank {RANKS[saved_rank]}. Win all four races and keep them "
                "clean to climb.")
    return "Play this cup once and the tracker will show where the points go."


# ---------------------------------------------------------------- milestones

def milestones(license, history_cups) -> list[dict]:
    """Badges with progress. Race-count badges only see the cups passed in, so pass
    the full history (not just the last 20) if they should count everything."""
    cups = license.cups if license is not None else []
    three_star = sum(1 for r in cups if r.three_stars)
    per_class_3 = [sum(1 for r in cups if r.engine_class == k and r.three_stars) for k in range(4)]
    per_class_gold = [sum(1 for r in cups if r.engine_class == k and r.completed and r.trophy == 0)
                      for k in range(4)]

    races = [r for c in _chronological(history_cups or [])
             for r in sorted(c.races, key=lambda r: r.race_number)]
    streak = best_streak = 0
    for r in races:
        streak = streak + 1 if _clean(r) else 0
        best_streak = max(best_streak, streak)
    at_250 = sum(1 for r in races if r.hidden >= TARGET)

    def badge(id_, title, desc, progress, goal):
        return {"id": id_, "title": title, "desc": desc, "earned": progress >= goal,
                "progress": min(progress, goal), "goal": goal}

    return [
        badge("first_three_star", "First three stars",
              "Earn 3 stars in any cup.", three_star, 1),
        badge("clean_streak_5", "On a roll",
              "Win 5 races in a row with a hidden score of 250.", best_streak, 5),
        badge("races_250_10", "Perfect ten",
              "Score 250 in 10 races.", at_250, 10),
        badge("class_all_gold", "Golden shelf",
              "Win gold in all 8 cups of one class.", max(per_class_gold, default=0), 8),
        badge("class_all_three_star", "Star collector",
              "Get 3 stars in all 8 cups of one class.", max(per_class_3, default=0), 8),
        badge("races_tracked_100", "Century",
              "Track 100 Grand Prix races.", len(races), 100),
    ]
