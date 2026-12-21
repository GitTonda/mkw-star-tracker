"""Windows: find Dolphin.exe, then scan its address space for the file-mapped
views of guest RAM (32 MiB MEM1, 64 MiB MEM2), the same way Dolphin Memory
Engine does. Pure ctypes; no admin rights needed for a same-user process."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from .base import (
    MEM1_BASE, MEM1_MAP_SIZE, MEM1_SIZE, MEM2_BASE, MEM2_MAP_SIZE, MEM2_SIZE,
    DolphinBase, DolphinError, Region, looks_like_game_id,
)

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_VM_OPERATION = 0x0008
TH32CS_SNAPPROCESS = 0x2
MEM_COMMIT = 0x1000
MEM_MAPPED = 0x40000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("PartitionId", wintypes.WORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


def _k32():
    if sys.platform != "win32":
        raise DolphinError("Windows backend used on a non-Windows system")
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.VirtualQueryEx.restype = ctypes.c_size_t
    k32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                   ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
    k32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    k32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    return k32


def find_dolphin_pids(k32) -> list[int]:
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (None, INVALID_HANDLE_VALUE):
        raise DolphinError("cannot list processes")
    pids = []
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower().startswith("dolphin"):
                pids.append(e.th32ProcessID)
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return pids


class WindowsDolphin(DolphinBase):
    def __init__(self) -> None:
        super().__init__()
        self._k32 = None
        self._h = None
        self._wh = None   # a handle that may write, opened only when something is written

    def hook(self) -> None:
        self.unhook()
        if self._k32 is None:
            self._k32 = _k32()
        pids = find_dolphin_pids(self._k32)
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
        k32 = self._k32
        h = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not h:
            raise DolphinError(f"cannot open Dolphin process (error {ctypes.get_last_error()})")
        self._h = h
        mem1 = mem2 = None
        addr = 0
        mbi = MEMORY_BASIC_INFORMATION()
        while k32.VirtualQueryEx(h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
            base = mbi.BaseAddress or 0
            if mbi.State == MEM_COMMIT and mbi.Type == MEM_MAPPED:
                if mbi.RegionSize == MEM1_MAP_SIZE and mem1 is None:
                    if looks_like_game_id(self._rpm(base, 6)):
                        mem1 = base
                elif mbi.RegionSize == MEM2_MAP_SIZE and mem2 is None:
                    mem2 = base
            nxt = base + mbi.RegionSize
            if nxt <= addr:
                break
            addr = nxt
        if mem1 is None:
            self.unhook()
            raise DolphinError("no game is running in Dolphin yet")
        self.pid, self.method = pid, "ReadProcessMemory"
        self._regions = [Region(MEM1_BASE, MEM1_SIZE, mem1)]
        if mem2 is not None:
            self._regions.append(Region(MEM2_BASE, MEM2_SIZE, mem2))

    def _rpm(self, host_addr: int, size: int) -> bytes:
        buf = ctypes.create_string_buffer(size)
        n = ctypes.c_size_t(0)
        if not self._k32.ReadProcessMemory(self._h, ctypes.c_void_p(host_addr), buf, size, ctypes.byref(n)):
            raise DolphinError(f"read failed (error {ctypes.get_last_error()})")
        return buf.raw[: n.value]

    def _read_raw(self, region: Region, offset: int, size: int) -> bytes:
        return self._rpm(region.loc + offset, size)

    def _write_raw(self, region: Region, offset: int, data: bytes) -> None:
        k32 = self._k32
        if not self._wh:
            self._wh = k32.OpenProcess(PROCESS_VM_WRITE | PROCESS_VM_OPERATION, False, self.pid)
            if not self._wh:
                raise DolphinError(f"cannot open Dolphin for writing (error {ctypes.get_last_error()})")
        n = ctypes.c_size_t(0)
        buf = ctypes.create_string_buffer(data, len(data))
        if not k32.WriteProcessMemory(self._wh, ctypes.c_void_p(region.loc + offset), buf, len(data), ctypes.byref(n)) \
                or n.value != len(data):
            raise DolphinError(f"write failed (error {ctypes.get_last_error()})")

    def unhook(self) -> None:
        for h in (self._h, self._wh):
            if h:
                self._k32.CloseHandle(h)
        self._h = self._wh = None
        super().unhook()
