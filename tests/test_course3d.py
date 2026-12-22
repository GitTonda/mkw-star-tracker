"""The 3D map's readers, on small files built here: no game data in the repo."""
import base64
import bz2
import http.client
import json
import math
import struct
import tempfile
import unittest
from pathlib import Path

from mkw_star_tracker import course3d, disc, web


# --- builders ---------------------------------------------------------------------------------

def yaz0_literal(data: bytes) -> bytes:
    """Yaz0 with every byte stored as-is (valid, just not smaller)."""
    out = bytearray(b"Yaz0" + struct.pack(">I", len(data)) + bytes(8))
    for i in range(0, len(data), 8):
        out.append(0xFF)
        out += data[i:i + 8]
    return bytes(out)


def u8_archive(files: dict[str, bytes]) -> bytes:
    """A U8 archive of top-level files and one level of folders ("dir/name")."""
    tree: dict[str, dict] = {}
    for path, data in files.items():
        d, _, n = path.rpartition("/")
        tree.setdefault(d, {})[n] = data
    nodes, names, blobs = [], bytearray(b"\0"), []

    def name(s):
        off = len(names)
        names.extend(s.encode() + b"\0")
        return off
    nodes.append([1, 0, 0, 0])              # root; end index filled in below
    for n, data in tree.get("", {}).items():
        nodes.append([0, name(n), data, len(data)])
    for d, entries in tree.items():
        if not d:
            continue
        di = len(nodes)
        nodes.append([1, name(d), 0, 0])
        for n, data in entries.items():
            nodes.append([0, name(n), data, len(data)])
        nodes[di][3] = len(nodes)
    nodes[0][3] = len(nodes)
    root = 0x20
    data_at = (root + len(nodes) * 12 + len(names) + 31) & ~31
    body = bytearray()
    raw = bytearray()
    for t, nm, a, s in nodes:
        if t == 0:
            off = data_at + len(body)
            body += a + bytes((-len(a)) % 32)
            a = off
        raw += struct.pack(">III", t << 24 | nm, a, s)
    head = b"\x55\xAA\x38\x2D" + struct.pack(">III", root, len(raw) + len(names), data_at) + bytes(16)
    out = bytearray(head + raw + names)
    out += bytes(data_at - len(out))
    return bytes(out + body)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def kcl_file(tris: list[tuple]) -> bytes:
    """A KCL with one prism per (a, b, c, flag), worked out the way the game stores them."""
    pos, nrm, prisms = [], [], []
    for a, b, c, flag in tris:
        ab = [b[i] - a[i] for i in range(3)]
        ac = [c[i] - a[i] for i in range(3)]
        fn = _cross(ab, ac)
        fl = math.hypot(*fn)
        fn = tuple(v / fl for v in fn)
        unit = lambda v: tuple(x / math.hypot(*v) for x in v)  # noqa: E731
        en1 = unit(_cross(fn, ac))
        en2 = unit(_cross(fn, ab))
        bc = [c[i] - b[i] for i in range(3)]
        en3 = unit(_cross(bc, fn))
        if sum((a[i] - b[i]) * en3[i] for i in range(3)) > 0:   # point away from a
            en3 = tuple(-v for v in en3)
        h = sum((b[i] - a[i]) * en3[i] for i in range(3))
        pi, ni = len(pos), len(nrm)
        pos.append(a)
        nrm += [fn, en1, en2, en3]
        prisms.append(struct.pack(">fHHHHHH", h, pi, ni, ni + 1, ni + 2, ni + 3, flag))
    pos_off = 0x3C
    nrm_off = pos_off + 12 * len(pos)
    prism_off = nrm_off + 12 * len(nrm)
    octree = prism_off + 0x10 * len(prisms)
    head = struct.pack(">IIIIf", pos_off, nrm_off, prism_off - 0x10, octree, 300.0) + bytes(0x3C - 20)
    body = b"".join(struct.pack(">fff", *p) for p in pos) + b"".join(struct.pack(">fff", *n) for n in nrm)
    return head + body + b"".join(prisms) + bytes(8)


