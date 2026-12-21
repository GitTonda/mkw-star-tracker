"""Run the Mini-turbo Meter's number block (patches.MT_METER) in a PowerPC emulator with a fake kart,
for every disc and drift state, and print the text the game would get. swprintf and the HUD's
set-text function are stubbed in Python. Dev only:  uv run --with unicorn python tools/check_hudcodes.py
"""
import struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.ppc_const import UC_PPC_REG_PC, UC_PPC_REG_LR, UC_PPC_REG_1, UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_5, UC_PPC_REG_6, UC_PPC_REG_30, UC_PPC_REG_31
from mkw_star_tracker import patches
from mkw_star_tracker.game import RACE_CONFIG, KART_OBJ_MGR
from tests.test_patches import gecko_blocks

FUNCS = {"RMCP01": (0x80017814, 0x8063DDB4), "RMCE01": (0x80016CB4, 0x8060C994),
         "RMCJ01": (0x80017738, 0x8063D420), "RMCK01": (0x8001787C, 0x8062C0CC)}

def run(region, state, mt, smt, bike, idx_flag=0):
    meter, speedo = gecko_blocks(patches.MT_METER[region]), gecko_blocks(patches.SPEEDOMETER[region])
    words = next(m for m, s in zip(meter, speedo) if m != s)[2]
    code = b"".join(bytes.fromhex(w) for w in words[:-1])   # without the handler's 00000000
    end = 0x81000000 + len(code) - 4                         # the replaced instruction: stop there
    u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0x80000000, 0x01800000)
    put = lambda a, f, *v: u.mem_write(a, struct.pack(">" + f, *v))
    u.mem_write(0x81000000, code)
    printf, settext = FUNCS[region]
    put(printf, "I", 0x4E800020); put(settext, "I", 0x4E800020)
    rc, kom, ko, ptrs, km, ks = 0x80A00000, 0x80A20000, 0x80A22000, 0x80A22100, 0x80A28000, 0x80A23000
    put(RACE_CONFIG[region], "I", rc); put(KART_OBJ_MGR[region], "I", kom)
    put(rc + 0xB84, "B", 0); put(kom + 0x20, "I", 0x80A21000); put(0x80A21000, "I", ko)
    put(ko, "I", ptrs); put(ptrs + 0x28, "I", km); put(ko + 0x14, "I", ks); put(ks, "I", 1 if bike else 0)
    put(km + 0xFC, "hHH", state, mt, smt)
    ctrl, sp = 0x80F00000, 0x80E00000
    put(ctrl + 0x81, "B", idx_flag); put(ctrl + 0x190, "B", 0)
    u.mem_write(sp, b"\xAA" * 0x100)   # garbage where the text goes
    out = {}
    def utf16(a):
        s = []
        while True:
            c = struct.unpack(">H", u.mem_read(a, 2))[0]
            if c == 0: return s
            s.append(c); a += 2
    def hook(uc, addr, size, _):
        if addr == printf:
            buf, n, fmt, val = (uc.reg_read(r) for r in (UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_5, UC_PPC_REG_6))
            f, res, i = utf16(fmt), [], 0
            while i < len(f):
                if f[i] == 0x25 and i + 1 < len(f) and f[i + 1] == 0x64:
                    res += [ord(ch) for ch in str(struct.unpack(">i", struct.pack(">I", val))[0])]; i += 2
                else:
                    res.append(f[i]); i += 1
            res = res[:n - 1] + [0]
            uc.mem_write(buf, b"".join(struct.pack(">H", c) for c in res))
            out["printf_n"] = n
        if addr == settext:
            out["text"] = utf16(uc.reg_read(UC_PPC_REG_4)); out["ctrl"] = uc.reg_read(UC_PPC_REG_3)
        if addr == end:
            uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, hook)
    u.reg_write(UC_PPC_REG_1, sp); u.reg_write(UC_PPC_REG_30, ctrl); u.reg_write(UC_PPC_REG_LR, 0x81F00000)
    u.emu_start(0x81000000, 0x81000000 + len(code) + 0x100, count=5000)
    assert u.reg_read(UC_PPC_REG_PC) == end, hex(u.reg_read(UC_PPC_REG_PC))
    return out

def show(t):
    if t is None: return None
    s, i = "", 0
    while i < len(t):
        if t[i] == 0x1A:
            s += f"<color {t[i+3]:02X}>"; i += 4; continue
        c = t[i]; s += str(c - 0x2460) if 0x2460 <= c <= 0x2469 else f"[{c:04X}]"; i += 1
    return s

