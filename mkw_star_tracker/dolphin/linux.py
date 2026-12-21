"""Linux (and other /proc Unixes): Dolphin backs guest RAM with a shared-memory
file named "dolphin-emu.<pid>" (memfd or /dev/shm). Read it:
  1. through Dolphin's own fd to that file (/proc/<pid>/fd/N): no ptrace, works
     as your normal user; or
  2. through /proc/<pid>/mem: needs ptrace (root, or ptrace_scope=0).
"""
from __future__ import annotations

import os
import time

from .base import (
    MEM1_BASE, MEM1_MAP_SIZE, MEM1_SIZE, MEM2_BASE, MEM2_MAP_SIZE, MEM2_SIZE,
    DolphinBase, DolphinError, Region,
)


def find_dolphin_pids() -> list[int]:
    pids = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/comm") as f:
                comm = f.read().strip().lower()
        except OSError:
            continue
        if comm.startswith("dolphin-emu") or comm == "dolphin":
            pids.append(int(entry))
    return pids


class LinuxDolphin(DolphinBase):
    CHECK_EVERY_S = 0.5

    def __init__(self) -> None:
        super().__init__()
        self._fd: int | None = None
        self._wfd: int | None = None   # opened for writing only when something is written
        self._path = ""
        self._via_fd = False
        self._dolphin_fd = ""      # /proc/<pid>/fd/N we opened the game's memory through
        self._ino = None           # that memory file's identity, to notice it being replaced
        self._next_check = 0.0

    def hook(self) -> None:
        self.unhook()
        pids = find_dolphin_pids()
        if not pids:
            raise DolphinError("Dolphin is not running.")
        errors = []
        for pid in pids:
            try:
                self._hook_pid(pid)
                return
            except DolphinError as e:
                errors.append(str(e))
        raise DolphinError("; ".join(errors))

    def _hook_pid(self, pid: int) -> None:
        maps = []
        try:
            with open(f"/proc/{pid}/maps") as f:
                for line in f:
                    parts = line.split(None, 5)
                    if len(parts) < 6 or "dolphin-emu" not in parts[5]:
                        continue
                    if "memfd:" not in parts[5] and "/dev/shm/" not in parts[5]:
                        continue
                    start, end = (int(x, 16) for x in parts[0].split("-"))
                    maps.append((start, end - start, int(parts[2], 16), parts[5].strip()))
        except OSError as e:
            raise DolphinError(f"cannot read /proc/{pid}/maps ({e})")
        if not maps:
            raise DolphinError("no game is running in Dolphin yet")

        mem1 = next((m for m in maps if m[2] == 0 and m[1] >= MEM1_MAP_SIZE), None)
        mem2 = next((m for m in maps if m[1] == MEM2_MAP_SIZE and m[2] != 0), None)
        if mem1 is None:
            raise DolphinError("could not locate MEM1 mapping")

        shm_name = mem1[3].replace(" (deleted)", "")
        fd = None
        try:  # Method 1: Dolphin's own fd to the shared memory file.
            for n in os.listdir(f"/proc/{pid}/fd"):
                try:
                    target = os.readlink(f"/proc/{pid}/fd/{n}")
                except OSError:
                    continue
                if target.replace(" (deleted)", "") == shm_name:
                    fd = os.open(f"/proc/{pid}/fd/{n}", os.O_RDONLY)
                    self._dolphin_fd = self._path = f"/proc/{pid}/fd/{n}"
                    break
        except OSError:
            fd = None
        if fd is not None:
            self._via_fd, self.method = True, "shared memory"
            regions = [Region(MEM1_BASE, MEM1_SIZE, mem1[2])]
            if mem2:
                regions.append(Region(MEM2_BASE, MEM2_SIZE, mem2[2]))
        else:  # Method 2: /proc/pid/mem (ptrace).
            try:
                fd = os.open(f"/proc/{pid}/mem", os.O_RDONLY)
                os.pread(fd, 4, mem1[0])
                self._path = f"/proc/{pid}/mem"
            except OSError as e:
                if fd is not None:
                    os.close(fd)
                raise DolphinError(
                    f"permission denied reading Dolphin memory ({e.strerror}). Run "
                    "'sudo sysctl kernel.yama.ptrace_scope=0' or start this tool with sudo."
                )
            self._via_fd, self.method = False, "/proc/pid/mem"
            regions = [Region(MEM1_BASE, MEM1_SIZE, mem1[0])]
            if mem2:
                regions.append(Region(MEM2_BASE, MEM2_SIZE, mem2[0]))
        self._fd, self.pid, self._regions = fd, pid, regions
        self._ino = _identity(fd)
        self._next_check = time.monotonic() + self.CHECK_EVERY_S

    def unhook(self) -> None:
        for fd in (self._fd, self._wfd):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self._fd = self._wfd = None
        super().unhook()

    def _write_raw(self, region: Region, offset: int, data: bytes) -> None:
        self._still_there()
        try:
            if self._wfd is None:
                self._wfd = os.open(self._path, os.O_RDWR)
            if os.pwrite(self._wfd, data, region.loc + offset) != len(data):
                raise DolphinError("short write")
        except OSError as e:
            raise DolphinError(f"write failed: {e}") from e

    def _still_there(self) -> None:
        """Our fd keeps the game's memory alive after Dolphin stops the game or quits, so
        reads would go on returning that frozen memory and we'd never re-attach. Check
        that Dolphin still has this same memory file open."""
        if self._via_fd:
            try:
                same = _identity(self._dolphin_fd) == self._ino
            except OSError:
                same = False
        else:
            same = os.path.exists(f"/proc/{self.pid}")
        if not same:
            raise DolphinError("Dolphin stopped the game")

    def _read_raw(self, region: Region, offset: int, size: int) -> bytes:
        now = time.monotonic()
        if now >= self._next_check:
            self._next_check = now + self.CHECK_EVERY_S
            self._still_there()
        try:
            return os.pread(self._fd, size, region.loc + offset)
        except (OSError, TypeError) as e:
            raise DolphinError(f"read failed: {e}") from e


def _identity(f) -> tuple[int, int]:
    st = os.stat(f) if isinstance(f, str) else os.fstat(f)
    return st.st_dev, st.st_ino