TRI = ((0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (0.0, 0.0, 100.0))


def course_szs() -> bytes:
    k = kcl_file([(*TRI, 0x00), ((0.0, 0.0, 0.0), (0.0, 50.0, 0.0), (100.0, 0.0, 0.0), 0x0C),
                  ((0.0, 0.0, 0.0), (0.0, 0.0, -10.0), (-10.0, 0.0, 0.0), 0x10)])   # fall boundary: skipped
    return yaz0_literal(u8_archive({"./course.kcl": k, "./course.kmp": b"RKMD", "./obj.kcl": b"x"}))


def fst(files: dict[str, tuple[int, int]]) -> bytes:
    """A Wii FST: top-level files and one folder level, offsets given in bytes."""
    tree: dict[str, dict] = {}
    for path, v in files.items():
        d, _, n = path.rpartition("/")
        tree.setdefault(d, {})[n] = v
    nodes, names = [[1, 0, 0, 0]], bytearray()

    def name(s):
        off = len(names)
        names.extend(s.encode() + b"\0")
        return off
    for n, (o, s) in tree.get("", {}).items():
        nodes.append([0, name(n), o >> 2, s])
    for d, entries in tree.items():
        if not d:
            continue
        di = len(nodes)
        nodes.append([1, name(d), 0, 0])
        for n, (o, s) in entries.items():
            nodes.append([0, name(n), o >> 2, s])
        nodes[di][3] = len(nodes)
    nodes[0][3] = len(nodes)
    return b"".join(struct.pack(">III", t << 24 | nm, a, s) for t, nm, a, s in nodes) + bytes(names)


def partition_data(files: dict[str, bytes], size: int) -> bytes:
    """A game partition's (decrypted, hashless) data: boot.bin, FST and the files."""
    out = bytearray(size)
    out[:6] = b"RMCE01"
    at, table = 0x2000, {}
    for p, data in files.items():
        out[at:at + len(data)] = data
        table[p] = (at, len(data))
        at = (at + len(data) + 0x3F) & ~0x3F
    f = fst(table)
    fst_at = (at + 0x3F) & ~0x3F
    out[fst_at:fst_at + len(f)] = f
    struct.pack_into(">II", out, 0x424, fst_at >> 2, (len(f) + 3) >> 2)
    return bytes(out)


# --- tests ------------------------------------------------------------------------------------

class Yaz0(unittest.TestCase):
    def test_literals_short_and_long_runs(self):
        # 'a' 'b' 'c' literals, a 5-byte run 3 back, then an 18-byte run (3-byte form) 3 back
        src = b"Yaz0" + struct.pack(">I", 26) + bytes(8) + bytes([0b11100000]) + b"abc" + bytes([0x30, 0x02, 0x00, 0x02, 0x00])
        self.assertEqual(course3d.yaz0(src), (b"abc" * 9)[:26])

    def test_literal_only_round_trip(self):
        data = bytes(range(256)) * 3
        self.assertEqual(course3d.yaz0(yaz0_literal(data)), data)

    def test_garbage_is_refused(self):
        with self.assertRaises(course3d.CourseError):
            course3d.yaz0(b"Yaz1" + bytes(12))
        with self.assertRaises(course3d.CourseError):   # promises more than it holds
            course3d.yaz0(b"Yaz0" + struct.pack(">I", 100) + bytes(8) + b"\xff" + b"ab")


class U8(unittest.TestCase):
    def test_files_and_folders(self):
        arc = u8_archive({"a.bin": b"hello", "sub/b.bin": b"world!", "c.bin": b""})
        self.assertEqual(course3d.u8(arc), {"a.bin": b"hello", "c.bin": b"", "sub/b.bin": b"world!"})

    def test_not_u8(self):
        with self.assertRaises(course3d.CourseError):
            course3d.u8(b"RARC" + bytes(40))


class Kcl(unittest.TestCase):
    def test_prism_gives_back_the_triangle(self):
        [(a, b, c, flag)] = course3d.kcl(kcl_file([(*TRI, 0x1A3)]))
        self.assertEqual(flag, 0x1A3)
        for got, want in zip((a, b, c), TRI):
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=2)

    def test_slanted_triangle(self):
        tri = ((10.0, 5.0, -3.0), (60.0, 25.0, 4.0), (-7.0, 40.0, 80.0))
        [(a, b, c, _)] = course3d.kcl(kcl_file([(*tri, 0)]))
        for got, want in zip((a, b, c), tri):
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=2)

    def test_bad_header(self):
        with self.assertRaises(course3d.CourseError):
            course3d.kcl(bytes(0x20))
        with self.assertRaises(course3d.CourseError):
            course3d.kcl(struct.pack(">IIII", 0x100, 0x50, 0x60, 0x70) + bytes(0x40))


