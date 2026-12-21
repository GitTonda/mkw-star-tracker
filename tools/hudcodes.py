"""Build the HUD Gecko codes made from stebler's Pretty Speedometer 2.0:
patches.MT_METER (the mini-turbo charge in the speedometer's place) and patches.SPEED_MT (both at once).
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

SPEED_MT
The speedometer makes one CtrlRaceBattlePoint per local player its own ("custom", +0x81 = 0) and places it
(the inject after the control's load). SPEED_MT makes two: the speedometer's, then a second one tagged
+0x81 = 2, placed a little above it from a second position table. Its control count hook adds two per
player. The per-frame block sends tag 2 to the mini-turbo code above and everything else to the
speedometer's own block, kept word for word. Regular battle controls keep +0x81 = 1.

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

# ---------- SPEED_MT: the speedometer and the mini-turbo meter as two controls ----------

SYSTEM_MANAGER = {"RMCP01": 0x80386000, "RMCE01": 0x80381C80, "RMCJ01": 0x80385980, "RMCK01": 0x80374020}
# How far above the speedometer the mini-turbo number sits, per screen layout
# (1/1, 1/2, 2/2, 1/4, 2/4, 3/4, 4/4). Positive y is up.
MT_RAISE = (28, 22, 22, 18, 18, 18, 18)

PLACE_ASM = """
    andi. r0, r21, 1             # lsb set: a regular battle control, leave it to the game
    bne regular
    mflr r5                      # the game's return address, just after the control's load
    bl positions
{tables}
positions:
    mflr r3
    lbz r4, 0x16(r1)             # which screen of the layout ('1'..'4')
    addi r4, r4, -0x31
    add r4, r4, r17
    slwi r4, r4, 1
    add r3, r3, r4
    lis r4, {sm_hi}
    lwz r4, {sm_lo}(r4)          # SystemManager
    lwz r4, 0x58(r4)             # 4:3 or 16:9
    mulli r4, r4, 0x1c
    add r3, r3, r4
    andi. r0, r21, 2             # second custom control of this player: the mini-turbo number
    beq place
    addi r3, r3, 0x38            # its own table, right after the speedometer's
    li r0, 2
    stb r0, 0x81(r30_ctrl)
place:
    lhz r4, 0(r3)
    sth r4, 0x1c(r30_ctrl)       # x
    lhz r4, 0xe(r3)
    sth r4, 0x20(r30_ctrl)       # y
    lwz r3, 0xbc(r30_ctrl)
    lwz r3, 0x14(r3)
    lwz r3, 0x10(r3)             # the text pane
    lis r4, 0x3e80               # scale 0.25
    stw r4, 0x40(r3)
    stw r4, 0x44(r3)
    li r4, 2                     # right-aligned
    stb r4, 0xfc(r3)
    andi. r0, r21, 2
    bne both_made
    ori r21, r21, 2              # now make the mini-turbo one
    addi r3, r5, -0x6c
    b jump
both_made:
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
    stb r0, 0x81(r30_ctrl)       # mark it regular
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
    src = src.replace("r30_ctrl", "r20")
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


def build_combined(region: str) -> list[str]:
    blocks = _blocks(SPEEDOMETER[region])
    count, place, fmt = blocks[0], blocks[3], blocks[4]
    # the control count: one more per local player
    cw = [w for ln in count[1:] for w in ln.split()]
    if cw[:2] != ["7C63F214", "83E1001C"]:
        raise ValueError(f"{region}: unexpected count hook {cw}")
    count = _c2(count[0].split()[0], ["7C63F214", "7C63F214", "83E1001C"])
    # placing: the speedometer's position table, then the same raised for the mini-turbo
    pw = [w for ln in place[1:] for w in ln.split()]
    if pw[3] != "4800003D":   # bl over the 0x38-byte table
        raise ValueError(f"{region}: unexpected place hook")
    table = [h for w in pw[4:18] for h in (w[:4], w[4:])]
    vals = [struct.unpack(">f", bytes.fromhex(h) + b"\0\0")[0] for h in table]
    raised = list(vals)
    for aspect in (0, 14):
        for k in range(7):
            raised[aspect + 7 + k] = vals[aspect + 7 + k] + MT_RAISE[k]
    halves = table + [_half(v) for v in raised]
    tables = "\n".join(f"    .long 0x{halves[i]}{halves[i + 1]}" for i in range(0, len(halves), 2))
    orig_place = [w for w in pw if w not in ("00000000", "60000000")][-1]
    if orig_place != "38600208":   # li r3, 0x208
        raise ValueError(f"{region}: unexpected replaced instruction {orig_place}")
    sm = SYSTEM_MANAGER[region]
    src = PLACE_ASM.format(tables=tables, sm_hi=f"0x{(sm >> 16) + (1 if sm & 0x8000 else 0):04X}",
                           sm_lo=_signed16(f"{sm & 0xFFFF:04X}"))
    place = _c2(place[0].split()[0], _asm(src) + [orig_place])
    # per frame: tag 2 goes to the mini-turbo code, anything else to the speedometer's own block
    _, head, _, k, orig = _split(region)
    speedo = [w for ln in fmt[1:] for w in ln.split()][:FORMAT_HOOK_LINES * 2]
    while speedo[-1] in ("00000000", "60000000") and speedo[-1] != orig.upper():
        speedo.pop()
    if speedo[-1] != orig.upper():
        raise ValueError(f"{region}: the speedometer block doesn't end with its replaced instruction")
    mt = ASM.format(rc_hi="0x" + k["rc_hi"], rc_lo=_signed16(k["rc_lo"]),
                    kom_hi="0x" + k["kom_hi"], kom_lo=_signed16(k["kom_lo"]),
                    printf_hi="0x" + k["printf_hi"], printf_lo="0x" + k["printf_lo"],
                    set_hi="0x" + k["set_hi"], set_lo="0x" + k["set_lo"])
    body = mt.split("bne end", 1)[1].rsplit("end:", 1)[0]
    pre = "    lbz r3, 0x81(r30)\n    cmpwi r3, 2\n    .long 0\n"   # bne speedo, patched below
    mt_words = _asm(pre + body + "    .long 0\n")                    # b done, patched below
    # "bne speedo" and "b done" point past the end of what was assembled: patch them
    speedo_at = len(mt_words) * 4
    done_at = speedo_at + (len(speedo) - 1) * 4
    mt_words[2] = f"{0x40820000 | (speedo_at - 8):08X}"                    # bne cr0, speedo
    mt_words[-1] = f"{0x48000000 | ((done_at - speedo_at + 4) & 0x3FFFFFC):08X}"  # b done (the replaced instruction)
    fmt_new = _c2(fmt[0].split()[0], mt_words + speedo[:-1] + [speedo[-1]])
    out = [count, *blocks[1:3], place, fmt_new, *blocks[5:]]
    return [ln for b in out for ln in b]



def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "MT_METER"
    make = {"MT_METER": build, "SPEED_MT": build_combined}[which]
    print(f"{which} = {{")
    for r in ("RMCP01", "RMCE01", "RMCJ01", "RMCK01"):
        print(f'    "{r}": [')
        for ln in make(r):
            print(f'        "{ln}",')
        print("    ],")
    print("}")


if __name__ == "__main__":
    main()
