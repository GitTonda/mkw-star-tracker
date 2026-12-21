"""Run the Grand Prix Restart code's blocks in a PowerPC emulator: the button list it returns, and what
Restart does to a GP's menu scenario (and that it leaves other modes alone).
Dev only:  uv run --with unicorn python tools/check_gprestart.py
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_3, UC_PPC_REG_0, UC_PPC_REG_12
from mkw_star_tracker import patches
from tests.test_patches import gecko_blocks

def c2(region, n):
    return [b for b in gecko_blocks(patches.GP_RESTART[region]) if b[0] == "C2"][n][2]

def emu(words, setup, stop_at_end=True):
    code = b"".join(bytes.fromhex(w) for w in words[:-1])
    u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0x80000000, 0x01800000)
    u.mem_write(0x81000000, code)
    setup(u)
    end = 0x81000000 + len(code)
    u.reg_write(UC_PPC_REG_LR, 0x81700000)
    u.mem_write(0x81700000, b"\x48\x00\x00\x00")
    hit = {}
    def hook(uc, addr, size, _):
        if addr in (end, 0x81700000) or addr >= end - 4 and uc.mem_read(addr, 4) == b"\x60\x00\x00\x00":
            hit["at"] = addr; uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, hook)
    u.emu_start(0x81000000, end + 0x100, count=5000)
    return u, hit.get("at")

RC = 0x80A00000
def scenario(u, mode, cup, race, players=12):
    put = lambda a, f, *v: u.mem_write(a, struct.pack(">" + f, *v))
    put(RC + 0x20 + 0xB50, "I", mode)
    m = RC + 0xC10
    put(m + 4, "B", players); put(m + 0xB68, "I", cup); put(m + 0xB6C, "B", race); put(m + 0xB48, "I", 0x1F)
    for i in range(12):
        p = m + 8 + i * 0xF0
        put(p + 0xD8, "HHHhBBBB", 30 + i, 45 + i, 7, -1200 + i, 3 + i % 5, 3 + i % 5, 0, 0)
        put(p + 0xC, "I", 40 + i)   # the character, must stay
    u.reg_write(UC_PPC_REG_3, RC); u.reg_write(UC_PPC_REG_0, 0)

def show(u):
    m = RC + 0xC10
    course, = struct.unpack(">I", u.mem_read(m + 0xB48, 4)); race = u.mem_read(m + 0xB6C, 1)[0]
    ps = []
    for i in range(12):
        p = m + 8 + i * 0xF0
        prev, score, dc, hidden, r1, r2, z1, z2 = struct.unpack(">HHHhBBBB", u.mem_read(p + 0xD8, 12))
        ch, = struct.unpack(">I", u.mem_read(p + 0xC, 4))
        ps.append((prev, score, dc, hidden, r1, r2, ch))
    return course, race, ps

for region in ("RMCP01", "RMCE01", "RMCJ01", "RMCK01"):
    u, at = emu(c2(region, 0), lambda u: u.reg_write(UC_PPC_REG_12, 0))
    lst = struct.unpack(">III", u.mem_read(u.reg_read(UC_PPC_REG_3), 12))
    print(region, "buttons", lst, "returned to caller", hex(at))
    for cup in range(8):
        u, at = emu(c2(region, 1), lambda u: scenario(u, 0, cup, 2))
        course, race, ps = show(u)
        ok = (race == 0 and all(p[:4] == (0, 0, 0, 0) and p[4] == p[5] == 12 - i and p[6] == 40 + i for i, p in enumerate(ps))
              and u.mem_read(RC + 0x1764, 4) == b"\0\0\0\0")
        print(f"  cup {cup}: course {course:#04x} race {race} players reset {ok}")
    u, at = emu(c2(region, 1), lambda u: scenario(u, 2, 3, 0))   # time trial: untouched
    course, race, ps = show(u)
    print("  time trial untouched:", course == 0x1F and ps[0][:2] == (30, 45))
