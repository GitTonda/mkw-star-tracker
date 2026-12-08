"""The Garage: what this licence has unlocked, what's still locked, and how to get it.

The save keeps unlocks as two big-endian u32 at RKPD+0x30; absolute bit N is in word N>>5,
mask 1 << (N & 31). Bit map from Pulsar's RKPD.hpp / LicenseMgr.hpp and mkw-sp's SaveManager
(its "unlock everything" value FFFFFFFF 031FFFFC matches), checked on a real save.
Conditions: MarioWiki's Mario Kart Wii page. "Win" = gold trophy; "1★" = 1 star or better.
Pure: from a savefile.License.
"""
from __future__ import annotations

from dataclasses import dataclass

from .gamedata import CHARACTERS, VEHICLES

CLASSES = ("50cc", "100cc", "150cc", "Mirror")
CUPS = ("Mushroom", "Flower", "Star", "Special", "Shell", "Banana", "Leaf", "Lightning")
WII, RETRO = (0, 1, 2, 3), (4, 5, 6, 7)
CHEAPNESS = {"gold": 0, "one_star": 1, "all_gold": 1, "time_trials": 2, "expert_ghosts": 3,
             "races": 4, "online_races": 5, "ghost_races": 5}


@dataclass(frozen=True)
class Cond:
    kind: str
    cls: int = 0
    cup: int = 0
    cups: tuple = ()
    n: int = 0

    def check(self, lic) -> tuple[int, int, str]:
        """(have, need, text) for this licence."""
        k = self.kind
        if k == "gold":
            c = lic.cups[self.cls * 8 + self.cup]
            return int(c.completed and c.trophy == 0), 1, f"Win the {CLASSES[self.cls]} {CUPS[self.cup]} Cup (gold)"
        if k == "all_gold":
            have = sum(1 for i in range(8) if lic.cups[self.cls * 8 + i].completed and lic.cups[self.cls * 8 + i].trophy == 0)
            return have, 8, f"Gold in every {CLASSES[self.cls]} cup"
        if k == "one_star":
            cs = [lic.cups[self.cls * 8 + i] for i in self.cups]
            have = sum(1 for c in cs if c.completed and c.rank <= 2)
            group = "Wii" if self.cups == WII else "Retro" if self.cups == RETRO else ""
            what = f"all {len(self.cups)} {CLASSES[self.cls]} {group} cups".replace("  ", " ")
            if len(self.cups) == 8:
                what = f"all 8 {CLASSES[self.cls]} cups"
            return have, len(self.cups), f"1★ or better in {what}"
        if k == "time_trials":
            return len(lic.time_trials), self.n, f"Time Trials on {self.n} courses" if self.n < 32 else "Time Trials on all 32 courses"
        if k == "expert_ghosts":
            from .timetrials import expert_unlocked
            return expert_unlocked(lic), self.n, (f"Unlock {self.n} Expert Staff Ghost{'s' if self.n > 1 else ''} "
                                             "(beat the unlock time of that course's staff ghost in Time Trials)")
        if k == "races":
            return lic.races, self.n, f"Or play {self.n:,} races"
        if k == "online_races":
            return lic.online_races, self.n, f"Or play {self.n:,} online races"
        if k == "ghost_races":
            return lic.ghost_races, self.n, f"Or {self.n:,} online ghost races"
        raise ValueError(k)


def gold(cls, cup): return Cond("gold", cls, cup)  # noqa: E302,E704
def one_star(cls, cups): return Cond("one_star", cls, cups=tuple(cups))  # noqa: E302,E704
def races(n): return Cond("races", n=n)  # noqa: E302,E704
def tt(n): return Cond("time_trials", n=n)  # noqa: E302,E704
def ghosts(n): return Cond("expert_ghosts", n=n)  # noqa: E302,E704
def online(n): return Cond("online_races", n=n)  # noqa: E302,E704
def ghost_races(n): return Cond("ghost_races", n=n)  # noqa: E302,E704


