"""Phase 12: measure streaming chat -> sentence TTS -> audio timeline."""
import json, re, sys, threading, time, urllib.request, wave, io
sys.path.insert(0, r"C:\Phiona\OpenJarvis-desktop-v1.0.2\src")
from openjarvis.server.auth_token import get_token

BASE = "http://127.0.0.1:8000"
TOKEN = get_token()
H = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}


def wait_health(timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def post_tts(text, results, idx, t_submit):
    payload = {"text": text, "provider": "kokoro", "voice": "af_jessica"}
    req = urllib.request.Request(BASE + "/v1/phiona/voice/synthesize", data=json.dumps(payload).encode(), headers=H)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            data = r.read()
            t1 = time.perf_counter()
            try:
                with wave.open(io.BytesIO(data)) as w:
                    dur = w.getnframes() / float(w.getframerate())
            except Exception:
                dur = 0.0
            results[idx] = {"start": t0 - t_submit, "end": t1 - t_submit, "sec": round(t1 - t0, 2), "dur": round(dur, 2), "bytes": len(data)}
    except Exception as e:
        results[idx] = {"start": t0 - t_submit, "end": time.perf_counter() - t_submit, "error": str(e)}


assert wait_health(), "backend not healthy"

# 1. voices / status
with urllib.request.urlopen(urllib.request.Request(BASE + "/v1/phiona/voice/status", headers=H), timeout=60) as r:
    st = json.loads(r.read())
print("kokoro status:", st["kokoro"]["status"], "voices:", len(st["kokoro"]["voices"]),
      "af_jessica:", any(v["id"] == "af_jessica" for v in st["kokoro"]["voices"]))

prompt = sys.argv[1] if len(sys.argv) > 1 else "Tell me a short story about a lighthouse keeper. Use six short sentences."
body = {"model": "qwen3.5:4b", "messages": [{"role": "user", "content": prompt}], "stream": True, "max_tokens": 400}
req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(), headers=H)
acc = ""
spoken_len = 0
boundary = re.compile(r'[.!?…]+["\')\]]*\s+|\n+')
results = {}
threads = []
t_submit = time.perf_counter()
first_tok = None
with urllib.request.urlopen(req, timeout=180) as r:
    for raw in r:
        line = raw.decode("utf-8", "ignore").strip()
        if not line.startswith("data:"):
            continue
        d = line[5:].strip()
        if d == "[DONE]":
            break
        try:
            obj = json.loads(d)
        except Exception:
            continue
        c = ((obj.get("choices") or [{}])[0].get("delta") or {}).get("content")
        if not c:
            continue
        if first_tok is None:
            first_tok = time.perf_counter() - t_submit
            print(f"first token: {first_tok:.2f}s")
        acc += c
        rest = acc[spoken_len:]
        m = boundary.search(rest)
        if m and m.end() >= 2:
            seg = rest[:m.end()].strip()
            spoken_len += m.end()
            idx = len(threads)
            t = threading.Thread(target=post_tts, args=(seg, results, idx, t_submit), daemon=True)
            t.start()
            threads.append(t)
            print(f"  sentence {idx} queued at {time.perf_counter()-t_submit:.2f}s: {seg[:60]!r}")
stream_done = time.perf_counter() - t_submit
print(f"stream done: {stream_done:.2f}s chars={len(acc)}")
for t in threads:
    t.join()
for k in sorted(results):
    print("  tts", k, results[k])
print("first TTS start:", min(v["start"] for v in results.values() if "start" in v))
print("first audio data:", min(v["end"] for v in results.values() if "end" in v and "error" not in v))
