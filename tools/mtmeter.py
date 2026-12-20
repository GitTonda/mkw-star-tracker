"""Build the Mini-turbo meter Gecko code (patches.MT_METER) from stebler's Pretty Speedometer 2.0.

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
Needs keystone-engine (dev only):  uv run --with keystone-engine python tools/mtmeter.py
"""
from __future__ import annotations

import re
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


def main() -> None:
    out = {r: build(r) for r in ("RMCP01", "RMCE01", "RMCJ01", "RMCK01")}
    print("MT_METER = {")
    for r, lines in out.items():
        print(f'    "{r}": [')
        for ln in lines:
            print(f'        "{ln}",')
        print("    ],")
    print("}")


if __name__ == "__main__":
    main()
