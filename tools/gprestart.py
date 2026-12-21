"""Build the "Restart" in the Grand Prix pause menu Gecko code (patches.GP_RESTART).

In a Grand Prix the pause menu has Continue and Quit. Time Trials has Restart, which reloads the race
section (RaceMenuPage::onButtonFront, case Restart1). This code:

  1. gives the GP pause page three buttons, Continue, Restart and Quit (getButtonCount returns 3,
     getButtons returns our own list). The GP layout (PauseMenuGrandPrix.brctr) already has a
     ButtonRestart, but at y 0, over the controller picture: once the page has loaded its buttons, a
     page with exactly Continue, Restart, Quit gets them moved to a column under the picture (the
     button's position, +0x08 and +0x20 in the control, MKW decomp UIControl);
  2. when Restart is chosen in a Grand Prix, puts the race and menu scenarios back to how a cup starts,
     read from the game at the start of a GP: the cup's first course, race number 0, and for every
     player points 0, previous points 0, hidden score 0 and starting rank playerCount - index. Then the
     game's own restart reloads the race. It reloads it from the race scenario as it stands (the menu
     scenario is only copied in when a new race is set up), so both have to change;
  3. Restart only re-inits the race scene (EGG::SceneManager::reinitCurrentScene), which keeps the course
     that is already loaded: race 2's track would come back with race 1's settings. In a Grand Prix the
     race scene is re-inited only by this Restart, so there it is swapped for the full change the game
     does between races, changeSiblingScene(race scene), which unloads the course and loads race 1's
     (MKW-SP does the same for its mirror Time Trial restart, eggSceneManager.cc).

US (RMCE01) addresses were found in the game; the other regions are mapped from PAL with MKW-SP's
address chunks (github.com/mkw-sp/mkw-sp, port.py), and every part only goes in if the GP page's
getButtonCount still reads "li r3, 2" at the mapped address, so a wrong address changes nothing.

RaceConfig layout (MKW-SP RaceConfig.hh): raceScenario at +0x20, menuScenario at +0xC10; in a scenario
playerCount +0x4, players +0x8 (0xF0 each: prevScore +0xD8, score +0xDA, hidden score +0xDE,
rank +0xE0 and +0xE1), courseId +0xB48, gameMode +0xB50 (0 = Grand Prix), cupId +0xB68, raceNumber +0xB6C.

Needs keystone-engine (dev only):  uv run --with keystone-engine python tools/gprestart.py
"""
from __future__ import annotations

import re
import struct
import sys

# GP pause page (UI::RaceMenuPage subclass) getButtons / getButtonCount, the "lwz r0, 4(r28)" right after
# RaceMenuPage::onInit's button loop (r28 = page: buttons +0x48, 0x254 each, id +0x240; count +0x54),
# the "stw r0, 0x1764(r3)" in onButtonFront's Restart case (r3 = RaceConfig), EGG::SceneManager's
# reinitCurrentScene and changeSiblingScene(int) (PAL from the MKW decomp's symbols, mapped like the rest),
# and the RaceConfig instance pointer (game.RACE_CONFIG).
ADDR = {
    "RMCE01": dict(gp_buttons=0x80602528, gp_count=0x80602534, layout=0x8083753C, restart=0x808395D8,
                   reinit=0x8023AB74, sibling=0x8023AC5C, race_config=0x809B8F68),
    "RMCP01": dict(gp_buttons=0x806333DC, gp_count=0x806333E8, layout=0x80858FCC, restart=0x8085B068,
                   reinit=0x8023AEF8, sibling=0x8023AFE0, race_config=0x809BD728),
    "RMCJ01": dict(gp_buttons=0x80632B28, gp_count=0x80632B34, layout=0x80858638, restart=0x8085A6D4,
                   reinit=0x8023AE18, sibling=0x8023AF00, race_config=0x809BC788),
    "RMCK01": dict(gp_buttons=0x806217D4, gp_count=0x806217E0, layout=0x8084738C, restart=0x80849428,
                   reinit=0x8023B26C, sibling=0x8023B354, race_config=0x809ABD68),
}
# The first course of each cup (course slot ids, cups in menu order).
FIRST_COURSE = (0x08, 0x00, 0x09, 0x0E, 0x10, 0x1B, 0x15, 0x18)

BUTTONS_ASM = """
    mflr r12                     # this replaces the whole function: keep the caller's return address
    bl list_end
    .long 0, 2, 1                # Continue, Restart, Quit (RaceMenuPage::ButtonId)
list_end:
    mflr r3
    mtlr r12
    blr
"""

COLUMN_Y = (-35.0, -100.0, -165.0)     # Continue, Restart, Quit; GP's own two sit at -75 and -150

LAYOUT_ASM = """
    lwz r0, 4(r28)               # the instruction this replaces
    lwz r4, 0x54(r28)            # button count
    cmpwi r4, 3
    bne end
    lwz r5, 0x48(r28)            # buttons
    lwz r6, 0x240(r5)
    cmpwi r6, 0                  # Continue
    bne end
    lwz r6, 0x494(r5)
    cmpwi r6, 2                  # Restart
    bne end
    lwz r6, 0x6e8(r5)
    cmpwi r6, 1                  # Quit
    bne end
    bl ys_end
    .long 0x{y0:08X}, 0x{y1:08X}, 0x{y2:08X}
ys_end:
    mflr r7
    li r4, 3
    mtctr r4
next:
    lwz r8, 0(r7)
    stw r8, 8(r5)
    stw r8, 0x20(r5)
    addi r5, r5, 0x254
    addi r7, r7, 4
    bdnz next
end:
"""

