import os, sys, time, ctypes, threading
os.environ['PHIONA_KOKORO_MODEL_DIR'] = 'C:/Phiona/kokoro-models'
sys.path.insert(0, r'C:\Phiona\OpenJarvis-desktop-v1.0.2\src')

class MS(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]

def mem():
    s = MS(); s.len = ctypes.sizeof(MS); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return round(s.avail / 1e9, 2), s.load

print('mem avail GB, load%:', mem(), flush=True)
from openjarvis.server.kokoro_engine import KokoroEngine
t0 = time.perf_counter(); e = KokoroEngine(); e.ensure_loaded(); print('load', round(time.perf_counter() - t0, 2), 'mem', mem(), flush=True)
for text in ["Hello. I am Phiona. This is how I sound.", "Hello there, how are you today?", "The old lighthouse creaked softly as the wind howled outside the small window."]:
    r = e.synthesize_wav(text, 'af_heart', 1.0)
    print(text[:30], 'synth', r['synth_seconds'], 'audio', r['duration_seconds'], 'mem', mem(), flush=True)
