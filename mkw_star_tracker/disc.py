"""Read files from the player's own Mario Kart Wii disc image, read-only, for the 3D course map.

Only images that keep the game's data unencrypted can be read without Nintendo's keys, which
Star Tracker does not ship:
  - NKit ISO (.nkit.iso): the game partition is stored decrypted and without hashes.
  - RVZ / WIA (.rvz, .wia): the same, in compressed chunks (Dolphin's docs/WiaAndRvz.md).
    Zstandard chunks (Dolphin's default for RVZ) need Python 3.14's compression.zstd.
  - An extracted game folder holding files/Race/Course/... (the tools take one; the app's game
    list only finds image files)
A plain .iso or .wbfs is encrypted: the page asks to convert it to RVZ in Dolphin (lossless).

Within the game partition every offset is in "hashless" space: 0x7C00 data bytes per 0x8000 disc
sector, which is what the FST's file offsets (<< 2) point into.
"""
from __future__ import annotations

import bz2
import lzma
import struct
from pathlib import Path

SECTOR, SECTOR_DATA = 0x8000, 0x7C00


class DiscError(Exception):
    """The image can't be read: the message says why, in words for the page."""


ENCRYPTED = ("This disc image is encrypted ({}). Convert it to RVZ in Dolphin (right-click the game > "
             "Convert File...), and the 3D map can read it.")


def parse_fst(fst: bytes) -> dict[str, tuple[int, int]]:
    """path -> (offset, size) from a Wii FST (offsets already shifted << 2)."""
    if len(fst) < 12:
        raise DiscError("The disc's file table is empty.")
    n = struct.unpack_from(">I", fst, 8)[0]
    names = n * 12
    if n < 1 or names > len(fst):
        raise DiscError("The disc's file table is damaged.")
    out: dict[str, tuple[int, int]] = {}
    stack: list[tuple[int, str]] = [(n, "")]
    for i in range(1, n):
        while len(stack) > 1 and i >= stack[-1][0]:
            stack.pop()
        word, a, s = struct.unpack_from(">III", fst, i * 12)
        at = names + (word & 0xFFFFFF)
        end = fst.find(b"\0", at)
        name = fst[at:end if end >= 0 else len(fst)].decode("latin-1")
        path = stack[-1][1] + name
        if word >> 24:
            stack.append((s, path + "/"))
        else:
            out[path] = (a << 2, s)
    return out


class Disc:
    """A game partition: read(offset, size) in hashless space, file(path) by name."""

    game_id = ""

    def read(self, offset: int, size: int) -> bytes:
        raise NotImplementedError

    def _load_fst(self) -> None:
        boot = self.read(0, 0x440)
        self.game_id = boot[:6].decode("latin-1")
        off, size = struct.unpack_from(">II", boot, 0x424)
        self.files = parse_fst(self.read(off << 2, size << 2))

    def file(self, path: str) -> bytes:
        try:
            off, size = self.files[path]
        except KeyError:
            raise DiscError(f"{path} isn't on this disc.") from None
        data = self.read(off, size)
        if len(data) != size:
            raise DiscError(f"{path} is cut short on this disc image.")
        return data

    def close(self) -> None:
        pass


def _partitions(read) -> list[tuple[int, int]]:
    """(partition offset, type) for every partition in the table at 0x40000 (disc offsets)."""
    out = []
    groups = struct.unpack(">8I", read(0x40000, 32))
    for g in range(4):
        count, table = groups[g * 2], groups[g * 2 + 1] << 2
        if not table or count > 64:
            continue
        raw = read(table, count * 8)
        for k in range(count):
            off, kind = struct.unpack_from(">II", raw, k * 8)
            out.append((off << 2, kind))
    return out


class NKitDisc(Disc):
    """An NKit ISO: plain disc layout, but partitions decrypted with their hashes removed."""

    def __init__(self, path: Path):
        self.f = open(path, "rb")
        self.base = 0
        for off, kind in _partitions(self._raw):
            if kind != 0:   # 0 = the game; 1 update, 2 channel
                continue
            data = struct.unpack(">I", self._raw(off + 0x2B8, 4))[0] << 2
            self.base = off + data
            break
        if not self.base:
            self.f.close()
            raise DiscError("No game partition found on this NKit image.")
        self._load_fst()

    def _raw(self, off: int, size: int) -> bytes:
        self.f.seek(off)
        return self.f.read(size)

    def read(self, offset: int, size: int) -> bytes:
        return self._raw(self.base + offset, size)

    def close(self) -> None:
        self.f.close()