# (id, name, kind, weight, absolute bit, conditions)
UNLOCKS = [
    # characters (word 0)
    ("diddy", "Diddy Kong", "character", "M", 4, [gold(0, 7), races(450)]),
    ("king_boo", "King Boo", "character", "L", 9, [gold(0, 2), races(750)]),
    ("dry_bones", "Dry Bones", "character", "S", 0, [gold(1, 6), races(1050)]),
    ("birdo", "Birdo", "character", "M", 7, [tt(16), races(1350), online(250)]),
    ("mii_a", "Mii Outfit A", "character", "Mii", 12, [gold(1, 3), races(1650)]),
    ("baby_daisy", "Baby Daisy", "character", "S", 2, [one_star(0, WII), races(1950)]),
    ("funky", "Funky Kong", "character", "L", 10, [ghosts(4), races(2250), ghost_races(25)]),
    ("toadette", "Toadette", "character", "S", 1, [tt(32), races(2550), online(1000)]),
    ("daisy", "Daisy", "character", "M", 6, [gold(2, 3), races(2850)]),
    ("baby_luigi", "Baby Luigi", "character", "S", 3, [ghosts(8), races(3150), ghost_races(100)]),
    ("bowser_jr", "Bowser Jr.", "character", "M", 5, [one_star(1, RETRO), races(3450)]),
    ("dry_bowser", "Dry Bowser", "character", "L", 8, [one_star(2, WII), races(4350)]),
    ("rosalina", "Rosalina", "character", "L", 11, [one_star(3, WII + RETRO), races(4950)]),
    ("mii_b", "Mii Outfit B", "character", "Mii", 13, [ghosts(32), races(5100), ghost_races(5000)]),
    # vehicles (word 1 = bits 32..)
    ("super_blooper", "Super Blooper", "kart", "M", 37, [gold(0, 6), races(300)]),
    ("piranha_prowler", "Piranha Prowler", "kart", "L", 40, [gold(0, 3), races(600)]),
    ("magikruiser", "Magikruiser", "bike", "S", 44, [tt(8), races(900)]),
    ("tiny_titan", "Tiny Titan", "kart", "S", 35, [ghosts(1), races(1200), online(50)]),
    ("shooting_star", "Shooting Star", "bike", "L", 49, [gold(1, 2), races(1500)]),
    ("cheep_charger", "Cheep Charger", "kart", "S", 34, [one_star(0, RETRO), races(1800)]),
    ("zip_zip", "Zip Zip", "bike", "M", 46, [gold(1, 7), races(2100)]),
    ("quacker", "Quacker", "bike", "S", 43, [gold(2, 2), races(2400)]),
    ("daytripper", "Daytripper", "kart", "M", 38, [gold(2, 6), races(2700)]),
    ("honeycoupe", "Honeycoupe", "kart", "L", 42, [gold(2, 7), races(3000)]),
    ("sneakster", "Sneakster", "bike", "M", 47, [one_star(1, WII), races(3300)]),
    ("spear", "Spear", "bike", "L", 50, [ghosts(12), races(3600)]),
    ("dolphin_dasher", "Dolphin Dasher", "bike", "M", 48, [gold(3, 2), races(3750)]),
    ("jet_bubble", "Jet Bubble", "bike", "S", 45, [gold(3, 6), races(3900)]),
    ("phantom", "Phantom", "bike", "L", 51, [gold(3, 3), races(4050)]),
    ("blue_falcon", "Blue Falcon", "kart", "S", 36, [gold(3, 7), races(4200)]),
    ("jetsetter", "Jetsetter", "kart", "L", 41, [one_star(2, RETRO), races(4500)]),
    ("sprinter", "Sprinter", "kart", "M", 39, [ghosts(24), races(4650), online(3000)]),
    # modes
    ("mirror", "Mirror mode", "mode", "", 52, [Cond("all_gold", 2)]),
    ("bikes_50", "Bikes in 50cc", "mode", "", 30, [Cond("all_gold", 0)]),
    ("karts_100", "Karts in 100cc", "mode", "", 31, [Cond("all_gold", 1)]),
]
# cups locked at the start, and the cup whose win opens each (its "won" bit per class: base + class)
LOCKED_CUPS = [(2, 1, 14), (3, 2, 18), (6, 5, 22), (7, 6, 26)]  # (locked cup, opened by, bit base)


