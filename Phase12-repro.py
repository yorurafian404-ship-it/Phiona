"""Phase 12 repro: time sentence-level TTS requests during a real streaming chat."""
import json, sys, time, re, urllib.request
sys.path.insert(0, r"C:\Phiona\OpenJarvis-desktop-v1.0.2\src")
from openjarvis.server.auth_token import get_token

BASE = "http://127.0.0.1:8000"
TOKEN = get_token()
H = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}


def post(path, payload, timeout=120):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(), headers=H)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        return r.status, data, time.perf_counter() - t0


t0 = time.perf_counter()
print("status:", post("/v1/phiona/voice/synthesize", {"text": "Hello.", "provider": "kokoro"})[0::2])

# stream a chat answer, measure first token and TTS per sentence while LLM runs
prompt = "Tell me a short story about a lighthouse keeper. Use five short sentences."
body = {"model": "qwen3.5:4b", "messages": [{"role": "user", "content": prompt}], "stream": True, "max_tokens": 300}
req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(), headers=H)
acc = ""
sentences = []
first_tok = None
t_stream0 = time.perf_counter()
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
        delta = (obj.get("choices") or [{}])[0].get("delta") or {}
        c = delta.get("content")
        if c:
            if first_tok is None:
                first_tok = time.perf_counter() - t_stream0
                print(f"first token: {first_tok:.2f}s")
            acc += c
            # complete sentences
            m = re.findall(r"[^.!?\n]+[.!?]+", acc)
stream_done = time.perf_counter() - t_stream0
print(f"stream done: {stream_done:.2f}s  chars={len(acc)}")
print("text:", acc.strip()[:500])

parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", acc.strip()) if s.strip()]
print(f"{len(parts)} parts")
for i, p in enumerate(parts):
    st, data, dt = post("/v1/phiona/voice/synthesize", {"text": p, "provider": "kokoro", "voice": "af_heart"})
    print(f"  [{i}] {dt:.2f}s  {len(data)} bytes  {p[:70]!r}")
