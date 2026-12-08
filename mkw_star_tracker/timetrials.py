"""Time Trials: your best time on each course against the staff ghosts and the world record.

Every course has a normal staff ghost; finishing under its "unlock time" unlocks the expert
staff ghost (that's what Funky Kong, Baby Luigi, Spear and the rest count). Staff times are
from MarioWiki's Mario Kart Wii page; world records from https://mkwrs.com/mkwii/ (December
2026), the no-shortcut record where a course has one. Pure: from a savefile.License.
"""
from __future__ import annotations

from .krt import COURSE_NAMES

# course -> (normal staff ghost, expert unlock time, expert staff ghost, world record), in ms
TIMES = {
    "Mario Circuit": (104777, 100528, 93702, 80357),
    "Moo Moo Meadows": (97856, 94160, 85909, 75172),
    "Mushroom Gorge": (136110, 130875, 121011, 93862),
    "Grumble Volcano": (148237, 142856, 131852, 110877),
    "Toad's Factory": (142480, 137653, 125593, 108946),
    "Coconut Mall": (150764, 145620, 133333, 115250),
    "DK Summit": (154693, 149076, 137546, 104497),
    "Wario's Gold Mine": (139585, 135323, 124800, 109886),
    "Luigi Circuit": (89670, 86394, 79419, 68733),
    "Daisy Circuit": (116822, 111786, 101362, 88321),
    "Moonview Highway": (136802, 130509, 124163, 102713),
    "Maple Treeway": (178633, 171684, 157812, 133126),
    "Bowser's Castle": (184836, 177382, 162098, 139825),
    "Rainbow Road": (185895, 180007, 164734, 144281),
    "Dry Dry Ruins": (150949, 146064, 134286, 106400),
    "Koopa Cape": (183022, 176867, 161370, 136982),
    "GCN Peach Beach": (94233, 90909, 83140, 72527),
    "GCN Mario Circuit": (119771, 115907, 109939, 90226),
    "GCN Waluigi Stadium": (152882, 146335, 132367, 107732),
    "GCN DK Mountain": (177744, 172100, 158130, 124775),
    "DS Yoshi Falls": (76461, 74072, 69175, 58631),
    "DS Desert Hills": (130233, 122358, 112686, 94229),
    "DS Peach Gardens": (154894, 149793, 136777, 118883),
    "DS Delfino Square": (161807, 156630, 144169, 123060),
    "SNES Mario Circuit 3": (98880, 95213, 86659, 77789),
    "SNES Ghost Valley 2": (66595, 64261, 58907, 52682),
    "N64 Mario Raceway": (134799, 130069, 119053, 101193),
    "N64 Sherbet Land": (168651, 162536, 148356, 123408),
    "N64 Bowser's Castle": (199323, 189228, 175933, 150459),
    "N64 DK's Jungle Parkway": (178264, 171693, 157782, 130546),
    "GBA Bowser Castle 3": (178304, 173651, 159391, 135992),
    "GBA Shy Guy Beach": (105568, 101174, 92867, 81363),
}
TARGETS = ("Staff ghost", "Expert ghost unlocked", "Expert ghost", "World record")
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
        level = sum(1 for m in marks if ms is not None and ms <= m)   # 0..4 targets beaten
        nxt = None if level == 4 else {"name": TARGETS[level], "ms": marks[level], "time": fmt(marks[level]),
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