RESTART_ASM = """
    stw r0, 0x1764(r3)           # the instruction this replaces (r3 = RaceConfig)
    lwz r4, 0xb70(r3)            # race scenario game mode
    cmpwi r4, 0                  # Grand Prix only: other modes restart as before
    bne end
    lwz r4, 0x1778(r3)           # menu scenario cup
    cmplwi r4, 7
    bgt end
    bl table_end
    .long 0x{t0}, 0x{t1}
table_end:
    mflr r6
    lbzx r11, r6, r4             # the cup's first course
    addi r5, r3, 0x20            # the race scenario (what Restart reloads), then the menu scenario
    li r12, 2
scenario:
    stw r11, 0xb48(r5)
    li r6, 0
    stb r6, 0xb6c(r5)            # race 1
    lbz r7, 4(r5)                # player count
    addi r8, r5, 0xe0            # players[0] + 0xD8
    li r9, 0
player:
    cmpw r9, r7
    bge players_done
    stw r6, 0(r8)                # previous points, points
    stw r6, 4(r8)                # +0xDC, hidden score
    subf r10, r9, r7             # starting rank: playerCount - index
    stb r10, 8(r8)
    stb r10, 9(r8)
    sth r6, 10(r8)
    addi r8, r8, 0xf0
    addi r9, r9, 1
    b player
players_done:
    addi r5, r5, 0xbf0
    addi r12, r12, -1
    cmpwi r12, 0
    bne scenario
end:
"""


RACE_SCENE = 2                 # RK_SCENE_ID_RACE

REINIT_ASM = """
    lwz r4, 0x18(r3)             # this->mCurrentSceneID
    cmpwi r4, {race_scene}
    bne keep
    lis r5, 0x{rc_ha:04X}
    lwz r5, {rc_lo}(r5)          # RaceConfig
    cmpwi r5, 0
    beq keep
    lwz r6, 0xb70(r5)            # race scenario game mode
    cmpwi r6, 0                  # Grand Prix
    bne keep
    lis r12, 0x{sib_hi:04X}
    ori r12, r12, 0x{sib_lo:04X}
    mtctr r12
    bctr                         # changeSiblingScene(this, race scene), returns to our caller
keep:
    lwz r3, 0xc(r3)              # the instruction this replaces
"""


def _asm(src: str) -> list[str]:
    from keystone import KS_ARCH_PPC, KS_MODE_32, KS_MODE_BIG_ENDIAN, Ks
    src = "\n".join(ln.split("#")[0] for ln in src.splitlines())
    src = re.sub(r"\br(\d+)\b", r"\1", src)
    code, _ = Ks(KS_ARCH_PPC, KS_MODE_32 | KS_MODE_BIG_ENDIAN).asm(src, 0)
    return [bytes(code[i:i + 4]).hex().upper() for i in range(0, len(code), 4)]


def _c2(addr: int, words: list[str]) -> list[str]:
    words = list(words)
    if len(words) % 2 == 0:
        words.append("60000000")
    words.append("00000000")
    body = [f"{words[i]} {words[i + 1]}" for i in range(0, len(words), 2)]
    return [f"C2{addr & 0xFFFFFF:06X} {len(body):08X}"] + body


def _04(addr: int, word: int) -> str:
    return f"04{addr & 0xFFFFFF:06X} {word:08X}"


def build(region: str) -> list[str]:
    a = ADDR[region]
    tab = "".join(f"{c:02X}" for c in FIRST_COURSE)
    # Only if the GP page's getButtonCount is where we think: "li r3, 2" (or 3, once we've changed it).
    # Checked every frame and every write is redone every frame, like any Gecko code: the game loads and
    # relocates this code after the code handler first runs, which overwrites half of what was written.
    out = [f"28{a['gp_count'] & 0xFFFFFF:06X} 00003860",
           f"28{(a['gp_count'] + 2) & 0xFFFFFF:06X} 00010002"]
    out.append(_04(a["gp_count"], 0x38600003))                          # li r3, 3
    out += _c2(a["gp_buttons"], _asm(BUTTONS_ASM))
    ys = [struct.unpack(">I", struct.pack(">f", y))[0] for y in COLUMN_Y]
    out += _c2(a["layout"], _asm(LAYOUT_ASM.format(y0=ys[0], y1=ys[1], y2=ys[2])))
    out += _c2(a["restart"], _asm(RESTART_ASM.format(t0=tab[:8], t1=tab[8:])))
    rc = a["race_config"]
    lo = rc & 0xFFFF
    lo = lo - 0x10000 if lo >= 0x8000 else lo
    out += _c2(a["reinit"], _asm(REINIT_ASM.format(
        race_scene=RACE_SCENE, rc_ha=((rc - lo) >> 16) & 0xFFFF, rc_lo=lo,
        sib_hi=a["sibling"] >> 16, sib_lo=a["sibling"] & 0xFFFF)))
    out.append("E2000002 00000000")                                     # end both ifs
    return out


def main() -> None:
    print("GP_RESTART = {")
    for r in ("RMCP01", "RMCE01", "RMCJ01", "RMCK01"):
        print(f'    "{r}": [')
        for ln in build(r):
            print(f'        "{ln}",')
        print("    ],")
    print("}")


if __name__ == "__main__":
    sys.exit(main())