class FolderDisc(Disc):
    """An extracted game: <folder>/files/..., or <folder>/DATA/files/..."""

    def __init__(self, folder: Path):
        for root in (folder, folder / "DATA"):
            if (root / "files" / "Race" / "Course").is_dir():
                self.root = root / "files"
                break
        else:
            raise DiscError("This folder has no files/Race/Course in it.")
        boot = root / "sys" / "boot.bin"
        self.game_id = boot.read_bytes()[:6].decode("latin-1") if boot.is_file() else ""
        self.files = {}

    def file(self, path: str) -> bytes:
        p = self.root / path
        if not p.is_file():
            raise DiscError(f"{path} isn't in this folder.")
        return p.read_bytes()


# --- WIA / RVZ ------------------------------------------------------------------------------

NONE, PURGE, BZIP2, LZMA, LZMA2, ZSTD = range(6)


def _zstd():
    try:
        from compression import zstd   # Python 3.14+
        return zstd
    except ImportError:
        return None


def lfg_junk(seed: bytes, size: int, skip: int) -> bytes:
    """The disc's padding (a lagged Fibonacci generator), as RVZ stores it: 17 seed words.
    `skip` = bytes into the generator's output to start at."""
    buf = list(struct.unpack(">17I", seed)) + [0] * (521 - 17)
    for i in range(17, 521):
        buf[i] = ((buf[i - 17] << 23) & 0xFFFFFFFF) ^ (buf[i - 16] >> 9) ^ buf[i - 1]

    def advance():
        for i in range(32):
            buf[i] ^= buf[i + 521 - 32]
        for i in range(32, 521):
            buf[i] ^= buf[i - 32]

    for _ in range(4):
        advance()
    out = bytearray()
    pos = 0          # byte position within the current 521-word buffer
    total = skip + size
    produced = 0
    while produced < total:
        w = buf[pos // 4]
        b = (w >> 24 & 0xFF, w >> 18 & 0xFF, w >> 8 & 0xFF, w & 0xFF)[pos % 4]
        if produced >= skip:
            out.append(b)
        produced += 1
        pos += 1
        if pos == 521 * 4:
            advance()
            pos = 0
    return bytes(out)


def rvz_unpack(data: bytes, size: int, offset: int) -> bytes:
    """Decode RVZ packing: runs of stored bytes and of regenerated padding. `offset` = where the
    group starts (partition data offset for game data), which the padding generator depends on."""
    out = bytearray()
    i = 0
    while i + 4 <= len(data) and len(out) < size:
        n = struct.unpack_from(">I", data, i)[0]
        i += 4
        if n & 0x80000000:
            n &= 0x7FFFFFFF
            seed = data[i:i + 68]
            i += 68
            out += lfg_junk(seed, n, (offset + len(out)) % SECTOR)
        else:
            out += data[i:i + n]
            i += n
    return bytes(out[:size])


class WiaDisc(Disc):
    """WIA or RVZ: the game partition's data, decompressed group by group."""

    def __init__(self, path: Path):
        self.f = open(path, "rb")
        try:
            self._open()
        except (struct.error, lzma.LZMAError, OSError, ValueError, EOFError, IndexError) as e:
            self.f.close()
            raise DiscError(f"Couldn't read this disc image: {e}") from None
        self._load_fst()

    def _raw(self, off: int, size: int) -> bytes:
        self.f.seek(off)
        return self.f.read(size)

    def _open(self) -> None:
        head = self._raw(0, 0x48)
        magic = head[:4]
        if magic not in (b"WIA\x01", b"RVZ\x01"):
            raise DiscError("Not a WIA or RVZ file.")
        self.rvz = magic == b"RVZ\x01"
        disc_size = struct.unpack_from(">I", head, 0xC)[0]
        d = self._raw(0x48, disc_size)
        self.kind, self.comp, _, self.chunk = struct.unpack_from(">IIiI", d, 0)
        n_part, part_size, part_off = struct.unpack_from(">IIQ", d, 0x90)
        n_groups, group_off, group_size = struct.unpack_from(">IQI", d, 0xC4)
        clen = d[0xD4]
        self.props = d[0xD5:0xD5 + min(clen, 7)]
        if self.kind != 2:
            raise DiscError("This isn't a Wii disc image.")
        if self.comp == ZSTD and _zstd() is None:
            raise DiscError("This RVZ file uses Zstandard compression, which needs Python 3.14 or newer. "
                            "Convert it in Dolphin with LZMA2 or no compression.")
        if self.comp not in (NONE, BZIP2, LZMA, LZMA2, ZSTD):
            raise DiscError(f"Unsupported compression ({self.comp}).")
        gsize = 12 if self.rvz else 8
        raw = self._raw(group_off, group_size)
        table = raw if self.comp == NONE else self._decompress(raw, n_groups * gsize)
        self.groups = [struct.unpack_from(">III" if self.rvz else ">II", table, i * gsize)
                       for i in range(n_groups)]
        parts = []
        for i in range(n_part):
            p = self._raw(part_off + i * part_size, part_size).ljust(0x30, b"\0")
            pd = [struct.unpack_from(">IIII", p, 0x10 + k * 16) for k in range(2)]
            parts.append(pd)
        self._cache: dict[int, bytes] = {}
        # the game partition is the one whose file table has the courses
        for pd in parts:
            self.pd = pd
            self._cache.clear()
            try:
                boot = self.read(0, 0x440)
                off, size = struct.unpack_from(">II", boot, 0x424)
                if b"Course" in self.read(off << 2, size << 2):
                    return
            except (DiscError, struct.error, IndexError):
                continue
        raise DiscError("No game partition found in this image.")

    def _decompress(self, data: bytes, size: int) -> bytes:
        c = self.comp
        if c == BZIP2:
            return bz2.decompress(data)
        if c == ZSTD:
            return _zstd().decompress(data)
        if c == LZMA2:
            p = self.props[0] if self.props else 40
            dic = 0xFFFFFFFF if p >= 40 else (2 | (p & 1)) << (p // 2 + 11)
            f = [{"id": lzma.FILTER_LZMA2, "dict_size": dic}]
        else:  # LZMA: lc/lp/pb byte + little-endian dictionary size
            d = self.props[0]
            f = [{"id": lzma.FILTER_LZMA1, "lc": d % 9, "lp": (d // 9) % 5, "pb": d // 45,
                  "dict_size": struct.unpack_from("<I", self.props, 1)[0]}]
        dec = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=f)
        return dec.decompress(data, max_length=size)

    def _group(self, gi: int, size: int, offset: int) -> bytes:
        """One group of partition data (hashless), `size` bytes long, starting at `offset`."""
        if gi in self._cache:
            return self._cache[gi]
        if gi >= len(self.groups):
            raise DiscError("The disc image is missing data.")
        g = self.groups[gi]
        off4, dsize = g[0], g[1]
        packed = g[2] if self.rvz else 0
        compressed = (dsize >> 31) if self.rvz else self.comp != NONE
        dsize &= 0x7FFFFFFF
        if dsize == 0:
            data = bytes(size)
        else:
            raw = self._raw(off4 * 4, dsize)
            lists = max(1, self.chunk // 0x200000)
            if compressed:
                raw = self._decompress(raw, 1 << 30)
            i = 0
            for _ in range(lists):   # hash exception lists: not needed to read files
                n = struct.unpack_from(">H", raw, i)[0]
                i += 2 + n * 22
            if not compressed:
                i = (i + 3) & ~3
            body = raw[i:]
            data = rvz_unpack(body, size, offset) if packed else body[:size]
        if len(self._cache) > 8:
            self._cache.clear()
        self._cache[gi] = data
        return data

    def read(self, offset: int, size: int) -> bytes:
        per = self.chunk // SECTOR * SECTOR_DATA     # hashless bytes per group
        out = bytearray()
        for first, n_sec, gidx, ngr in self.pd:
            start = (first - self.pd[0][0]) * SECTOR_DATA
            length = n_sec * SECTOR_DATA
            lo, hi = max(offset, start), min(offset + size, start + length)
            while lo < hi:
                rel = lo - start
                k = rel // per
                if k >= ngr:
                    raise DiscError("A read went past the end of the disc data.")
                gsz = min(per, length - k * per)
                data = self._group(gidx + k, gsz, start + k * per)
                take = data[rel - k * per:min(gsz, hi - start - k * per)]
                if not take:
                    raise DiscError("A disc chunk is empty.")
                out += take
                lo += len(take)
        return bytes(out)

    def close(self) -> None:
        self.f.close()


def open_disc(path: Path) -> Disc:
    """The game partition of a disc image or extracted folder; DiscError says what's wrong."""
    path = Path(path)
    if path.is_dir():
        return FolderDisc(path)
    try:
        with open(path, "rb") as f:
            head = f.read(0x210)
    except OSError as e:
        raise DiscError(f"Couldn't open the disc image: {e.strerror or e}") from None
    if head[:4] in (b"WIA\x01", b"RVZ\x01"):
        return WiaDisc(path)
    if head[0x200:0x204] == b"NKIT":
        return NKitDisc(path)
    if head[:4] == b"WBFS":
        raise DiscError(ENCRYPTED.format("WBFS"))
    if head[0x18:0x1C] == b"\x5D\x1C\x9E\xA3":   # a plain Wii ISO
        raise DiscError(ENCRYPTED.format("ISO"))
    raise DiscError("This file isn't a disc image Star Tracker can read.")
