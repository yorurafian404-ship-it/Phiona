import ctypes
import os
import sys
import time

sys.path.insert(0, "C:/Phiona/OpenJarvis-desktop-v1.0.2/src")
os.environ.setdefault("PHIONA_KOKORO_MODEL_DIR", "C:/Phiona/kokoro-models")


class PMC(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


k32 = ctypes.windll.kernel32
k32.GetCurrentProcess.restype = ctypes.c_void_p
psapi = ctypes.windll.psapi


def rss_mb():
    p = PMC()
    p.cb = ctypes.sizeof(PMC)
    psapi.GetProcessMemoryInfo(ctypes.c_void_p(k32.GetCurrentProcess()), ctypes.byref(p), p.cb)
    return round(p.WorkingSetSize / 1048576, 1)


def peak_mb():
    p = PMC()
    p.cb = ctypes.sizeof(PMC)
    psapi.GetProcessMemoryInfo(ctypes.c_void_p(k32.GetCurrentProcess()), ctypes.byref(p), p.cb)
    return round(p.PeakWorkingSetSize / 1048576, 1)


print("baseline_rss_mb", rss_mb())
from openjarvis.server.kokoro_engine import KokoroEngine

e = KokoroEngine()
t0 = time.perf_counter()
e.ensure_loaded()
print("init_seconds", round(time.perf_counter() - t0, 3))
print("after_load_rss_mb", rss_mb())
for i in range(5):
    e.synthesize_wav("Hello. How can I help you today?", "af_heart", 1.0)
print("after_5_sentences_rss_mb", rss_mb(), "peak_rss_mb", peak_mb())