def has(flags: tuple[int, int], bit: int) -> bool:
    return bool(flags[bit >> 5] >> (bit & 31) & 1)


def cup_open(flags: tuple[int, int], cls: int, cup: int) -> bool:
    for locked, _, base in LOCKED_CUPS:
        if cup == locked:
            return has(flags, base + cls)
    return True


def steps(c: Cond, have: int, need: int, flags) -> float:
    """Roughly how many Grand Prix cups away this is: what "next up" sorts by."""
    left = max(0, need - have)
    if not left:
        return 0
    if c.kind == "gold":
        return 1 if cup_open(flags, c.cls, c.cup) else 2   # first win the cup that opens it
    if c.kind in ("races", "online_races", "ghost_races"):
        return left / 4                                     # four races a cup
    return left


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_").replace("__", "_")


def _game(name: str, kind: str) -> dict:
    """Stats, drift type and weight class from the game data."""
    d = CHARACTERS.get(name) if kind == "character" else VEHICLES.get(name)
    if not d:
        return {}
    return {"stats": d["stats"], "hidden": d["hidden"], "drift": d.get("drift"), "weight": d["weight"]}


def inventory(lic) -> dict:
    locked_by = {}
    for id_, name, kind, weight, bit, conds in UNLOCKS:
        got = has(lic.unlock_flags, bit)
        cs = []
        for c in conds:
            have, need, text = c.check(lic)
            cs.append({"text": text, "have": min(have, need), "need": need, "done": have >= need,
                       "kind": c.kind, "approx": c.kind in ("online_races", "ghost_races", "expert_ghosts"),
                       "steps": steps(c, have, need, lic.unlock_flags)})
        best = min(cs, key=lambda c: (c["steps"], CHEAPNESS[c["kind"]]))
        locked_by[name] = {"id": id_, "name": name, "kind": kind, "weight": weight, "unlocked": got, "starter": False,
                           "conds": cs, "best": cs.index(best), "steps": best["steps"],
                           "closeness": round(best["have"] / best["need"], 3)} | _game(name, kind)
    # every driver and vehicle in the game's roster order; the ones nobody has to unlock are starters
    items = []
    for name, d in [*((n, "character") for n in CHARACTERS), *((n, VEHICLES[n]["kind"]) for n in VEHICLES)]:
        items.append(locked_by.pop(name, None) or {
            "id": _slug(name), "name": name, "kind": d, "unlocked": True, "starter": True,
            "conds": [], "best": None, "steps": 0, "closeness": 1.0} | _game(name, d))
    items += locked_by.values()  # modes
    locked = [i for i in items if not i["unlocked"]]
    nxt = sorted(locked, key=lambda i: (i["steps"], -i["closeness"]))[:3]
    cups = []
    for cls in range(4):
        row = []
        for cup, opener, base in LOCKED_CUPS:
            row.append({"cup": CUPS[cup], "open": has(lic.unlock_flags, base + cls),
                        "how": f"Win the {CLASSES[cls]} {CUPS[opener]} Cup"})
        cups.append({"cls": CLASSES[cls], "cups": row})
    unlockable = [i for i in items if not i["starter"]]
    return {"unlocked": sum(i["unlocked"] for i in unlockable), "total": len(unlockable),
            "items": items, "next": [i["id"] for i in nxt], "cups": cups}


def newly_unlocked(before: tuple[int, int] | None, after: tuple[int, int]) -> list[str]:
    """Names of what got unlocked between two loads of the same licence."""
    if before is None:
        return []
    return [name for _, name, _, _, bit, _ in UNLOCKS if has(after, bit) and not has(before, bit)]
