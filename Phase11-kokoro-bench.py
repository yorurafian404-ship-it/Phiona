"""Phase 11 benchmark for Phiona's local Kokoro TTS engine.

Run with the project venv python:
  .venv/Scripts/python.exe ../Phase11-kokoro-bench.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "OpenJarvis-desktop-v1.0.2"
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("PHIONA_KOKORO_MODEL_DIR", "C:/Phiona/kokoro-models")

from openjarvis.server.kokoro_engine import KokoroEngine, VOICE_CATALOG  # noqa: E402

try:
    import psutil  # type: ignore

    PROC = psutil.Process()
except Exception:  # pragma: no cover
    psutil = None
    PROC = None


def mem_mb() -> float | None:
    return round(PROC.memory_info().rss / (1024 * 1024), 1) if PROC else None


def f0_mean(samples, sr: int) -> float | None:
    """Rough mean pitch (Hz) over voiced frames by autocorrelation."""
    import numpy as np

    x = np.asarray(samples, dtype=np.float32)
    if x.size < sr // 4:
        return None
    frame = int(sr * 0.04)
    hop = int(sr * 0.02)
    lo, hi = int(sr / 350), int(sr / 70)
    f0s = []
    for start in range(0, len(x) - frame, hop):
        seg = x[start : start + frame]
        if float(np.sqrt(np.mean(seg * seg))) < 0.01:
            continue
        seg = seg - seg.mean()
        corr = np.correlate(seg, seg, mode="full")[frame - 1 :]
        if corr[0] <= 0:
            continue
        region = corr[lo:hi]
        if region.size == 0:
            continue
        lag = int(np.argmax(region)) + lo
        if corr[lag] / corr[0] > 0.35:
            f0s.append(sr / lag)
    if not f0s:
        return None
    return round(float(np.median(f0s)), 1)


GREETING = "Hello. How can I help you today?"
THREE = (
    "Good morning. The weather is calm and clear today. "
    "Would you like me to summarize your schedule?"
)
LONG500 = (
    "Photosynthesis is the process that plants use to turn light into chemical energy. "
    "It happens mostly in the leaves, inside small structures called chloroplasts. "
    "Chlorophyll gives leaves their green color and absorbs light from the sun. "
    "The plant takes in carbon dioxide from the air through tiny pores called stomata. "
    "It also pulls water up from the soil through its roots and stems. "
    "Inside the chloroplasts, light energy splits water molecules and releases oxygen. "
    "That oxygen leaves the leaf and enters the air we breathe. "
    "The remaining hydrogen is combined with carbon dioxide to build glucose, a simple sugar. "
    "Glucose stores energy in its chemical bonds, and the plant uses it to grow. "
    "Some of the sugar is turned into starch and kept for later use. "
    "Plants also use glucose to make cellulose, which strengthens their cell walls. "
    "The overall process can be written as six molecules of carbon dioxide plus six molecules of water, "
    "turned into one molecule of glucose and six molecules of oxygen using light energy. "
    "This equation looks simple, but the real process has many steps. "
    "The light-dependent reactions happen first, in the membranes of the thylakoids. "
    "There, pigments capture photons and pass the energy along a chain of proteins. "
    "Water is split in this stage, and oxygen is released as a byproduct. "
    "The energy is stored briefly in two carrier molecules, ATP and NADPH. "
    "The second stage is called the Calvin cycle or the light-independent reactions. "
    "It takes place in the fluid around the thylakoids, called the stroma. "
    "An enzyme named Rubisco grabs carbon dioxide and attaches it to an existing sugar. "
    "Using energy from ATP and NADPH, the plant builds three-carbon sugars from that carbon. "
    "Some of these sugars are exported to feed the rest of the plant. "
    "The cycle then regenerates its starting material so it can keep going. "
    "Photosynthesis matters for almost every living thing on Earth. "
    "It supplies the oxygen in the atmosphere and forms the base of most food chains. "
    "It also removes carbon dioxide from the air, which helps regulate the climate. "
    "Fossil fuels that we burn today were formed from plants and other organisms that stored energy "
    "through photosynthesis millions of years ago. "
    "Scientists study photosynthesis to improve crop yields and to design better solar fuels. "
    "Even a small change in how plants capture light can have a large effect on agriculture. "
    "Farmers care about light, water, temperature, and carbon dioxide because each one affects the rate. "
    "When light is too strong, plants protect themselves by releasing extra energy as heat. "
    "When water is scarce, they close their stomata and slow the process to save water. "
    "The balance between these factors decides how much sugar a plant can make each day. "
    "In short, photosynthesis is a natural solar factory that turns sunlight, air, and water into food."
)


def run() -> dict:
    out: dict = {"hardware": os.environ.get("PROCESSOR_IDENTIFIER", "unknown")}
    t_import0 = time.perf_counter()
    from kokoro_onnx import Kokoro  # noqa: F401

    out["import_seconds"] = round(time.perf_counter() - t_import0, 3)
    out["ram_before_mb"] = mem_mb()

    engine = KokoroEngine()
    out["status_before_load"] = engine.status()["status"]
    t0 = time.perf_counter()
    engine.ensure_loaded()
    out["init_seconds_including_warmup"] = round(time.perf_counter() - t0, 3)
    out["model_load_seconds"] = engine.status()["load_seconds"]
    out["warmup_seconds"] = engine.status()["warmup_seconds"]
    out["ram_after_load_mb"] = mem_mb()

    # Repeated calls must reuse the loaded model (no reload).
    out["status_after_load"] = engine.status()["status"]
    t_re = time.perf_counter()
    engine.ensure_loaded()
    out["ensure_loaded_again_seconds"] = round(time.perf_counter() - t_re, 5)

    # Latency: first and later sentences, per test text.
    texts = {"greeting": GREETING, "three_sentences": THREE, "long_500_words": LONG500}
    out["word_counts"] = {k: len(v.split()) for k, v in texts.items()}
    lat = {}
    for name, text in texts.items():
        if name == "long_500_words":
            # Sentence-level pipeline: split and measure each sentence, like Phiona.
            import re

            sents = [
                s.strip()
                for s in re.split(r"(?<=[.!?])\s+", text)
                if s.strip()
            ]
            per = []
            for s in sents[:6]:
                r = engine.synthesize_wav(s, "af_heart", 1.0)
                per.append(
                    {
                        "chars": len(s),
                        "synth_s": r["synth_seconds"],
                        "audio_s": r["duration_seconds"],
                        "rtf": r["realtime_factor"],
                    }
                )
            lat[name] = {
                "sentence_count": len(sents),
                "first_sentence": per[0],
                "later_sentences": per[1:],
                "all_sentence_synth_s": round(sum(p["synth_s"] for p in per), 3),
                "ram_mb": mem_mb(),
            }
            continue
        r1 = engine.synthesize_wav(text, "af_heart", 1.0)
        r2 = engine.synthesize_wav(text, "af_heart", 1.0)
        lat[name] = {
            "chars": len(text),
            "first_synth_s": r1["synth_seconds"],
            "first_audio_s": r1["duration_seconds"],
            "first_rtf": r1["realtime_factor"],
            "second_synth_s": r2["synth_seconds"],
            "second_audio_s": r2["duration_seconds"],
            "second_rtf": r2["realtime_factor"],
            "audio_bytes": len(r1["audio"]),
            "sample_rate": r1["sample_rate"],
        }
    out["latency"] = lat

    # Consecutive turns: five short greetings in a row on the same loaded model.
    turns = []
    for i in range(5):
        r = engine.synthesize_wav(GREETING, "af_heart", 1.0)
        turns.append(round(r["synth_seconds"], 3))
    out["consecutive_turns_synth_s"] = turns
    out["ram_after_all_mb"] = mem_mb()

    # Speed effects.
    for sp in (0.9, 1.0, 1.15):
        r = engine.synthesize_wav(THREE, "af_heart", sp)
        out.setdefault("speed", {})[str(sp)] = {
            "synth_s": r["synth_seconds"],
            "audio_s": r["duration_seconds"],
            "rtf": r["realtime_factor"],
        }

    # Voice comparison: identical sample sentences, duration + rough pitch.
    voices = []
    for v in VOICE_CATALOG:
        if v["gender"] != "female" or not v["id"].startswith(("af_", "bf_")):
            continue
        try:
            r = engine.synthesize_wav(THREE, v["id"], 1.0)
            # Re-decode via engine to get raw samples for pitch.
            samples, sr = engine._kokoro.create(
                THREE, voice=v["id"], speed=1.0, lang="en-us", trim=True
            )
            voices.append(
                {
                    "id": v["id"],
                    "label": v["label"],
                    "synth_s": r["synth_seconds"],
                    "audio_s": r["duration_seconds"],
                    "rtf": r["realtime_factor"],
                    "mean_f0_hz": f0_mean(samples, sr),
                }
            )
        except Exception as exc:
            voices.append({"id": v["id"], "error": str(exc)})
    out["voices"] = voices
    return out


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
