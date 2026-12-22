"""A course's 3D shape for the map, decoded from the player's own disc: the collision mesh
(course.kcl inside Race/Course/<name>.szs), not the textured model.

Formats (mkwiiki.org, formerly wiki.tockdom.com): an .szs is a Yaz0-compressed U8 archive;
a KCL stores each triangle as a "prism": one corner, a face normal, three edge normals and a
height, from which the other two corners follow. Nothing here is shipped with the app: the mesh
is decoded on the player's machine and cached in the data folder.
"""
from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

# Race/Course/<name>.szs by the game's course id (krt.COURSE_NAMES order)
COURSE_FILES = (
    "castle_course", "farm_course", "kinoko_course", "volcano_course",
    "factory_course", "shopping_course", "boardcross_course", "truck_course",
    "beginner_course", "senior_course", "ridgehighway_course", "treehouse_course",
    "koopa_course", "rainbow_course", "desert_course", "water_course",
    "old_peach_gc", "old_mario_gc", "old_waluigi_gc", "old_donkey_gc",
    "old_falls_ds", "old_desert_ds", "old_garden_ds", "old_town_ds",
    "old_mario_sfc", "old_obake_sfc", "old_mario_64", "old_sherbet_64",
    "old_koopa_64", "old_donkey_64", "old_koopa_gba", "old_heyho_gba",
)

# KCL surface types (low 5 bits of a prism's flag) -> what the map draws, or None to skip.
ROAD, OFFROAD, BOOST, WALL, HAZARD, RAMP, JUMP_PAD = range(7)
SURFACE = {
    0x00: ROAD, 0x01: ROAD, 0x05: ROAD, 0x09: ROAD, 0x0B: ROAD, 0x13: ROAD, 0x15: ROAD,
    0x16: ROAD, 0x17: ROAD, 0x1D: ROAD,
    0x02: OFFROAD, 0x03: OFFROAD, 0x04: OFFROAD,
    0x06: BOOST, 0x07: RAMP, 0x08: JUMP_PAD,
    0x0C: WALL, 0x0F: WALL, 0x19: WALL, 0x1E: WALL,
    0x0A: HAZARD,
}   # invisible walls, fall boundaries, cannon and sound/effect triggers: not drawn

CACHE_VERSION = 2


class CourseError(Exception):
    pass


def yaz0(src: bytes) -> bytes:
    """Decompress Yaz0 (Nintendo's LZ77 variant): a flag byte per 8 chunks; a set bit copies a
    byte, a clear bit copies a run from earlier output (2 bytes, or 3 for runs of 18+)."""
    if src[:4] != b"Yaz0":
        raise CourseError("not Yaz0 data")
    try:
        return _yaz0(src)
    except IndexError:
        raise CourseError("Yaz0 data is cut short") from None


def _yaz0(src: bytes) -> bytes:
    size = struct.unpack_from(">I", src, 4)[0]
    out = bytearray()
    i, n = 16, len(src)
    while len(out) < size:
        if i >= n:
            raise CourseError("Yaz0 data is cut short")
        code = src[i]
        i += 1
        for _ in range(8):
            if len(out) >= size:
                break
            if code & 0x80:
                out.append(src[i])
                i += 1
            else:
                b1, b2 = src[i], src[i + 1]
                i += 2
                dist = ((b1 & 0x0F) << 8 | b2) + 1
                count = b1 >> 4
                if count == 0:
                    count = src[i] + 0x12
                    i += 1
                else:
                    count += 2
                s = len(out) - dist
                if s < 0:
                    raise CourseError("Yaz0 back-reference before the start")
                if dist >= count:
                    out += out[s:s + count]
                else:   # overlapping run: byte by byte
                    for k in range(count):
                        out.append(out[s + k])
            code = (code << 1) & 0xFF
    return bytes(out)


def u8(data: bytes) -> dict[str, bytes]:
    """The files of a U8 archive, by path ("./course.kcl" style names kept as stored, minus "./")."""
    if data[:4] != b"\x55\xAA\x38\x2D":
        raise CourseError("not a U8 archive")
    root = struct.unpack_from(">I", data, 4)[0]
    n = struct.unpack_from(">I", data, root + 8)[0]
    names = root + n * 12
    out: dict[str, bytes] = {}
    stack: list[tuple[int, str]] = [(n, "")]
    for i in range(1, n):
        while len(stack) > 1 and i >= stack[-1][0]:
            stack.pop()
        word, a, s = struct.unpack_from(">III", data, root + i * 12)
        at = names + (word & 0xFFFFFF)
        name = data[at:data.index(b"\0", at)].decode("latin-1")
        path = stack[-1][1] + name
        if word >> 24:
            stack.append((s, "" if name == "." else path + "/"))
        else:
            out[path] = data[a:a + s]
    return out


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def kcl(data: bytes) -> list[tuple[tuple, tuple, tuple, int]]:
    """Triangles (a, b, c, flag) of a KCL collision file."""
    if len(data) < 0x38:
        raise CourseError("KCL file too short")
    pos_off, nrm_off, prism_off, octree_off = struct.unpack_from(">IIII", data, 0)
    prism_off += 0x10   # stored one entry early: the octree counts prisms from 1
    if not (pos_off < nrm_off <= prism_off <= octree_off <= len(data)):
        raise CourseError("KCL offsets out of order")
    npos = (nrm_off - pos_off) // 12
    nnrm = (prism_off - nrm_off) // 12
    pos = [struct.unpack_from(">fff", data, pos_off + i * 12) for i in range(npos)]
    nrm = [struct.unpack_from(">fff", data, nrm_off + i * 12) for i in range(nnrm)]
    tris = []
    for o in range(prism_off, octree_off - 0xF, 0x10):
        h, pi, fi, e1, e2, e3, flag = struct.unpack_from(">fHHHHHH", data, o)
        if pi >= npos or max(fi, e1, e2, e3) >= nnrm:
            continue
        a, fn, en3 = pos[pi], nrm[fi], nrm[e3]
        ca, cb = _cross(nrm[e1], fn), _cross(nrm[e2], fn)
        da = sum(x * y for x, y in zip(ca, en3))
        db = sum(x * y for x, y in zip(cb, en3))
        if not da or not db:
            continue
        b = tuple(a[k] + cb[k] * h / db for k in range(3))
        c = tuple(a[k] + ca[k] * h / da for k in range(3))
        if any(abs(v) > 1e6 or v != v for v in b + c):   # NaN / garbage
            continue
        tris.append((a, b, c, flag))
    return tris


