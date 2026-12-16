"""Which driver and vehicle to take on each course: the world-record setup, and the closest
one this licence owns.

Record setups are the 150cc Time Trial world records on https://mkwrs.com/mkwii/ (December
2026), taking the no-shortcut record where a course has one: glitch routes like the Mushroom
Gorge wall clip use setups that don't help in a normal race. Names are converted from PAL to
the NTSC names used in gamedata. Pure: from an unlocks.inventory().
"""
from __future__ import annotations

from math import dist

from .gamedata import CHARACTERS, VEHICLES
from .krt import COURSE_NAMES

# course name -> (driver, vehicle)
RECORDS = {
    "Luigi Circuit": ("Funky Kong", "Spear"),
    "Moo Moo Meadows": ("Funky Kong", "Flame Runner"),
    "Mushroom Gorge": ("Funky Kong", "Shooting Star"),
    "Toad's Factory": ("Funky Kong", "Flame Runner"),
    "Mario Circuit": ("Funky Kong", "Spear"),
    "Coconut Mall": ("Funky Kong", "Flame Runner"),
    "DK Summit": ("Funky Kong", "Flame Runner"),
    "Wario's Gold Mine": ("Funky Kong", "Flame Runner"),
    "Daisy Circuit": ("Daisy", "Mach Bike"),
    "Koopa Cape": ("Funky Kong", "Flame Runner"),
    "Maple Treeway": ("Funky Kong", "Flame Runner"),
    "Grumble Volcano": ("Funky Kong", "Flame Runner"),
    "Dry Dry Ruins": ("Funky Kong", "Flame Runner"),
    "Moonview Highway": ("Funky Kong", "Flame Runner"),
    "Bowser's Castle": ("Funky Kong", "Flame Runner"),
    "Rainbow Road": ("Funky Kong", "Flame Flyer"),
    "GCN Peach Beach": ("Funky Kong", "Spear"),
    "DS Yoshi Falls": ("Funky Kong", "Spear"),
    "SNES Ghost Valley 2": ("Funky Kong", "Flame Runner"),
    "N64 Mario Raceway": ("Funky Kong", "Flame Runner"),
    "N64 Sherbet Land": ("Toadette", "Magikruiser"),
    "GBA Shy Guy Beach": ("Funky Kong", "Spear"),
    "DS Delfino Square": ("Funky Kong", "Flame Runner"),
    "GCN Waluigi Stadium": ("Funky Kong", "Flame Runner"),
    "DS Desert Hills": ("Funky Kong", "Spear"),
    "GBA Bowser Castle 3": ("Funky Kong", "Flame Runner"),
    "N64 DK's Jungle Parkway": ("Daisy", "Mach Bike"),
    "GCN Mario Circuit": ("Funky Kong", "Flame Runner"),
    "SNES Mario Circuit 3": ("Daisy", "Mach Bike"),
    "DS Peach Gardens": ("Funky Kong", "Flame Runner"),
    "GCN DK Mountain": ("Daisy", "Mach Bike"),
    "N64 Bowser's Castle": ("Funky Kong", "Flame Runner"),
}

STATS = ("speed", "weight", "acceleration", "handling", "drift", "offroad", "mini_turbo")


def _vec(stats: dict) -> tuple:
    return tuple(stats[k] for k in STATS)


def kinds_allowed(cls: int, owned: set[str]) -> set[str]:
    """Grand Prix rules: 50cc is karts, 100cc bikes, unless the unlocks open the other one."""
    if cls == 0:
        return {"kart"} | ({"bike"} if "Bikes in 50cc" in owned else set())
    if cls == 1:
        return {"bike"} | ({"kart"} if "Karts in 100cc" in owned else set())
    return {"kart", "bike"}


def pick(course: str, cls: int, owned: set[str]) -> dict:
    """The record setup for this course, and the closest one owned that the class allows."""
    rd, rv = RECORDS[course]
    want = VEHICLES[rv]
    kinds = kinds_allowed(cls, owned)
    if rv in owned and want["kind"] in kinds:
        v = rv
    else:   # same size (the driver's), then the same kind and drift, then the nearest stats
        v = min((n for n, d in VEHICLES.items() if n in owned and d["kind"] in kinds),
                key=lambda n: (VEHICLES[n]["weight"] != want["weight"], VEHICLES[n]["kind"] != want["kind"],
                               VEHICLES[n]["drift"] != want["drift"], dist(_vec(VEHICLES[n]["stats"]), _vec(want["stats"]))))
    size = VEHICLES[v]["weight"]
    if rd in owned and CHARACTERS[rd]["weight"] == size:
        d = rd
    else:   # a driver who fits that vehicle, most like the record driver
        dw = CHARACTERS[rd]["stats"]
        d = min((n for n, c in CHARACTERS.items() if n in owned and c["weight"] == size),
                key=lambda n: (-CHARACTERS[n]["stats"]["speed"], dist(_vec(CHARACTERS[n]["stats"]), _vec(dw))))
    return {"record": [rd, rv], "yours": [d, v], "same": (d, v) == (rd, rv),
            "kind": VEHICLES[v]["kind"], "drift": VEHICLES[v]["drift"]}


def cup_pick(guide_: dict, cup_courses: list[int], cls: int) -> list[str] | None:
    """One setup for a whole cup (a Grand Prix chooses once): the one most of its courses point to."""
    tally: dict[tuple, int] = {}
    for cid in cup_courses:
        p = guide_.get(cid, [None] * 4)[min(cls, 2)]
        if p:
            k = tuple(p["yours"])
            tally[k] = tally.get(k, 0) + 1
    return list(max(tally, key=tally.get)) if tally else None


def guide(inventory: dict) -> dict:
    """{course_id: [pick for 50cc, 100cc, 150cc, Mirror]} for every course."""
    owned = {i["name"] for i in inventory["items"] if i["unlocked"]}
    return {cid: [pick(name, cls, owned) for cls in range(4)] for cid, name in enumerate(COURSE_NAMES)}