class Mesh(unittest.TestCase):
    def test_course_mesh_keeps_drawn_surfaces_only(self):
        m = course3d.course_mesh(course_szs())
        self.assertEqual(m["count"], 2)                     # road + wall; the fall boundary is left out
        self.assertEqual(list(base64.b64decode(m["kind"])), [course3d.ROAD, course3d.WALL])
        x0, y0, z0, x1, y1, z1 = m["bounds"]
        self.assertEqual((x0, y0, z0, x1, y1, z1), (0, 0, 0, 100, 50, 100))
        q = struct.unpack("<18H", base64.b64decode(m["pos"]))
        corners = [tuple(round(lo + q[i + k] / 65535 * (hi - lo)) for k, (lo, hi) in
                         enumerate(((x0, x1), (y0, y1), (z0, z1)))) for i in range(0, 9, 3)]
        self.assertEqual(corners, [(0, 0, 0), (100, 0, 0), (0, 0, 100)])

    def test_missing_kcl(self):
        with self.assertRaises(course3d.CourseError):
            course3d.course_mesh(yaz0_literal(u8_archive({"course.kmp": b"x"})))

    def test_load_decodes_once_then_uses_the_cache(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "game"
            (root / "files" / "Race" / "Course").mkdir(parents=True)
            szs = root / "files" / "Race" / "Course" / "castle_course.szs"
            szs.write_bytes(course_szs())
            cache = Path(t) / "cache"
            m = course3d.load(root, 0, cache)
            self.assertEqual(m["count"], 2)
            szs.unlink()
            self.assertEqual(course3d.load(root, 0, cache)["pos"], m["pos"])   # no disc needed now
            with self.assertRaises(course3d.CourseError):
                course3d.load(None, 1, cache)
            with self.assertRaises(course3d.CourseError):
                course3d.load(root, 40, cache)

    def test_every_course_has_a_file(self):
        self.assertEqual(len(course3d.COURSE_FILES), 32)
        self.assertEqual(len(set(course3d.COURSE_FILES)), 32)


def kmp_file(start=(100.0, 50.0, 200.0, 0.0, 90.0, 0.0), finish=(-500.0, 300.0, 500.0, 300.0)) -> bytes:
    """A course.kmp with KTPT and CKPT (two checkpoints, the second the finish line)."""
    ktpt = b"KTPT" + struct.pack(">HH", 1, 0) + struct.pack(">6fhH", *start, -1, 0)
    ckpt = b"CKPT" + struct.pack(">HH", 2, 0) + struct.pack(">4f4B", 0, 0, 1, 1, 0, 0xFF, 0xFF, 1) \
        + struct.pack(">4f4B", *finish, 0, 0, 0, 0xFF)
    secs = [b"ENPT" + struct.pack(">HH", 0, 0), ktpt, ckpt]
    head = 0x10 + 4 * len(secs)
    offs, body = [], b""
    for sec in secs:
        offs.append(len(body))
        body += sec
    return b"RKMD" + struct.pack(">IHHI", head + len(body), len(secs), head, 2520) + struct.pack(f">{len(secs)}I", *offs) + body


class Kmp(unittest.TestCase):
    def test_start_and_finish_line(self):
        self.assertEqual(course3d.kmp_start(kmp_file()),
                         {"start": {"pos": [100, 50, 200], "yaw": 90.0}, "finish": [[-500, 300], [500, 300]]})

    def test_mesh_carries_them(self):
        k = kcl_file([(*TRI, 0x00)])
        m = course3d.course_mesh(yaz0_literal(u8_archive({"./course.kcl": k, "./course.kmp": kmp_file()})))
        self.assertEqual(m["finish"], [[-500, 300], [500, 300]])

    def test_not_kmp_or_cut_short(self):
        self.assertEqual(course3d.kmp_start(b"RKMD" + bytes(4)), {})
        self.assertEqual(course3d.kmp_start(kmp_file()[:60]), {})
        self.assertEqual(course3d.kmp_start(b"XXXX" + bytes(40)), {})

    def test_jump_surfaces_are_their_own_kinds(self):
        k = kcl_file([(*TRI, 0x06), (*TRI, 0x07), (*TRI, 0x08)])
        m = course3d.course_mesh(yaz0_literal(u8_archive({"./course.kcl": k})))
        self.assertEqual(list(base64.b64decode(m["kind"])), [course3d.BOOST, course3d.RAMP, course3d.JUMP_PAD])


class Images(unittest.TestCase):
    FILES = {"Race/Course/castle_course.szs": b"S" * 3000, "Race/x.bin": bytes(range(200))}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def check(self, d):
        try:
            self.assertEqual(d.game_id, "RMCE01")
            for p, data in self.FILES.items():
                self.assertEqual(d.file(p), data)
            with self.assertRaises(disc.DiscError):
                d.file("Race/nope.szs")
        finally:
            d.close()

    def test_nkit(self):
        part = partition_data(self.FILES, 0x8000)
        img = bytearray(0x70000)
        img[:6] = b"RMCE01"
        img[0x200:0x204] = b"NKIT"
        struct.pack_into(">II", img, 0x40000, 1, 0x40020 >> 2)
        struct.pack_into(">II", img, 0x40020, 0x50000 >> 2, 0)
        struct.pack_into(">I", img, 0x50000 + 0x2B8, 0x20000 >> 2)
        img[0x70000:] = part
        p = self.dir / "game.nkit.iso"
        p.write_bytes(img)
        self.check(disc.open_disc(p))

    def wia(self, magic, comp, packed=False, chunk=0x200000, n_sec=3, split=None, files=None):
        """A WIA/RVZ image of a game partition. `split` = sectors in the first of the two data
        segments (both start on a group boundary); groups of chunk / 0x8000 sectors."""
        files = files or self.FILES
        part = partition_data(files, n_sec * disc.SECTOR_DATA)
        rvz = magic == b"RVZ\x01"
        per_sec = chunk // disc.SECTOR
        segs = [(0, split), (split, n_sec - split)] if split else [(0, n_sec), (n_sec, 0)]
        groups, blobs, pds = [], [], []
        data_at = 0x1000
        at = data_at
        for first, count in segs:
            gi = len(groups)
            for s0 in range(first, first + count, per_sec):
                piece = part[s0 * disc.SECTOR_DATA:min(first + count, s0 + per_sec) * disc.SECTOR_DATA]
                payload = piece
                if packed:   # stored bytes, then padding the reader regenerates (lands in unused space)
                    keep = len(piece) - 0x100
                    payload = struct.pack(">I", keep) + piece[:keep] + struct.pack(">I", 0x80000100) + bytes(range(68))
                body = struct.pack(">H", 0) + (b"" if comp else b"\0\0") + payload
                if comp == disc.BZIP2:
                    body = bz2.compress(body)
                elif comp == disc.ZSTD:
                    from compression import zstd
                    body = zstd.compress(body)
                dsize = len(body) | (0x80000000 if comp and rvz else 0)
                groups.append(struct.pack(">III", at >> 2, dsize, len(payload) if packed else 0) if rvz
                              else struct.pack(">II", at >> 2, dsize))
                blobs.append(body + bytes((-len(body)) % 4))
                at += len(blobs[-1])
            pds.append(struct.pack(">IIII", 0x10 + first, count, gi, len(groups) - gi))
        table = b"".join(groups)
        if comp == disc.BZIP2:
            table = bz2.compress(table)
        elif comp == disc.ZSTD:
            from compression import zstd
            table = zstd.compress(table)
        groups_at, part_at = 0x200, 0x140
        d = bytearray(0xDC)
        struct.pack_into(">IIiI", d, 0, 2, comp, 0, chunk)
        d[0x10:0x16] = b"RMCE01"
        struct.pack_into(">IIQ", d, 0x90, 1, 0x30, part_at)
        struct.pack_into(">IQI", d, 0xC4, len(groups), groups_at, len(table))
        img = bytearray(at)
        img[:0x48] = magic + bytes(8) + struct.pack(">I", len(d)) + bytes(0x48 - 16)
        img[0x48:0x48 + len(d)] = d
        img[part_at:part_at + 0x30] = bytes(16) + pds[0] + pds[1]
        assert groups_at + len(table) <= data_at
        img[groups_at:groups_at + len(table)] = table
        img[data_at:] = b"".join(blobs)
        p = self.dir / "game.img"
        p.write_bytes(img)
        return p

    def test_wia_uncompressed(self):
        self.check(disc.open_disc(self.wia(b"WIA\x01", 0)))

    def test_rvz_bzip2_and_packing(self):
        self.check(disc.open_disc(self.wia(b"RVZ\x01", disc.BZIP2, packed=True)))

    BIG = {"Race/Course/castle_course.szs": bytes(range(251)) * 1200, "Race/x.bin": b"tail" * 50}

    def test_rvz_small_chunks_across_groups_and_segments(self):
        # Dolphin's default RVZ: 128 KiB chunks, so a course file spans several groups
        p = self.wia(b"RVZ\x01", disc.NONE, chunk=0x20000, n_sec=14, split=4, files=self.BIG)
        d = disc.open_disc(p)
        try:
            for path, data in self.BIG.items():
                self.assertEqual(d.file(path), data)
        finally:
            d.close()

    @unittest.skipUnless(disc._zstd(), "needs Python 3.14 (compression.zstd)")
    def test_rvz_zstd(self):
        p = self.wia(b"RVZ\x01", disc.ZSTD, chunk=0x20000, n_sec=14, split=4, files=self.BIG)
        d = disc.open_disc(p)
        try:
            self.assertEqual(d.file("Race/Course/castle_course.szs"), self.BIG["Race/Course/castle_course.szs"])
        finally:
            d.close()

    def test_folder(self):
        for p, data in self.FILES.items():
            (self.dir / "DATA" / "files" / p).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / "DATA" / "files" / p).write_bytes(data)
        (self.dir / "DATA" / "sys").mkdir()
        (self.dir / "DATA" / "sys" / "boot.bin").write_bytes(b"RMCE01" + bytes(0x40))
        self.check(disc.open_disc(self.dir))

    def test_encrypted_images_are_explained(self):
        iso = bytearray(0x400)
        iso[:6] = b"RMCE01"
        iso[0x18:0x1C] = b"\x5D\x1C\x9E\xA3"
        (self.dir / "a.iso").write_bytes(iso)
        (self.dir / "a.wbfs").write_bytes(b"WBFS" + bytes(0x300))
        for n in ("a.iso", "a.wbfs"):
            with self.assertRaisesRegex(disc.DiscError, "encrypted"):
                disc.open_disc(self.dir / n)
        with self.assertRaises(disc.DiscError):
            disc.open_disc(self.dir / "missing.iso")

    def test_padding_generator(self):
        seed = bytes(range(68))
        a = disc.lfg_junk(seed, 64, 0)
        self.assertEqual(len(a), 64)
        self.assertEqual(disc.lfg_junk(seed, 32, 32), a[32:])   # starting part-way matches
        self.assertNotEqual(a, bytes(64))
        self.assertEqual(disc.rvz_unpack(struct.pack(">I", 3) + b"abc" + struct.pack(">I", 0x80000010) + seed, 19, 0),
                         b"abc" + disc.lfg_junk(seed, 16, 3))


class MeshEndpoint(unittest.TestCase):
    def test_the_page_gets_the_mesh_or_a_reason(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "game"
            (root / "files" / "Race" / "Course").mkdir(parents=True)
            (root / "files" / "Race" / "Course" / "castle_course.szs").write_bytes(course_szs())
            bridge = web.Bridge()
            bridge.disc_path, bridge.mesh_dir = str(root), Path(t) / "cache"
            server = web.WebServer(bridge)
            server.start()
            self.addCleanup(server.stop)

            def get(path):
                c = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
                c.request("GET", path, headers={"Host": "127.0.0.1"})
                r = c.getresponse()
                body = json.loads(r.read())
                c.close()
                return body
            self.assertEqual(get("/api/mesh?course=0")["count"], 2)
            self.assertIn("error", get("/api/mesh?course=5"))      # not in this folder
            self.assertIn("error", get("/api/mesh"))
            bridge.disc_path = ""
            self.assertIn("No Mario Kart Wii disc", get("/api/mesh?course=7")["error"])


if __name__ == "__main__":
    unittest.main()
