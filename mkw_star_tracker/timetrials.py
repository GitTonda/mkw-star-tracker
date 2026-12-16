"""Time Trials: your best time on each course against the staff ghosts.

Every course has a normal staff ghost; finishing under its "unlock time" unlocks the expert
staff ghost (that's what Funky Kong, Baby Luigi, Spear and the rest count). Staff times are
from MarioWiki's Mario Kart Wii page. World records are left out on purpose: Star Tracker is
about completing the game, and records are beyond that. Pure: from a savefile.License.
"""
from __future__ import annotations

from .krt import COURSE_NAMES

# course -> (normal staff ghost, expert unlock time, expert staff ghost), in ms
TIMES = {
    "Mario Circuit": (104777, 100528, 93702),
    "Moo Moo Meadows": (97856, 94160, 85909),
    "Mushroom Gorge": (136110, 130875, 121011),
    "Grumble Volcano": (148237, 142856, 131852),
    "Toad's Factory": (142480, 137653, 125593),
    "Coconut Mall": (150764, 145620, 133333),
    "DK Summit": (154693, 149076, 137546),
    "Wario's Gold Mine": (139585, 135323, 124800),
    "Luigi Circuit": (89670, 86394, 79419),
    "Daisy Circuit": (116822, 111786, 101362),
    "Moonview Highway": (136802, 130509, 124163),
    "Maple Treeway": (178633, 171684, 157812),
    "Bowser's Castle": (184836, 177382, 162098),
    "Rainbow Road": (185895, 180007, 164734),
    "Dry Dry Ruins": (150949, 146064, 134286),
    "Koopa Cape": (183022, 176867, 161370),
    "GCN Peach Beach": (94233, 90909, 83140),
    "GCN Mario Circuit": (119771, 115907, 109939),
    "GCN Waluigi Stadium": (152882, 146335, 132367),
    "GCN DK Mountain": (177744, 172100, 158130),
    "DS Yoshi Falls": (76461, 74072, 69175),
    "DS Desert Hills": (130233, 122358, 112686),
    "DS Peach Gardens": (154894, 149793, 136777),
    "DS Delfino Square": (161807, 156630, 144169),
    "SNES Mario Circuit 3": (98880, 95213, 86659),
    "SNES Ghost Valley 2": (66595, 64261, 58907),
    "N64 Mario Raceway": (134799, 130069, 119053),
    "N64 Sherbet Land": (168651, 162536, 148356),
    "N64 Bowser's Castle": (199323, 189228, 175933),
    "N64 DK's Jungle Parkway": (178264, 171693, 157782),
    "GBA Bowser Castle 3": (178304, 173651, 159391),
    "GBA Shy Guy Beach": (105568, 101174, 92867),
}
TARGETS = ("Staff ghost", "Expert ghost unlocked", "Expert ghost")
EXPERT_UNLOCKS = [(1, "Tiny Titan"), (4, "Funky Kong"), (8, "Baby Luigi"), (12, "Spear"), (24, "Sprinter"), (32, "Mii Outfit B")]
COURSE_UNLOCKS = [(8, "Magikruiser"), (16, "Birdo"), (32, "Toadette")]


def fmt(ms: int) -> str:
    return f"{ms // 60000}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def expert_unlocked(lic) -> int:
    """Expert staff ghosts unlocked: courses with a best time under the unlock time."""
    return sum(1 for t in lic.time_trials if t.ms <= TIMES[COURSE_NAMES[t.course]][1])


def board(lic) -> dict:
    best = {t.course: t.ms for t in lic.time_trials}
    rows = []
    for cid, name in enumerate(COURSE_NAMES):
        marks = TIMES[name]
        ms = best.get(cid)
        level = sum(1 for m in marks if ms is not None and ms <= m)   # 0..3 targets beaten
        nxt = None if level == len(TARGETS) else {"name": TARGETS[level], "ms": marks[level], "time": fmt(marks[level]),
                                        "gap_ms": None if ms is None else ms - marks[level]}
        rows.append({"course_id": cid, "course": name, "ms": ms, "time": fmt(ms) if ms else None, "level": level,
                     "marks": [{"name": n, "ms": m, "time": fmt(m)} for n, m in zip(TARGETS, marks)],
                     "next": nxt})
    n_exp, n_courses = expert_unlocked(lic), len(best)

    def upcoming(have, table):
        for need, name in table:
            if have < need:
                return {"name": name, "need": need, "have": have}
        return None
    return {"rows": rows, "courses": n_courses, "experts": n_exp,
            "next_expert": upcoming(n_exp, [(n, x) for n, x in EXPERT_UNLOCKS if not _owned(lic, x)]),
            "next_courses": upcoming(n_courses, [(n, x) for n, x in COURSE_UNLOCKS if not _owned(lic, x)])}


def _owned(lic, name: str) -> bool:
    from .unlocks import UNLOCKS, has
    return any(n == name and has(lic.unlock_flags, bit) for _, n, _, _, bit, _ in UNLOCKS)
