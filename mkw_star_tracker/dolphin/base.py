"""Shared, OS-independent part of the Dolphin memory reader."""
from __future__ import annotations

import struct
from dataclasses import dataclass

MEM1_BASE, MEM1_SIZE = 0x80000000, 0x01800000
MEM2_BASE, MEM2_SIZE = 0x90000000, 0x04000000
MEM1_MAP_SIZE = 0x02000000  # size of Dolphin's MEM1 mapping
MEM2_MAP_SIZE = 0x04000000


class DolphinError(Exception):
    pass


class InvalidPointer(DolphinError):
    def __init__(self, addr: int):
        super().__init__(f"invalid pointer 0x{addr:08X}")


def looks_like_game_id(data: bytes) -> bool:
    """A loaded disc has its 6-char ID (e.g. RMCE01) at 0x80000000."""
    return len(data) >= 6 and all(48 <= b <= 57 or 65 <= b <= 90 for b in data[:6])


@dataclass
class Region:
    guest_base: int
    size: int
    loc: int  # backend-specific: host address or file offset


class DolphinBase:
    """Backends implement hook(), unhook(), _read_raw(region, offset, size) and _write_raw(region, offset, data).
    Writing is only allowed inside a window opened with allow_write(): Star Tracker only ever writes the
    mailbox of its own HUD code (ingame.py), never the game's own memory."""

    def __init__(self) -> None:
        self.pid: int | None = None
        self.method = ""
        self._regions: list[Region] = []
        self._writable: tuple[int, int] | None = None   # (guest address, size)

    @property
    def hooked(self) -> bool:
        return bool(self._regions)

    def hook(self) -> None:
        raise NotImplementedError

    def unhook(self) -> None:
        self._regions = []
        self.pid = None
        self._writable = None

    def _read_raw(self, region: Region, offset: int, size: int) -> bytes:
        raise NotImplementedError

    def read(self, addr: int, size: int) -> bytes:
        if not self._regions:
            raise DolphinError("not hooked")
        a = addr & 0xBFFFFFFF  # fold uncached mirrors (0xC.../0xD...) onto cached
        for r in self._regions:
            if r.guest_base <= a and a + size <= r.guest_base + r.size:
                data = self._read_raw(r, a - r.guest_base, size)
                if len(data) != size:
                    raise DolphinError("short read (game closed?)")
                return data
        if MEM2_BASE <= a < MEM2_BASE + MEM2_SIZE:
            # A valid Wii address, but we attached before Dolphin mapped MEM2
            # (it maps it while booting the game). Not "no race": re-attach.
            raise DolphinError("MEM2 not attached yet")
        raise InvalidPointer(addr)

    def allow_write(self, addr: int, size: int) -> None:
        self._writable = (addr & 0xBFFFFFFF, size)

    def _write_raw(self, region: Region, offset: int, data: bytes) -> None:
        raise NotImplementedError

    def write(self, addr: int, data: bytes) -> None:
        if not self._regions:
            raise DolphinError("not hooked")
        a = addr & 0xBFFFFFFF
        w = self._writable
        if w is None or not (w[0] <= a and a + len(data) <= w[0] + w[1]):
            raise DolphinError(f"refusing to write at 0x{addr:08X}: outside Star Tracker's own mailbox")
        for r in self._regions:
            if r.guest_base <= a and a + len(data) <= r.guest_base + r.size:
                self._write_raw(r, a - r.guest_base, data)
                return
        raise InvalidPointer(addr)

    def u8(self, a: int) -> int: return self.read(a, 1)[0]
    def s8(self, a: int) -> int: return struct.unpack(">b", self.read(a, 1))[0]
    def u16(self, a: int) -> int: return struct.unpack(">H", self.read(a, 2))[0]
    def s16(self, a: int) -> int: return struct.unpack(">h", self.read(a, 2))[0]
    def u32(self, a: int) -> int: return struct.unpack(">I", self.read(a, 4))[0]
    def f32(self, a: int) -> float: return struct.unpack(">f", self.read(a, 4))[0]

    def ptr(self, a: int) -> int:
        p = self.u32(a)
        q = p & 0xBFFFFFFF
        if not (MEM1_BASE <= q < MEM1_BASE + MEM1_SIZE or MEM2_BASE <= q < MEM2_BASE + MEM2_SIZE):
            raise InvalidPointer(p)
        return p

    def game_id(self) -> str:
        return self.read(MEM1_BASE, 6).decode("ascii", "replace")
