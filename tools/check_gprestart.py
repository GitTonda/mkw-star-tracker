"""Run the Grand Prix Restart code's blocks in a PowerPC emulator: the button list it returns, what
Restart does to a GP's menu scenario (and that it leaves other modes alone), and that re-initing the race
scene in a GP becomes a full scene change.
Dev only:  uv run --with unicorn python tools/check_gprestart.py
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_0, UC_PPC_REG_12, UC_PPC_REG_28
from mkw_star_tracker import patches
from tests.test_patches import gecko_blocks
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gprestart import ADDR

def c2(region, n):
    return [b for b in gecko_blocks(patches.GP_RESTART[region]) if b[0] == "C2"][n][2]

def emu(words, setup, stop_at_end=True, stops=()):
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
        if addr in (end, 0x81700000, *stops) or addr >= end - 4 and uc.mem_read(addr, 4) == b"\x60\x00\x00\x00":
            hit["at"] = addr; uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, hook)
    u.emu_start(0x81000000, end + 0x100, count=5000)
    return u, hit.get("at")

RC = 0x80A00000
def scenario(u, mode, cup, race, players=12):
    put = lambda a, f, *v: u.mem_write(a, struct.pack(">" + f, *v))
    for m in (RC + 0x20, RC + 0xC10):
        put(m + 0xB50, "I", mode)
        put(m + 4, "B", players); put(m + 0xB68, "I", cup); put(m + 0xB6C, "B", race); put(m + 0xB48, "I", 0x1F)
        for i in range(12):
            p = m + 8 + i * 0xF0
            put(p + 0xD8, "HHHhBBBB", 30 + i, 45 + i, 7, -1200 + i, 3 + i % 5, 3 + i % 5, 0, 0)
            put(p + 0xC, "I", 40 + i)   # the character, must stay
    u.reg_write(UC_PPC_REG_3, RC); u.reg_write(UC_PPC_REG_0, 0)

def show(u, m=RC + 0xC10):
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
    for ids, moved in (((0, 2, 1), True), ((0, 2, 5, 6, 1), False), ((0, 1), False), ((7, 2, 1), False)):
        PAGE, BTN = 0x80B00000, 0x80B10000
        def setup(u, ids=ids):
            put = lambda a, f, *v: u.mem_write(a, struct.pack(">" + f, *v))
            put(PAGE + 0x48, "I", BTN); put(PAGE + 0x54, "I", len(ids)); put(PAGE + 4, "I", 0x27)
            for i, b in enumerate(ids):
                put(BTN + i * 0x254 + 0x240, "I", b); put(BTN + i * 0x254 + 8, "f", 99.0); put(BTN + i * 0x254 + 0x20, "f", 99.0)
            u.reg_write(UC_PPC_REG_28, PAGE)
        u, at = emu(c2(region, 1), setup)
        ys = [struct.unpack(">ff", bytes(u.mem_read(BTN + i * 0x254 + 8, 4)) + bytes(u.mem_read(BTN + i * 0x254 + 0x20, 4))) for i in range(len(ids))]
        ok = all(a == b for a, b in ys) and (([a for a, _ in ys] == [-35.0, -100.0, -165.0]) == moved) and (moved or all(a == 99.0 for a, _ in ys))
        print(f"  buttons {ids}: {'moved' if moved else 'left alone'} {ok and u.reg_read(UC_PPC_REG_0) == 0x27}")
    for cup in range(8):
        u, at = emu(c2(region, 2), lambda u: scenario(u, 0, cup, 2))
        ok = all(show(u, RC + 0x20) == show(u, RC + 0xC10) for _ in [0])
        course, race, ps = show(u)
        ok = ok and (race == 0 and all(p[:4] == (0, 0, 0, 0) and p[4] == p[5] == 12 - i and p[6] == 40 + i for i, p in enumerate(ps))
              and u.mem_read(RC + 0x1764, 4) == b"\0\0\0\0")
        print(f"  cup {cup}: course {course:#04x} race {race} players reset {ok}")
    u, at = emu(c2(region, 2), lambda u: scenario(u, 2, 3, 0))   # time trial: untouched
    course, race, ps = show(u)
    print("  time trial untouched:", course == 0x1F and ps[0][:2] == (30, 45))

    a = ADDR[region]
    SM, SCENE = 0x80C00000, 0x80C10000
    for scene, mode, rc_set, swapped in ((2, 0, True, True), (2, 1, True, False), (1, 0, True, False), (2, 0, False, False)):
        def setup(u, scene=scene, mode=mode, rc_set=rc_set):
            put = lambda adr, f, *v: u.mem_write(adr, struct.pack(">" + f, *v))
            put(SM + 0xC, "I", SCENE); put(SM + 0x18, "I", scene)
            put(a["race_config"], "I", RC if rc_set else 0); put(RC + 0x20 + 0xB50, "I", mode)
            u.reg_write(UC_PPC_REG_3, SM)
        u, at = emu(c2(region, 3), setup, stops=(a["sibling"],))
        went = at == a["sibling"]
        ok = went == swapped and (u.reg_read(UC_PPC_REG_3) == SM and u.reg_read(UC_PPC_REG_4) == 2 if went
                                   else u.reg_read(UC_PPC_REG_3) == SCENE)
        print(f"  reinit scene {scene} mode {mode} rc {rc_set}: {'full change' if went else 'reinit as before'} {ok}")