cases = [("not drifting", 0, 0, 0, False), ("start", 1, 0, 0, False), ("blue half", 1, 135, 0, False),
         ("blue 269", 1, 269, 0, False), ("kart orange 1/3", 2, 270, 100, False), ("kart orange ready", 3, 270, 300, False),
         ("bike half", 1, 135, 0, True), ("bike blue ready", 2, 270, 0, True), ("odd state 7", 7, 5, 5, False)]
for region in FUNCS:
    for name, st, mt, smt, bike in cases:
        o = run(region, st, mt, smt, bike)
        print(f"{region} {name:18s} -> {show(o.get('text'))!r}")
o = run("RMCP01", 1, 100, 0, False, idx_flag=1)
print("not a speedometer control ->", o)


# ---------- HUD ----------
from tools.hudcodes import SYSTEM_MANAGER  # noqa: E402

def block(code, i):
    return gecko_blocks(code)[i][2]

ALL = ["speedometer", "mt_meter", "ingame_score"]

def run_text(region, tag, state=1, mt=135, mailbox=None, frames=1, screen=0):
    """The HUD per-frame block for a control with this tag: what text it sets (None: leaves it).
    mailbox(u, addr) may fill the score's mailbox before each frame."""
    words = block(patches.hud_code(region, ALL), 4)
    code = b"".join(bytes.fromhex(w) for w in words[:-1])
    end = 0x81000000 + len(code) - 4
    while struct.unpack(">I", code[end - 0x81000000:end - 0x81000000 + 4])[0] == 0x60000000:
        end -= 4
    u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0x80000000, 0x01800000)
    put = lambda a, f, *v: u.mem_write(a, struct.pack(">" + f, *v))
    u.mem_write(0x81000000, code)
    printf, settext = FUNCS[region]
    put(printf, "I", 0x4E800020); put(settext, "I", 0x4E800020)
    rc, kom, ko, ptrs, km, ks = 0x80A00000, 0x80A20000, 0x80A22000, 0x80A22100, 0x80A28000, 0x80A23000
    put(RACE_CONFIG[region], "I", rc); put(KART_OBJ_MGR[region], "I", kom)
    put(rc + 0xB84, "B", 0); put(rc + 0xF4, "I", 2); put(kom + 0x20, "I", 0x80A21000); put(0x80A21000, "I", ko)
    put(ko, "I", ptrs); put(ptrs + 0x28, "I", km); put(ko + 0x14, "I", ks); put(ks, "I", 0)
    put(km + 0xFC, "hHH", state, mt, 0); put(km + 0x20, "f", 87.5)
    ctrl, sp = 0x80F00000, 0x80E00000
    put(ctrl + 0x81, "B", tag); put(ctrl + 0x190, "B", screen)
    out = {}
    def utf16(a):
        s = []
        while True:
            c = struct.unpack(">H", u.mem_read(a, 2))[0]
            if c == 0: return s
            s.append(c); a += 2
    def hook(uc, addr, size, _):
        if addr == printf:
            fmt = utf16(uc.reg_read(UC_PPC_REG_5))
            out["fmt"] = "".join(chr(c) if 32 <= c < 127 else "." for c in fmt)
            val = uc.reg_read(UC_PPC_REG_6)
            txt = fmt[:4] + [ord(ch) for ch in str(struct.unpack(">i", struct.pack(">I", val))[0])] + [0] \
                if "%d" in out["fmt"] else fmt[:4] + [ord(c) for c in "87.50"] + [0]
            uc.mem_write(uc.reg_read(UC_PPC_REG_3), b"".join(struct.pack(">H", c) for c in txt))
        if addr == settext:
            out["text"] = utf16(uc.reg_read(UC_PPC_REG_4))
        if addr == end:
            out["ended"] = True; uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, hook)
    from unicorn.ppc_const import UC_PPC_REG_MSR
    u.reg_write(UC_PPC_REG_MSR, u.reg_read(UC_PPC_REG_MSR) | 0x2000)   # floating point on, as in the game
    box = 0x81000000 + code.find(b"STRKHUD1")
    for f in range(frames):
        if mailbox:
            mailbox(u, box, f)
        out.pop("ended", None); out.pop("text", None)
        u.reg_write(UC_PPC_REG_1, sp); u.reg_write(UC_PPC_REG_30, ctrl); u.reg_write(UC_PPC_REG_LR, 0x81F00000)
        u.emu_start(0x81000000, 0x81000000 + len(code) + 0x100, count=5000)
        assert out.get("ended"), hex(u.reg_read(UC_PPC_REG_PC))
    return out

