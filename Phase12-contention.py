"""Phase 12: Kokoro synthesis speed while Ollama is generating (CPU contention)."""
import json, sys, threading, time, urllib.request
sys.path.insert(0, r"C:\Phiona\OpenJarvis-desktop-v1.0.2\src")
from kokoro_onnx import Kokoro
import onnxruntime as rt

MODEL = r"C:/Phiona/kokoro-models/kokoro-v1.0.onnx"
VOICES = r"C:/Phiona/kokoro-models/voices-v1.0.bin"
SENTENCES = [
    "Hello there, this is a short test sentence.",
    "The old lighthouse creaked softly as the wind howled outside the small window.",
    "Oliver climbed the spiral stairs just in time to raise the beam and warn the small fishing boat of the rocks ahead.",
]


def make(threads, spin):
    so = rt.SessionOptions()
    so.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.intra_op_num_threads = threads
    so.inter_op_num_threads = 1
    if not spin:
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        try:
            so.add_session_config_entry("session.inter_op.allow_spinning", "0")
        except Exception:
            pass
    sess = rt.InferenceSession(MODEL, sess_options=so, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(sess, VOICES)


def ollama_load(stop):
    body = json.dumps({"model": "qwen3.5:4b", "prompt": "Write a long detailed essay about the ocean.", "stream": False, "options": {"num_predict": 220}}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=300).read()
    except Exception as e:
        print("ollama load err", e)
    stop.set()


configs = [(6, True), (4, True), (2, True), (4, False), (2, False), (1, False)]
for threads, spin in configs:
    t0 = time.perf_counter()
    k = make(threads, spin)
    load_s = time.perf_counter() - t0
    k.create("Hello.", voice="af_heart", speed=1.0, lang="en-us", trim=True)
    stop = threading.Event()
    th = threading.Thread(target=ollama_load, args=(stop,), daemon=True)
    th.start()
    time.sleep(2.0)
    times = []
    total_audio = 0.0
    for s in SENTENCES:
        t1 = time.perf_counter()
        samples, sr = k.create(s, voice="af_heart", speed=1.0, lang="en-us", trim=True)
        dt = time.perf_counter() - t1
        times.append(round(dt, 2))
        total_audio += len(samples) / sr
    th.join(timeout=120)
    print(f"threads={threads} spin={spin} load={load_s:.1f}s solo_synth_per_sentence={times} audio={total_audio:.1f}s total_synth={sum(times):.1f}s")
