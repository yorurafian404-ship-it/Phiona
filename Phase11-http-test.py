"""Phase 11 HTTP checks against the live Phiona backend (no ElevenLabs calls)."""
import io
import json
import os
import sys
import time
import wave
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent / "OpenJarvis-desktop-v1.0.2"
sys.path.insert(0, str(ROOT / "src"))
from openjarvis.server.auth_token import get_token  # noqa: E402

H = {"Authorization": f"Bearer {get_token()}"}
OUT = Path(__file__).resolve().parent / "Phase11-audio"
OUT.mkdir(exist_ok=True)

GREET = "Hello. How can I help you today?"
THREE = "Good morning. The weather is calm and clear today. Would you like me to summarize your schedule?"

c = httpx.Client(base_url=BASE, headers=H, timeout=120.0)
res = {}

# 1. status
r = c.get("/v1/phiona/voice/status")
st = r.json()
res["status_code"] = r.status_code
res["kokoro_state"] = st["kokoro"]["status"]
res["kokoro_loaded"] = st["kokoro"]["loaded"]
res["elevenlabs_configured"] = st["elevenlabs"]["configured"]
assert "sk_" not in r.text.lower() and "api_key" not in r.text.lower()

# 2. greeting, repeated (same loaded model must be reused)
for i, text in enumerate([GREET, GREET, THREE]):
    t0 = time.perf_counter()
    r = c.post(
        "/v1/phiona/voice/synthesize",
        json={"text": text, "speed": 1.0, "provider": "kokoro", "voice": "af_heart"},
    )
    wall = round(time.perf_counter() - t0, 3)
    entry = {
        "http": r.status_code,
        "wall_s": wall,
        "content_type": r.headers.get("content-type"),
        "tts": r.headers.get("x-phiona-tts"),
        "voice": r.headers.get("x-phiona-voice"),
        "synth_s": r.headers.get("x-phiona-synth-seconds"),
        "audio_s": r.headers.get("x-phiona-audio-seconds"),
        "bytes": len(r.content),
    }
    if r.status_code == 200:
        w = wave.open(io.BytesIO(r.content), "rb")
        entry["wav"] = [w.getnchannels(), w.getsampwidth(), w.getframerate(), round(w.getnframes() / w.getframerate(), 2)]
        w.close()
        (OUT / f"clip_{i}.wav").write_bytes(r.content)
    res[f"call_{i}"] = entry

# 3. voice switch (Bella) works without reloading
r = c.post("/v1/phiona/voice/synthesize", json={"text": GREET, "provider": "kokoro", "voice": "af_bella"})
res["bella"] = {"http": r.status_code, "voice": r.headers.get("x-phiona-voice"), "synth_s": r.headers.get("x-phiona-synth-seconds")}
if r.status_code == 200:
    (OUT / "clip_bella.wav").write_bytes(r.content)

# 4. speed works
r = c.post("/v1/phiona/voice/synthesize", json={"text": GREET, "provider": "kokoro", "voice": "af_heart", "speed": 1.2})
res["speed_1_2"] = {"http": r.status_code, "audio_s": r.headers.get("x-phiona-audio-seconds")}

# 5. auto never falls back to paid provider (uses kokoro)
r = c.post("/v1/phiona/voice/synthesize", json={"text": GREET, "provider": "auto"})
res["auto"] = {"http": r.status_code, "tts": r.headers.get("x-phiona-tts")}

# 6. unknown voice -> clear 400
r = c.post("/v1/phiona/voice/synthesize", json={"text": GREET, "provider": "kokoro", "voice": "nope"})
res["bad_voice"] = {"http": r.status_code, "detail": r.json().get("detail", "")[:160]}

# 7. unknown provider -> 400
r = c.post("/v1/phiona/voice/synthesize", json={"text": GREET, "provider": "sapi"})
res["bad_provider"] = {"http": r.status_code, "detail": r.json().get("detail", "")[:160]}

# 8. missing text -> 400
r = c.post("/v1/phiona/voice/synthesize", json={"provider": "kokoro"})
res["no_text"] = {"http": r.status_code}

# 9. voices endpoint
r = c.get("/v1/phiona/voice/voices")
v = r.json()
res["voices"] = {"http": r.status_code, "kokoro_count": len(v["kokoro"]), "elevenlabs": [x["id"] for x in v["elevenlabs"]]}

# 10. status again: still loaded, no reload
r = c.get("/v1/phiona/voice/status")
st2 = r.json()["kokoro"]
res["status_after"] = {"status": st2["status"], "loaded": st2["loaded"], "load_seconds": st2["load_seconds"]}

# 11. STT health untouched
r = c.get("/v1/speech/health")
res["stt_health"] = {"http": r.status_code, "body": r.json()}

print(json.dumps(res, indent=2))
