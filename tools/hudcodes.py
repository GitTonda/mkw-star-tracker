"""Build the HUD Gecko codes made from stebler's Pretty Speedometer 2.0:
patches.MT_METER (the mini-turbo charge in the speedometer's place) and patches.HUD (the speedometer, the
mini-turbo meter and Star Tracker's score in any mix).
Speedometer source: https://mariokartwii.com/showthread.php?tid=1730

MT_METER

The meter is the speedometer with one block changed: the per-frame block that formats the number
(the C2 hook in the HUD control's calc, PAL 807ED1D8). Every other block, which adds the HUD control
and positions it, is kept exactly as published, so the meter sits where the speedometer would.
The new block reads KartMove's drift state and charge (+0xFC, +0xFE, +0x100) instead of the speed
(+0x20) and shows, in the game's big HUD digits, the percent towards the next mini-turbo:

  drifting, charging blue      white   0-99   (270 units of charge)
  blue ready, charging orange  blue    0-99   (300 more; karts only)
  blue ready on a bike         blue    100
  orange ready                 orange  100
  not drifting                 nothing (a transparent 0)

Colours are the game's own text colours (BMG escape 1A 0800 0001 00xx): 02 white, 21 blue (team blue),
13 orange (YOR3), 08 transparent. Region addresses are read from the speedometer's own block, so all four discs match.

HUD: see the section below.

Needs keystone-engine (dev only):  uv run --with keystone-engine python tools/hudcodes.py
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mkw_star_tracker.patches import SPEEDOMETER  # noqa: E402

FORMAT_HOOK_LINES = 33   # the speedometer's format block: 33 code lines in every region

ASM = """
    lbz r3, 0x81(r30)            # not a speedometer control: leave it alone
    cmpwi r3, 0
    bne end
    lbz r31, 0x190(r30)          # which local player this control shows
    lis r3, {rc_hi}
    lwz r3, {rc_lo}(r3)          # RaceConfig
    add r3, r3, r31
    lbz r4, 0xb84(r3)            # race scenario hudPlayerIds[i]
    lis r3, {kom_hi}
    lwz r3, {kom_lo}(r3)         # KartObjectManager
    lwz r3, 0x20(r3)
    slwi r4, r4, 2
    lwzx r6, r3, r4              # KartObject
    lwz r3, 0(r6)                # its KartPointers
    lwz r3, 0x28(r3)             # KartMove
    lwz r7, 0x14(r6)             # KartSettings
    lwz r7, 0(r7)                # isBike
    lha r8, 0xfc(r3)             # drift state: 1 charging, 2 blue ready, 3 orange ready
    lhz r9, 0xfe(r3)             # mini-turbo charge, to 270
    lhz r10, 0x100(r3)           # super mini-turbo charge, to 300
    cmpwi r8, 1
    blt hidden
    cmpwi r8, 3
    bgt hidden
    beq orange
    cmpwi r8, 2
    beq blue
    li r31, 0x02                 # charging blue: white
    mulli r6, r9, 100
    li r12, 270
    b percent
blue:
    li r31, 0x21                 # blue ready: blue
    li r6, 100
    cmpwi r7, 0
    bne digits                   # a bike stops at blue
    mulli r6, r10, 100
    li r12, 300
percent:
    divwu r6, r6, r12
    cmpwi r6, 99
    ble digits
    li r6, 99
    b digits
orange:
    li r31, 0x13                 # orange ready: orange
    li r6, 100
    b digits
hidden:
    li r31, 0x08                 # not drifting: a transparent 0 (a colour the game's own texts use),
    li r6, 0                     # so the element always gets a number, as with the speedometer
digits:
    addi r3, r1, 8
    li r4, 0xd
    bl fmt_end
    .long 0x001a0800             # colour escape, colour set below
    .long 0x00010002
    .long 0x00250064             # "%d"
    .long 0x00000000
fmt_end:
    mflr r5
    crclr 6                      # no float arguments
    lis r12, {printf_hi}
    ori r12, r12, {printf_lo}
    mtctr r12
    bctrl                        # swprintf(buf, 13, fmt, value)
    sth r31, 0xe(r1)             # the colour
    addi r4, r1, 0x10
