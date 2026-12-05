"""Read-only resource metrics of the current Windows process."""
import ctypes
from ctypes import wintypes
import os
import time


class MemoryCounters(ctypes.Structure):
    _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]


class Monitor:
    def __init__(self):
        self.previous = (time.monotonic(), time.process_time())
        self.peak_ram = 0.0
        self.peak_cpu = 0.0

    def sample(self):
        now, cpu = time.monotonic(), time.process_time()
        old_now, old_cpu = self.previous
        self.previous = now, cpu
        percent = max(0., min(100., 100*(cpu-old_cpu)/max(now-old_now,1e-9)/(os.cpu_count() or 1)))
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        query = ctypes.windll.psapi.GetProcessMemoryInfo
        query.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
        query.restype = wintypes.BOOL
        mem = MemoryCounters(); mem.cb = ctypes.sizeof(mem)
        if not query(kernel.GetCurrentProcess(), ctypes.byref(mem), mem.cb):
            raise ctypes.WinError()
        ram = mem.WorkingSetSize / 1048576
        self.peak_cpu = max(self.peak_cpu, percent)
        self.peak_ram = max(self.peak_ram, mem.PeakWorkingSetSize/1048576)
        return percent, ram, self.peak_cpu, self.peak_ram
