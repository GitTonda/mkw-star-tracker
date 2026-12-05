"""Linux (and other /proc Unixes): Dolphin backs guest RAM with a shared-memory
file named "dolphin-emu.<pid>" (memfd or /dev/shm). Read it:
  1. through Dolphin's own fd to that file (/proc/<pid>/fd/N): no ptrace, works
     as your normal user; or
  2. through /proc/<pid>/mem: needs ptrace (root, or ptrace_scope=0).
"""
from __future__ import annotations

import os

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
    def __init__(self) -> None:
        super().__init__()
        self._fd: int | None = None
        self._via_fd = False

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

    def unhook(self) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
        self._fd = None
        super().unhook()

    def _read_raw(self, region: Region, offset: int, size: int) -> bytes:
        try:
            return os.pread(self._fd, size, region.loc + offset)
        except (OSError, TypeError) as e:
            raise DolphinError(f"read failed: {e}") from e