loop:
    lhz r3, 0(r4)                # ASCII digits -> the HUD's big digits, as the speedometer does
    cmpwi r3, 0
    beq settext
    addi r5, r3, -0x30
    cmplwi r5, 9
    bgt store
    addi r3, r5, 0x2460
store:
    sth r3, 0(r4)
    addi r4, r4, 2
    b loop
settext:
    mr r3, r30
    addi r4, r1, 8
    li r5, 0
    lis r12, {set_hi}
    ori r12, r12, {set_lo}
    mtctr r12
    bctrl
end:
"""


def _split(region: str):
    """The speedometer's lines before, in and after its format block, and the region's constants."""
    lines = SPEEDOMETER[region]
    for i, ln in enumerate(lines):
        a, b = ln.split()
        if a.startswith("C2") and int(b, 16) == FORMAT_HOOK_LINES:
            block = [w for row in lines[i + 1:i + 1 + FORMAT_HOOK_LINES] for w in row.split()]
            break
    else:
        raise ValueError(f"{region}: no format block")
    expect = {4: "3C60", 5: "8063", 8: "3C60", 9: "8063", 26: "3D80", 27: "618C", 60: "3D80", 61: "618C"}
    for at, op in expect.items():
        if not block[at].startswith(op):
            raise ValueError(f"{region}: unexpected word {block[at]} at {at}")
    k = {"rc_hi": block[4][4:], "rc_lo": block[5][4:], "kom_hi": block[8][4:], "kom_lo": block[9][4:],
         "printf_hi": block[26][4:], "printf_lo": block[27][4:], "set_hi": block[60][4:], "set_lo": block[61][4:]}
    orig = block[64]   # the instruction the hook replaced (lwz r0, 0xe4(r1))
    return lines[:i], lines[i].split()[0], lines[i + 1 + FORMAT_HOOK_LINES:], k, orig


def _signed16(h: str) -> str:
    v = int(h, 16)
    return str(v - 0x10000 if v >= 0x8000 else v)


def build(region: str) -> list[str]:
    from keystone import KS_ARCH_PPC, KS_MODE_32, KS_MODE_BIG_ENDIAN, Ks
    before, head, after, k, orig = _split(region)
    src = ASM.format(rc_hi="0x" + k["rc_hi"], rc_lo=_signed16(k["rc_lo"]),
                     kom_hi="0x" + k["kom_hi"], kom_lo=_signed16(k["kom_lo"]),
                     printf_hi="0x" + k["printf_hi"], printf_lo="0x" + k["printf_lo"],
                     set_hi="0x" + k["set_hi"], set_lo="0x" + k["set_lo"])
    src = "\n".join(ln.split("#")[0] for ln in src.splitlines())
    src = re.sub(r"\br(\d+)\b", r"\1", src)   # keystone (LLVM) wants bare register numbers
    code, _ = Ks(KS_ARCH_PPC, KS_MODE_32 | KS_MODE_BIG_ENDIAN).asm(src, 0)
    words = [bytes(code[i:i + 4]).hex().upper() for i in range(0, len(code), 4)] + [orig.upper()]
    if len(words) % 2 == 0:
        words.append("60000000")
    words.append("00000000")
    body = [f"{words[i]} {words[i + 1]}" for i in range(0, len(words), 2)]
    return before + [f"{head} {len(body):08X}"] + body + after

# ---------- HUD: any of the speedometer, the mini-turbo meter and Star Tracker's score, together ----------
# The speedometer makes one CtrlRaceBattlePoint per local player its own ("custom", +0x81 = 0) and places it
# right after the control's load. HUD makes one custom control per entry of a tag list (at most 3):
#   0 the speedometer's number, 2 the mini-turbo charge, 3 Star Tracker's score (1 stays "regular").
# Each is placed from its own position table and the per-frame block sends each tag to its own code: the
# speedometer's own block word for word, the mini-turbo code above, or the score code below.
# patches.hud_code fills in the tag list and the control count for the parts that are on, so any mix of
# the three is the same code with two small changes and needs no assembler at run time.

SYSTEM_MANAGER = {"RMCP01": 0x80386000, "RMCE01": 0x80381C80, "RMCJ01": 0x80385980, "RMCK01": 0x80374020}
# How far above the speedometer each number sits, per screen layout (1/1, 1/2, 2/2, 1/4, 2/4, 3/4, 4/4).
# Positive y is up. The parts that are on take the rows from the bottom, in patches.HUD_PARTS order.
ROW2_RAISE = (28, 22, 22, 18, 18, 18, 18)
ROW3_RAISE = (58, 46, 46, 38, 38, 38, 38)
TAGS_PLACEHOLDER = "54414753"   # "TAGS": patches.hud_code puts the tag list here
MAILBOX_MAGIC = b"STRKHUD1"     # Star Tracker finds the score's text here (see ingame.py)

PLACE_ASM = """
    andi. r0, r21, 1             # lsb set: a regular battle control, leave it to the game
    bne regular
    mflr r5                      # the game's return address, just after the control's load
    bl tables
{tables}
    .long 0x{tags}               # the tags of the custom controls, in order, 0xFF after the last
