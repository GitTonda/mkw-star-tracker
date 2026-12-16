"""Game names in the language the game shows them: characters, vehicles, courses and cups.

Everything inside Star Tracker uses the US English names (gamedata, picks, history); they are
translated only when shown. The language follows the game by default: the disc's region, and
on European discs (and US ones, which also ship French and Spanish) the Wii's own language
from Dolphin's SYSCONF. The tables are the game's own text (names_data).
"""
from __future__ import annotations

import struct
from pathlib import Path

from . import names_data as D

LANGS = D.LANGS
KINDS = {"character": D.CHARACTERS, "vehicle": D.VEHICLES, "course": D.COURSES, "cup": D.CUPS, "item": D.ITEMS}

# The game's internal ids (RaceConfig::Player character / vehicle), to the names used everywhere else
CHARACTER_IDS = ["Mario", "Baby Peach", "Waluigi", "Bowser", "Baby Daisy", "Dry Bones", "Baby Mario", "Luigi",
                 "Toad", "Donkey Kong", "Yoshi", "Wario", "Baby Luigi", "Toadette", "Koopa Troopa", "Daisy",
                 "Peach", "Birdo", "Diddy Kong", "King Boo", "Bowser Jr.", "Dry Bowser", "Funky Kong", "Rosalina"]
VEHICLE_IDS = ["Standard Kart S", "Standard Kart M", "Standard Kart L", "Booster Seat", "Classic Dragster",
               "Offroader", "Mini Beast", "Wild Wing", "Flame Flyer", "Cheep Charger", "Super Blooper",
               "Piranha Prowler", "Tiny Titan", "Daytripper", "Jetsetter", "Blue Falcon", "Sprinter", "Honeycoupe",
               "Standard Bike S", "Standard Bike M", "Standard Bike L", "Bullet Bike", "Mach Bike", "Flame Runner",
               "Bit Bike", "Sugarscoot", "Wario Bike", "Quacker", "Zip Zip", "Shooting Star", "Magikruiser",
               "Sneakster", "Spear", "Jet Bubble", "Dolphin Dasher", "Phantom"]


def character_name(cid: int) -> str | None:
    if 0 <= cid < len(CHARACTER_IDS):
        return CHARACTER_IDS[cid]
    if 24 <= cid < 48:   # the Miis: small/medium/large, outfit A/B, male/female
        return "Mii Outfit A" if (cid - 24) // 2 % 2 == 0 else "Mii Outfit B"
    return None


def vehicle_name(vid: int) -> str | None:
    return VEHICLE_IDS[vid] if 0 <= vid < len(VEHICLE_IDS) else None


# SYSCONF IPL.LNG: 0 Japanese, 1 English, 2 German, 3 French, 4 Spanish, 5 Italian, 6 Dutch, ... 9 Korean
_WII_LANG = {0: "ja", 1: "en", 2: "de", 3: "fr", 4: "es", 5: "it", 6: "nl", 9: "ko"}


def wii_language(sysconf: Path) -> int | None:
    """IPL.LNG from a Wii SYSCONF file, or None."""
    try:
        b = sysconf.read_bytes()
    except OSError:
        return None
    if b[:4] != b"SCv0":
        return None
    n = struct.unpack_from(">H", b, 4)[0]
    for i in range(min(n, 256)):
        off = struct.unpack_from(">H", b, 6 + 2 * i)[0]
        if off + 9 > len(b):
            continue
        name_len = (b[off] & 0x1F) + 1
        if b[off + 1:off + 1 + name_len] == b"IPL.LNG":
            return b[off + 1 + name_len]
    return None


def auto_lang(game_id: str, wii_lang: int | None) -> str:
    """The language the game itself shows: from the disc's region, and the Wii's language."""
    region = game_id[3:4] if len(game_id) >= 4 else "E"
    wl = _WII_LANG.get(wii_lang) if wii_lang is not None else None
    if region == "J":
        return "ja"
    if region == "K":
        return "ko"
    if region == "E":   # US discs: English, French (Canada) or Spanish (Latin America)
        return {"fr": "fr_ca", "es": "es_la"}.get(wl, "en_us")
    # PAL
    return {"en": "en_eu", "de": "de", "fr": "fr_eu", "es": "es_eu", "it": "it", "nl": "nl"}.get(wl, "en_eu")


def resolve(setting: str | None, game_id: str, wii_lang: int | None) -> str:
    return setting if setting in LANGS else auto_lang(game_id or "RMCE01", wii_lang)


def show(kind: str, name: str, lang: str) -> str:
    """One name as the game shows it in `lang` (the name itself if there's no translation)."""
    return KINDS.get(kind, {}).get(name, {}).get(lang) or name


def table(lang: str) -> dict:
    """Every name for the page, by kind: {"course": {canonical: shown}, ...}. Only those that differ."""
    return {k: {n: t[lang] for n, t in tab.items() if t.get(lang) and t[lang] != n} for k, tab in KINDS.items()}
