"""Phase 15 benchmark: Kokoro create() sentence-level vs create_stream chunks.

Measures first-chunk latency and total synthesis time for several thread
counts and max_phoneme_length values, with and without an Ollama load.
"""
import asyncio, json, sys, time, threading, urllib.request, ctypes
sys.path.insert(0, r"C:\Phiona\OpenJarvis-desktop-v1.0.2\src")
import onnxruntime as rt
from kokoro_onnx import Kokoro

MODEL = r"C:/Phiona/kokoro-models/kokoro-v1.0.onnx"
VOICES = r"C:/Phiona/kokoro-models/voices-v1.0.bin"
VOICE = "af_heart"
TEXT = ("Hello there, how are you today? "
        "The old lighthouse creaked softly as the wind howled outside the small window. "
        "Oliver climbed the spiral stairs just in time to raise the beam and warn the small fishing boat of the rocks ahead. "
        "Thank you for listening to this benchmark run.")


def make_engine(threads):
    so = rt.SessionOptions()
    so.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    try:
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
    except Exception:
        pass
    sess = rt.InferenceSession(MODEL, sess_options=so, providers=["CPUExecutionProvider"])
    k = Kokoro.from_session(sess, VOICES)
    # warmup
    k.create("Hello.", voice=VOICE, speed=1.0, lang="en-us", trim=True)
    return k


def ollama_load(stop):
    try:
        body = json.dumps({"model": "qwen3.5:4b", "prompt": "Write a long detailed essay about the ocean and ships.", "stream": False, "options": {"num_predict": 300}}).encode()
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=300).read()
    except Exception as e:
        print("ollama err", e, flush=True)
    stop.set()


def ac_status():
    class S(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = S(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return s.ACLineStatus, s.BatteryLifePercent


async def bench_create_stream(k, maxph):
    t0 = time.perf_counter()
    first = None
    total_samples = 0
    sr = 24000
    async for audio, rate in k.create_stream(TEXT, voice=VOICE, speed=1.0, lang="en-us", trim=True, max_phoneme_length=maxph):
        if first is None:
            first = time.perf_counter() - t0
        total_samples += len(audio)
        sr = rate
    total = time.perf_counter() - t0
    dur = total_samples / sr
    return first, total, dur


def bench_create_sentence(k):
    # mimic sentence split
    import re
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", TEXT) if s.strip()]
    t0 = time.perf_counter()
    first = None
    total_samples = 0
    sr = 24000
    for s in sents:
        if first is None:
            t1 = time.perf_counter()
        samples, rate = k.create(s, voice=VOICE, speed=1.0, lang="en-us", trim=True)
        if first is None:
            first = time.perf_counter() - t0
        total_samples += len(samples)
        sr = rate
    total = time.perf_counter() - t0
    dur = total_samples / sr
    return first, total, dur, len(sents)


def run_one(threads, mode, maxph=None, ollama=False):
    k = make_engine(threads)
    stop = threading.Event()
    th = None
    if ollama:
        th = threading.Thread(target=ollama_load, args=(stop,), daemon=True)
        th.start()
        time.sleep(2.0)  # let Ollama ramp up
    if mode == "create":
        first, total, dur, n = bench_create_sentence(k)
    else:
        first, total, dur = asyncio.run(bench_create_stream(k, maxph))
        n = None
    if th is not None:
        th.join(timeout=120)
    return {"threads": threads, "mode": mode, "maxph": maxph, "ollama": ollama,
            "first_chunk_s": round(first, 3), "total_s": round(total, 3),
            "audio_dur_s": round(dur, 3), "n_chunks": n,
            "rtf": round(total / dur, 3) if dur else None}


def main():
    ac, bat = ac_status()
    print("ACLineStatus", ac, "battery%", bat, flush=True)
    results = []
    for threads in (2, 4, 6):
        # create() baseline, no ollama
        r = run_one(threads, "create", ollama=False)
        results.append(r); print(json.dumps(r), flush=True)
        # create() with ollama
        r = run_one(threads, "create", ollama=True)
        results.append(r); print(json.dumps(r), flush=True)
    for threads in (2, 4, 6):
        for maxph in (100, 150, 200, 510):
            r = run_one(threads, "stream", maxph=maxph, ollama=False)
            results.append(r); print(json.dumps(r), flush=True)
            r = run_one(threads, "stream", maxph=maxph, ollama=True)
            results.append(r); print(json.dumps(r), flush=True)
    out = r"C:\Phiona\Phase15-bench-results.json"
    import json as _j
    with open(out, "w") as f:
        _j.dump({"ac": ac, "battery_percent": bat, "results": results}, f, indent=2)
    print("saved", out, flush=True)


if __name__ == "__main__":
    main()