tables:
    mflr r6
    lbz r4, 0x16(r1)             # which screen of the layout ('1'..'4')
    addi r4, r4, -0x31
    add r4, r4, r17
    slwi r4, r4, 1
    lis r7, {sm_hi}
    lwz r7, {sm_lo}(r7)          # SystemManager
    lwz r7, 0x58(r7)             # 4:3 or 16:9
    mulli r7, r7, 0x1c
    add r4, r4, r7               # where this layout is in a table
    rlwinm r7, r21, 31, 30, 31   # which custom control of this player this is (r21 bits 1-2)
    add r8, r6, r7
    lbz r8, 0xa8(r8)             # its tag
    stb r8, 0x81(r20)
    mulli r9, r7, 0x38           # its row: the n-th control on the n-th row up, so they stack with no gaps
    add r3, r6, r9
    add r3, r3, r4
    lhz r4, 0(r3)
    sth r4, 0x1c(r20)            # x
    lhz r4, 0xe(r3)
    sth r4, 0x20(r20)            # y
    lwz r3, 0xbc(r20)
    lwz r3, 0x14(r3)
    lwz r3, 0x10(r3)             # the text pane
    lis r4, 0x3e80               # scale 0.25
    stw r4, 0x40(r3)
    stw r4, 0x44(r3)
    li r4, 2                     # right-aligned
    stb r4, 0xfc(r3)
    add r8, r6, r7
    lbz r8, 0xa9(r8)             # the next tag
    cmpwi r8, 0xff
    beq all_made
    addi r21, r21, 2             # make the next one
    addi r3, r5, -0x6c
    b jump
all_made:
    rlwinm r21, r21, 0, 24, 24   # back to the game's own flag only: it tests r21 again later (0x80836968,
                                 # NTSC-U) and any other bit there makes it add a battle control with no room
    addi r3, r5, 0x6c            # skip the battle add-point control
    cmpwi r21, 0                 # battle: make the regular battle point control too
    beq jump
    addi r3, r5, -0x6c
    ori r21, r21, 1
jump:
    mtlr r3
    blr
regular:
    stb r0, 0x81(r20)            # mark it regular
"""

SCORE_ASM = """
    lbz r3, 0x190(r30)           # the first player's screen only: Star Tracker follows one player
    cmpwi r3, 0
    bne hide_far
    bl data_end
    .long 0x5354524B, 0x48554431 # "STRKHUD1"
    .long 0                      # +0x08 heartbeat: Star Tracker counts it up while it runs
    .long 0                      # +0x0C the last heartbeat seen here
    .long 0                      # +0x10 frames since it last changed
    .long 0, 0, 0, 0, 0, 0, 0, 0 # +0x14 the text, UTF-16 with its colour escape, 0-terminated (32 chars)
    .long 0, 0, 0, 0, 0, 0, 0, 0
    .long 0x001a0800, 0x00010008, 0x00300000   # +0x54 hidden: a transparent 0
