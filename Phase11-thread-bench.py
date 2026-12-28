import os, sys, time, ctypes
os.environ.setdefault("PHIONA_KOKORO_MODEL_DIR", "C:/Phiona/kokoro-models")
import numpy as np
import onnxruntime as rt
from kokoro_onnx import Kokoro

MODEL = "C:/Phiona/kokoro-models/kokoro-v1.0.onnx"
VOICES = "C:/Phiona/kokoro-models/voices-v1.0.bin"
TEXT = "Good morning. The weather is calm and clear today."

def rss_mb():
    try:
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return round(pmc.WorkingSetSize / 1048576, 1)
    except Exception:
        return None

for threads in [0, 4, 6, 8]:
    so = rt.SessionOptions()
    so.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_ALL
    if threads:
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
    t0 = time.perf_counter()
    sess = rt.InferenceSession(MODEL, sess_options=so, providers=["CPUExecutionProvider"])
    k = Kokoro.from_session(sess, VOICES)
    load = time.perf_counter() - t0
    k.create("Hello.", voice="af_heart", speed=1.0, lang="en-us")  # warmup
    ts = []
    durs = []
    for _ in range(2):
        t0 = time.perf_counter()
        audio, sr = k.create(TEXT, voice="af_heart", speed=1.0, lang="en-us")
        ts.append(round(time.perf_counter() - t0, 2)); durs.append(round(len(audio) / sr, 2))
    print(f"threads={threads or 'default'} load={load:.2f}s synth={ts} audio={durs[0]}s rss={rss_mb()}MB")