def run_place(region, r21, aspect=1, screen="1", r17=0, parts=ALL):
    """The HUD placing block after a battle point control is loaded: the tag, x/y and where it goes next."""
    from unicorn.ppc_const import UC_PPC_REG_17, UC_PPC_REG_20, UC_PPC_REG_21
    words = block(patches.hud_code(region, parts), 3)
    code = b"".join(bytes.fromhex(w) for w in words[:-1])
    G = 0x80836000
    u = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
    u.mem_map(0x80000000, 0x01800000)
    put = lambda a, f, *v: u.mem_write(a, struct.pack(">" + f, *v))
    u.mem_write(0x81000000, code)
    sm = 0x80B00000
    put(SYSTEM_MANAGER[region], "I", sm); put(sm + 0x58, "I", aspect)
    ctrl, lay, pane = 0x80F00000, 0x80F01000, 0x80F02000
    put(ctrl + 0xBC, "I", lay); put(lay + 0x14, "I", lay + 0x100); put(lay + 0x110, "I", pane)
    sp = 0x80E00000
    put(sp + 0x16, "B", ord(screen))
    stop = {G - 0x6C, G + 0x6C}
    orig_at = 0x81000000 + max(i for i in range(0, len(code), 4) if code[i:i + 4] == bytes.fromhex("38600208"))
    out = {}
    def hook(uc, addr, size, _):
        if addr in stop or addr == orig_at:
            out["next"] = {G - 0x6C: "make another", G + 0x6C: "skip add-point", orig_at: "game goes on"}[addr]
            uc.emu_stop()
    u.hook_add(UC_HOOK_CODE, hook)
    u.reg_write(UC_PPC_REG_1, sp); u.reg_write(UC_PPC_REG_20, ctrl); u.reg_write(UC_PPC_REG_21, r21)
    u.reg_write(UC_PPC_REG_17, r17); u.reg_write(UC_PPC_REG_LR, G)
    u.emu_start(0x81000000, 0x81000000 + len(code), count=2000)
    x, y = (struct.unpack(">f", bytes(u.mem_read(ctrl + o, 2)) + b"\0\0")[0] for o in (0x1C, 0x20))
    return {"tag": u.mem_read(ctrl + 0x81, 1)[0], "x": x, "y": y, "r21": hex(u.reg_read(UC_PPC_REG_21)),
            "scale": struct.unpack(">f", bytes(u.mem_read(pane + 0x40, 4)))[0], **out}

def score_text(text, colour=0x33):
    return [0x1A, 0x0800, 0x0001, colour] + [ord(c) for c in text] + [0]

def write_box(u, box, text, beat):
    u.mem_write(box + 0x14, b"".join(struct.pack(">H", c) for c in text))
    u.mem_write(box + 8, struct.pack(">I", beat))

def walk(region, parts, r21):
    """Every placing step for one player, as the game would run it, until the game goes on."""
    steps = []
    for _ in range(6):
        o = run_place(region, r21, parts=parts)
        steps.append((o["tag"], o["y"], o["next"]))
        r21 = int(o["r21"], 16)
        if o["next"] != "make another":
            return steps, r21
    raise AssertionError("never stops")

print("\nHUD")
for region in FUNCS:
    for tag in (0, 1, 2):
        o = run_text(region, tag)
        print(f"{region} tag {tag}: fmt={o.get('fmt')!r} text={show(o.get('text')) if 'text' in o else None!r}")
    live = run_text(region, 3, frames=3, mailbox=lambda u, b, f: write_box(u, b, score_text("+120"), f + 1))
    stale = run_text(region, 3, frames=100, mailbox=lambda u, b, f: write_box(u, b, score_text("+120"), 7))
    empty = run_text(region, 3, frames=2, mailbox=lambda u, b, f: write_box(u, b, [0], f + 1))
    other = run_text(region, 3, frames=2, screen=1, mailbox=lambda u, b, f: write_box(u, b, score_text("+120"), f + 1))
    print(f"{region} score live={show(live.get('text'))!r} [{''.join(chr(c) for c in live['text'][4:])}] "
          f"stale={show(stale.get('text'))!r} empty={show(empty.get('text'))!r} 2nd screen={show(other.get('text'))!r}")
    for parts in (["speedometer", "mt_meter"], ["ingame_score"], ALL):
        for r21 in (0, 0x80):
            steps, end = walk(region, parts, r21)
            print(f"{region} {'+'.join(p[:5] for p in parts):24s} {'battle' if r21 else 'race  '} {steps} r21 after={hex(end)}")
