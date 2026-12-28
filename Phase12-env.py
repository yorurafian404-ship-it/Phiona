import ctypes, time, os, sys
class SPS(ctypes.Structure):
    _fields_=[("ACLineStatus",ctypes.c_byte),("BatteryFlag",ctypes.c_byte),("BatteryLifePercent",ctypes.c_byte),("SystemStatusFlag",ctypes.c_byte),("BatteryLifeTime",ctypes.c_ulong),("BatteryFullLifeTime",ctypes.c_ulong)]
s=SPS(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
print("ACLineStatus", s.ACLineStatus, "(1=plugged in)", "battery%", s.BatteryLifePercent, "flag", s.BatteryFlag)
t0=time.perf_counter(); x=0
for i in range(3_000_000): x += i*i
print("python loop 3M:", round(time.perf_counter()-t0,3))
import numpy as np
a=np.random.rand(800,800).astype(np.float32); b=np.random.rand(800,800).astype(np.float32)
t0=time.perf_counter(); c=a@b; print("matmul 800:", round(time.perf_counter()-t0,3))
from concurrent.futures import ThreadPoolExecutor
def work(_):
    z=0
    for i in range(2_000_000): z+=i*i
    return z
t0=time.perf_counter()
with ThreadPoolExecutor(max_workers=6) as ex: list(ex.map(work, range(6)))
print("6-thread python:", round(time.perf_counter()-t0,3))
