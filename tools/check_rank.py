"""Runs the time part of the game's own updateGpRankScore (US 0x80531E74..0x80531EFC: the
time term in single precision plus the first-place term) in a PowerPC emulator and checks
rank.time_term + rank.first_place_term give the same number, for every course and class
and a spread of finish times. The bytes are copied from a RMCE01 memory dump.

    uv run --with unicorn python tools/check_rank.py
"""
from __future__ import annotations

import random
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_PPC, UC_MODE_BIG_ENDIAN, UC_MODE_PPC32, Uc
from unicorn.ppc_const import UC_PPC_REG_3, UC_PPC_REG_10, UC_PPC_REG_30, UC_PPC_REG_1, UC_PPC_REG_MSR

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mkw_star_tracker.krt import KRT  # noqa: E402
from mkw_star_tracker.rank import first_place_term, time_term  # noqa: E402

START, END = 0x80531E74, 0x80531EFC
CODE = bytes.fromhex(
    "8003002c3ce043303d2080896d4580007c0050503cc080896c00800090010014800300306fc8800090e10010"
    "3c60809cc869bd301c000096c801001090a1001cec401828c026bd4890e100187c0053968063d110c8010018"
    "ec2100b29101000cec001828ec01002490e10008c8210008ec211828ec01002afc00001ed801002083c10024"
    "7fde0214")
CONSTS = {0x8088BD30: bytes.fromhex("4330000080000000"), 0x8088BD48: bytes.fromhex("447a0000")}
PLAYER, STACK = 0x81000000, 0x81100000   # a fake RaceManagerPlayer and stack


def game(frames: int, first: int, krt: int) -> int:
    u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0x80000000, 0x01800000)
    u.mem_write(START, CODE)
    for a, b in CONSTS.items():
        u.mem_write(a, b)
    u.mem_write(PLAYER + 0x2C, struct.pack(">II", frames, first))
    u.reg_write(UC_PPC_REG_MSR, u.reg_read(UC_PPC_REG_MSR) | 0x2000)   # FP on
    u.reg_write(UC_PPC_REG_3, PLAYER)
    u.reg_write(UC_PPC_REG_10, krt)
    u.reg_write(UC_PPC_REG_30, 0)
    u.reg_write(UC_PPC_REG_1, STACK)
    u.emu_start(START, END)
    return struct.unpack(">i", struct.pack(">I", u.reg_read(UC_PPC_REG_30)))[0]


def main() -> int:
    rnd = random.Random(1)
    bad = n = 0
    for krt in sorted({k for row in KRT for k in row}):
        cases = [(krt, 0), (krt, krt), (1, 0), (3 * krt, krt // 2)]
        cases += [(f, rnd.randrange(0, f + 1)) for f in (rnd.randrange(krt // 2, 2 * krt) for _ in range(300))]
        for frames, first in cases:
            want = game(frames, first, krt)
            got = time_term(frames, krt) + first_place_term(first, krt)
            n += 1
            if want != got:
                bad += 1
                print(f"krt {krt} frames {frames} first {first}: game {want}, ours {got}")
    print(f"{n - bad} match, {bad} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