def kmp_start(data: bytes) -> dict:
    """Where the race starts, from course.kmp: the start position (KTPT: position, then rotation
    in degrees) and the finish line, the checkpoint of type 0 (CKPT: left x/z, right x/z, respawn,
    type, previous, next). {} when the file doesn't say."""
    if data[:4] != b"RKMD" or len(data) < 0x10:
        return {}
    n, head = struct.unpack_from(">HH", data, 8)
    out: dict = {}
    try:
        for off in struct.unpack_from(f">{n}I", data, 0x10):
            at = head + off
            magic, count = data[at:at + 4], struct.unpack_from(">H", data, at + 4)[0]
            if magic == b"KTPT" and count:
                x, y, z, _, ry, _ = struct.unpack_from(">6f", data, at + 8)
                out["start"] = {"pos": [round(x), round(y), round(z)], "yaw": round(ry, 1)}
            elif magic == b"CKPT":
                for i in range(count):
                    x1, z1, x2, z2, _, kind, _, _ = struct.unpack_from(">4f4B", data, at + 8 + i * 0x14)
                    if kind == 0:
                        out["finish"] = [[round(x1), round(z1)], [round(x2), round(z2)]]
                        break
    except struct.error:
        return {}
    return out


def course_mesh(szs: bytes) -> dict:
    """The map's mesh from a course .szs: triangles quantised to 16 bits in a bounding box.
    {"bounds": [minx, miny, minz, maxx, maxy, maxz], "pos": base64 u16 x 9 per triangle
    (little-endian), "kind": base64 u8 per triangle (ROAD..JUMP_PAD), "count": n,
    "start": {...}, "finish": [[x, z], [x, z]]} (the last two from course.kmp, when present)."""
    files = u8(yaz0(szs) if szs[:4] == b"Yaz0" else szs)
    raw = next((v for k, v in files.items() if k.rsplit("/", 1)[-1] == "course.kcl"), None)
    if raw is None:
        raise CourseError("the course has no course.kcl")
    tris = [(a, b, c, SURFACE[f & 0x1F]) for a, b, c, f in kcl(raw) if (f & 0x1F) in SURFACE]
    if not tris:
        raise CourseError("the course's collision mesh is empty")
    lo = [min(v[k] for t in tris for v in t[:3]) for k in range(3)]
    hi = [max(v[k] for t in tris for v in t[:3]) for k in range(3)]
    span = [(h - l) or 1.0 for l, h in zip(lo, hi)]
    q = bytearray()
    for t in tris:
        for v in t[:3]:
            q += struct.pack("<3H", *(round((v[k] - lo[k]) / span[k] * 65535) for k in range(3)))
    kmp = next((v for k, v in files.items() if k.rsplit("/", 1)[-1] == "course.kmp"), b"")
    return {"bounds": [round(x, 1) for x in lo + hi], "count": len(tris),
            "pos": base64.b64encode(bytes(q)).decode(),
            "kind": base64.b64encode(bytes(t[3] for t in tris)).decode(), **kmp_start(kmp)}


def load(disc_path: Path | None, course: int, cache_dir: Path) -> dict:
    """The mesh for a course id: from the cache, else decoded from the disc and cached.
    Raises CourseError / disc.DiscError with a message for the page."""
    if not 0 <= course < len(COURSE_FILES):
        raise CourseError("unknown course")
    name = COURSE_FILES[course]
    cache = cache_dir / f"{name}.json"   # the collision is the same on every region's disc
    try:
        m = json.loads(cache.read_text())
        if m.get("v") == CACHE_VERSION:
            return m
    except (OSError, ValueError):
        pass
    if disc_path is None:
        raise CourseError("No Mario Kart Wii disc found in Dolphin's game folders.")
    from .disc import open_disc
    d = open_disc(disc_path)
    try:
        m = course_mesh(d.file(f"Race/Course/{name}.szs"))
    finally:
        d.close()
    m["v"] = CACHE_VERSION
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps(m, separators=(",", ":")))
        tmp.replace(cache)
    except OSError:
        pass
    return m