data_end:
    mflr r3
    lwz r4, 8(r3)
    lwz r5, 0xc(r3)
    li r6, 0
    cmpw r4, r5
    stw r4, 0xc(r3)
    bne fresh
    lwz r6, 0x10(r3)
    addi r6, r6, 1
fresh:
    stw r6, 0x10(r3)
    addi r4, r3, 0x14
    cmpwi r6, 90                 # no heartbeat for ~1.5 s: Star Tracker closed or stuck, hide
    bgt hide
    lhz r5, 0(r4)
    cmpwi r5, 0
    bne show
hide:
    addi r4, r3, 0x54
show:
    mr r3, r30
    li r5, 0
    lis r12, {set_hi}
    ori r12, r12, {set_lo}
    mtctr r12
    bctrl
    .long 0                      # b done, patched
hide_far:
    bl hidden_end
    .long 0x001a0800, 0x00010008, 0x00300000
hidden_end:
    mflr r4
    mr r3, r30
    li r5, 0
    lis r12, {set_hi}
    ori r12, r12, {set_lo}
    mtctr r12
    bctrl
    .long 0                      # b done, patched
"""


def _blocks(lines: list[str]) -> list[list[str]]:
    """The code split into its blocks: a C2 header with its body, or a single 04 write."""
    out, i = [], 0
    while i < len(lines):
        a, b = lines[i].split()
        n = 1 + (int(b, 16) if a.startswith("C2") else 0)
        out.append(lines[i:i + n])
        i += n
    return out


def _asm(src: str) -> list[str]:
    from keystone import KS_ARCH_PPC, KS_MODE_32, KS_MODE_BIG_ENDIAN, Ks
    src = "\n".join(ln.split("#")[0] for ln in src.splitlines())
    src = re.sub(r"\br(\d+)\b", r"\1", src)
    code, _ = Ks(KS_ARCH_PPC, KS_MODE_32 | KS_MODE_BIG_ENDIAN).asm(src, 0)
    return [bytes(code[i:i + 4]).hex().upper() for i in range(0, len(code), 4)]


def _c2(head: str, words: list[str]) -> list[str]:
    words = list(words)
    if len(words) % 2 == 0:
        words.append("60000000")
    words.append("00000000")
    body = [f"{words[i]} {words[i + 1]}" for i in range(0, len(words), 2)]
    return [f"{head} {len(body):08X}"] + body


def _half(f: float) -> str:
    w = struct.pack(">f", f)
    if w[2:] != b"\0\0":
        raise ValueError(f"{f} doesn't fit a 16-bit float")
    return w[:2].hex().upper()


def _branch(at: int, to: int, op: int = 0x48000000) -> str:
    return f"{op | ((to - at) & 0x3FFFFFC if op == 0x48000000 else (to - at) & 0xFFFC):08X}"


def build_hud(region: str) -> list[str]:
    """The HUD code with all three parts, three controls per player and TAGS_PLACEHOLDER as its tag list."""
    blocks = _blocks(SPEEDOMETER[region])
    count, place, fmt = blocks[0], blocks[3], blocks[4]
    cw = [w for ln in count[1:] for w in ln.split()]
    if cw[:2] != ["7C63F214", "83E1001C"]:
        raise ValueError(f"{region}: unexpected count hook {cw}")
    count = _c2(count[0].split()[0], ["7C63F214"] * 3 + ["83E1001C"])
    # placing: the speedometer's position table, then the same raised one and two rows
    pw = [w for ln in place[1:] for w in ln.split()]
    if pw[3] != "4800003D":   # bl over the 0x38-byte table
        raise ValueError(f"{region}: unexpected place hook")
    table = [h for w in pw[4:18] for h in (w[:4], w[4:])]
    vals = [struct.unpack(">f", bytes.fromhex(h) + b"\0\0")[0] for h in table]
    halves = list(table)
    for raise_by in (ROW2_RAISE, ROW3_RAISE):
        raised = list(vals)
        for aspect in (0, 14):
            for k in range(7):
                raised[aspect + 7 + k] = vals[aspect + 7 + k] + raise_by[k]
        halves += [_half(v) for v in raised]
    tables = "\n".join(f"    .long 0x{halves[i]}{halves[i + 1]}" for i in range(0, len(halves), 2))
    orig_place = [w for w in pw if w not in ("00000000", "60000000")][-1]
    if orig_place != "38600208":   # li r3, 0x208
        raise ValueError(f"{region}: unexpected replaced instruction {orig_place}")
    sm = SYSTEM_MANAGER[region]
    src = PLACE_ASM.format(tables=tables, tags=TAGS_PLACEHOLDER,
                           sm_hi=f"0x{(sm >> 16) + (1 if sm & 0x8000 else 0):04X}",
                           sm_lo=_signed16(f"{sm & 0xFFFF:04X}"))
    place_words = _asm(src)
    if place_words.count(TAGS_PLACEHOLDER) != 1 or place_words.index(TAGS_PLACEHOLDER) != 4 + 42:
        raise ValueError(f"{region}: tag list not where the code reads it")
    place = _c2(place[0].split()[0], place_words + [orig_place])
    # per frame: 2 -> the mini-turbo code, 3 -> the score code, anything else -> the speedometer's own block
    _, _, _, k, orig = _split(region)
    speedo = [w for ln in fmt[1:] for w in ln.split()][:FORMAT_HOOK_LINES * 2]
    while speedo[-1] != orig.upper():
        if speedo[-1] not in ("00000000", "60000000"):
            raise ValueError(f"{region}: the speedometer block doesn't end with its replaced instruction")
        speedo.pop()
    consts = dict(rc_hi="0x" + k["rc_hi"], rc_lo=_signed16(k["rc_lo"]),
                  kom_hi="0x" + k["kom_hi"], kom_lo=_signed16(k["kom_lo"]),
                  printf_hi="0x" + k["printf_hi"], printf_lo="0x" + k["printf_lo"],
                  set_hi="0x" + k["set_hi"], set_lo="0x" + k["set_lo"])
    mt_body = ASM.format(**consts).split("bne end", 1)[1].rsplit("end:", 1)[0]
    # dispatch: lbz; cmpwi 2; beq mt; cmpwi 3; beq score; b speedo  (branches patched once sizes are known)
    pre = _asm("    lbz r3, 0x81(r30)\n    cmpwi r3, 2\n    .long 0\n    cmpwi r3, 3\n    .long 0\n    .long 0\n")
    mt = _asm(mt_body + "    .long 0\n")          # ends with b done
    score = _asm(SCORE_ASM.format(**consts))      # two "b done" placeholders
    mt_at = len(pre) * 4
    score_at = mt_at + len(mt) * 4
    speedo_at = score_at + len(score) * 4
    done_at = speedo_at + (len(speedo) - 1) * 4   # the speedometer's last word: the replaced instruction
    pre[2] = _branch(8, mt_at, 0x41820000)        # beq mt
    pre[4] = _branch(16, score_at, 0x41820000)    # beq score
    pre[5] = _branch(20, speedo_at)               # b speedo
    mt[-1] = _branch(score_at - 4, done_at)
    holes = [i for i, w in enumerate(score) if w == "00000000" and i > 0 and score[i - 1] == "4E800421"]
    if len(holes) != 2:
        raise ValueError(f"{region}: score code layout changed")
    for i in holes:
        score[i] = _branch(score_at + i * 4, done_at)
    fmt_new = _c2(fmt[0].split()[0], pre + mt + score + speedo)
    out = [count, *blocks[1:3], place, fmt_new, *blocks[5:]]
    return [ln for b in out for ln in b]

def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "MT_METER"
    make = {"MT_METER": build, "HUD": build_hud}[which]
    print(f"{which} = {{")
    for r in ("RMCP01", "RMCE01", "RMCJ01", "RMCK01"):
        print(f'    "{r}": [')
        for ln in make(r):
            print(f'        "{ln}",')
        print("    ],")
    print("}")


if __name__ == "__main__":
    main()
