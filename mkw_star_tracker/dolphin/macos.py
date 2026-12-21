"""macOS: Mach VM APIs via ctypes. task_for_pid needs root (run with sudo).
Scans Dolphin's address space for the 32 MiB MEM1 / 64 MiB MEM2 regions.
Best-effort and untested."""
from __future__ import annotations

import ctypes
import subprocess
import sys

from .base import (
    MEM1_BASE, MEM1_MAP_SIZE, MEM1_SIZE, MEM2_BASE, MEM2_MAP_SIZE, MEM2_SIZE,
    DolphinBase, DolphinError, Region, looks_like_game_id,
)

KERN_SUCCESS = 0
VM_REGION_BASIC_INFO_64 = 9
VM_REGION_BASIC_INFO_COUNT_64 = 9  # sizeof(vm_region_basic_info_data_64_t) / sizeof(int)


def _libc():
    if sys.platform != "darwin":
        raise DolphinError("macOS backend used on a non-macOS system")
    lib = ctypes.CDLL("/usr/lib/libSystem.dylib")
    lib.mach_vm_region.argtypes = [
        ctypes.c_uint, ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64),
        ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
    lib.mach_vm_read_overwrite.argtypes = [
        ctypes.c_uint, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64)]
    lib.mach_vm_write.argtypes = [ctypes.c_uint, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_uint]
    lib.task_for_pid.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
    return lib


def find_dolphin_pids() -> list[int]:
    try:
        out = subprocess.run(["pgrep", "-i", "dolphin"], capture_output=True, text=True).stdout
    except OSError:
        return []
    return [int(x) for x in out.split()]


class MacDolphin(DolphinBase):
    def __init__(self) -> None:
        super().__init__()
        self._lib = None
        self._task = 0

    def hook(self) -> None:
        self.unhook()
        if self._lib is None:
            self._lib = _libc()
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
        lib = self._lib
        me = ctypes.c_uint.in_dll(lib, "mach_task_self_").value
        task = ctypes.c_uint(0)
        if lib.task_for_pid(me, pid, ctypes.byref(task)) != KERN_SUCCESS:
            raise DolphinError("task_for_pid failed: run this tool with sudo")
        self._task = task.value
        mem1 = mem2 = None
        addr = ctypes.c_uint64(0)
        size = ctypes.c_uint64(0)
        info = (ctypes.c_int * VM_REGION_BASIC_INFO_COUNT_64)()
        while True:
            count = ctypes.c_uint(VM_REGION_BASIC_INFO_COUNT_64)
            obj = ctypes.c_uint(0)
            kr = lib.mach_vm_region(self._task, ctypes.byref(addr), ctypes.byref(size),
                                    VM_REGION_BASIC_INFO_64, info, ctypes.byref(count), ctypes.byref(obj))
            if kr != KERN_SUCCESS:
                break
            if size.value == MEM1_MAP_SIZE and mem1 is None:
                try:
                    if looks_like_game_id(self._vm_read(addr.value, 6)):
                        mem1 = addr.value
                except DolphinError:
                    pass
            elif size.value == MEM2_MAP_SIZE and mem2 is None:
                mem2 = addr.value
            addr.value += size.value
        if mem1 is None:
            raise DolphinError("no game is running in Dolphin yet")
        self.pid, self.method = pid, "mach_vm_read"
        self._regions = [Region(MEM1_BASE, MEM1_SIZE, mem1)]
        if mem2 is not None:
            self._regions.append(Region(MEM2_BASE, MEM2_SIZE, mem2))

    def _vm_read(self, host_addr: int, size: int) -> bytes:
        buf = ctypes.create_string_buffer(size)
        out = ctypes.c_uint64(0)
        kr = self._lib.mach_vm_read_overwrite(self._task, host_addr, size,
                                              ctypes.addressof(buf), ctypes.byref(out))
        if kr != KERN_SUCCESS:
            raise DolphinError(f"mach_vm_read failed ({kr})")
        return buf.raw[: out.value]

    def _read_raw(self, region: Region, offset: int, size: int) -> bytes:
        return self._vm_read(region.loc + offset, size)

    def _write_raw(self, region: Region, offset: int, data: bytes) -> None:
        buf = ctypes.create_string_buffer(data, len(data))
        kr = self._lib.mach_vm_write(self._task, region.loc + offset, ctypes.addressof(buf), len(data))
        if kr != KERN_SUCCESS:
            raise DolphinError(f"mach_vm_write failed ({kr})")
