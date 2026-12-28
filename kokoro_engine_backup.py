"""Local Kokoro TTS engine for Phiona.

Uses the lightweight CPU implementation ``kokoro-onnx`` (ONNX Runtime, no
PyTorch). The model is loaded once and reused for every sentence. Synthesis
runs off the event loop and is serialized with a lock so the model is never
used concurrently.

The engine produces one WAV clip per completed sentence. Kokoro-ONNX also has
an async chunk generator (``Kokoro.create_stream``) that yields audio batches
while phonemizing; Phiona's sentence pipeline already starts playback after the
first sentence, so this module keeps the simpler, deterministic one-clip-per-
sentence call and documents the difference.
"""

from __future__ import annotations

import importlib.util
import io
import logging
import os
import threading
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_VOICE = "af_heart"
MODEL_FILENAME = "kokoro-v1.0.onnx"
VOICES_FILENAME = "voices-v1.0.bin"
SAMPLE_RATE = 24000

# English voices shipped in voices-v1.0.bin. Female voices come first because
# Phiona uses a soft, natural feminine voice.
VOICE_CATALOG: List[Dict[str, str]] = [
    {
        "id": "af_heart",
        "label": "Heart — US female, warm and soft (default)",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "af_bella",
        "label": "Bella — US female, bright and clear",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "af_nicole",
        "label": "Nicole — US female, soft and breathy",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "af_sarah",
        "label": "Sarah — US female, calm and clear",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "af_aoede",
        "label": "Aoede — US female, gentle and relaxed",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "af_kore",
        "label": "Kore — US female, light and natural",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "af_sky",
        "label": "Sky — US female, young and soft",
        "language": "en-us",
        "gender": "female",
    },
    {
        "id": "bf_emma",
        "label": "Emma — UK female, soft and warm",
        "language": "en-gb",
        "gender": "female",
    },
    {
        "id": "bf_isabella",
        "label": "Isabella — UK female, clear and calm",
        "language": "en-gb",
        "gender": "female",
    },
    {
        "id": "am_michael",
        "label": "Michael — US male, calm",
        "language": "en-us",
        "gender": "male",
    },
    {
        "id": "am_adam",
        "label": "Adam — US male, clear",
        "language": "en-us",
        "gender": "male",
    },
    {
        "id": "bm_george",
        "label": "George — UK male, calm",
        "language": "en-gb",
        "gender": "male",
    },
]

_VOICE_IDS = {v["id"] for v in VOICE_CATALOG}


def _candidate_model_dirs() -> List[Path]:
    dirs: List[Path] = []
    env_dir = os.environ.get("PHIONA_KOKORO_MODEL_DIR", "").strip()
    if env_dir:
        dirs.append(Path(env_dir))
    dirs.append(Path("C:/Phiona/kokoro-models"))
    dirs.append(Path.home() / ".openjarvis" / "kokoro")
    return dirs


def _resolve_paths() -> tuple[Optional[Path], Optional[Path], Path]:
    """Return (model_path, voices_path, searched_dir).

    Explicit file env vars win. Otherwise the first directory that contains
    the model file is used.
    """
    env_model = os.environ.get("PHIONA_KOKORO_MODEL_PATH", "").strip()
    env_voices = os.environ.get("PHIONA_KOKORO_VOICES_PATH", "").strip()
    if env_model and env_voices:
        mp, vp = Path(env_model), Path(env_voices)
        return mp, vp, mp.parent
    env_dir = os.environ.get("PHIONA_KOKORO_MODEL_DIR", "").strip()
    if env_dir:
        # An explicit directory is authoritative: do not silently fall through
        # to another folder when its files are missing.
        mp = Path(env_model) if env_model else Path(env_dir) / MODEL_FILENAME
        vp = Path(env_voices) if env_voices else Path(env_dir) / VOICES_FILENAME
        return mp, vp, Path(env_dir)
    for d in _candidate_model_dirs():
        mp = Path(env_model) if env_model else d / MODEL_FILENAME
        vp = Path(env_voices) if env_voices else d / VOICES_FILENAME
        if mp.is_file() or vp.is_file():
            return mp, vp, d
    d = _candidate_model_dirs()[0]
    return d / MODEL_FILENAME, d / VOICES_FILENAME, d


def voice_language(voice: str) -> str:
    return "en-gb" if voice.startswith("b") else "en-us"


def samples_to_wav(samples: Any, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Convert float samples in [-1, 1] to 16-bit mono PCM WAV bytes."""
    import numpy as np

    pcm = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class KokoroEngine:
    """Loads Kokoro once, keeps it in memory, and synthesizes WAV clips."""

    def __init__(self) -> None:
        self._init_lock = threading.Lock()
        self._synth_lock = threading.Lock()
        self._state = "not_loaded"  # not_loaded|loading|ready|error
        self._error: Optional[str] = None
        self._kokoro: Any = None
        self._load_seconds: Optional[float] = None
        self._warmup_seconds: Optional[float] = None
        self._loaded_at: Optional[float] = None
        self._preload_started = False

    # ---- status -------------------------------------------------------
    def status(self) -> Dict[str, Any]:
        installed = importlib.util.find_spec("kokoro_onnx") is not None
        model_path, voices_path, searched = _resolve_paths()
        model_present = bool(
            model_path and model_path.is_file() and voices_path and voices_path.is_file()
        )
        if not installed:
            state = "not_installed"
        elif not model_present:
            state = "model_missing"
        elif self._state == "ready":
            state = "ready"
        elif self._state == "error":
            state = "error"
        elif self._state == "loading":
            state = "loading"
        else:
            state = "not_loaded"

        size_mb = None
        try:
            if model_path and model_path.is_file():
                size_mb = round(model_path.stat().st_size / (1024 * 1024), 1)
        except OSError:
            pass

        available_voices = list(VOICE_CATALOG)
        if self._kokoro is not None:
            try:
                loaded = set(self._kokoro.get_voices())
                available_voices = [
                    v for v in VOICE_CATALOG if v["id"] in loaded
                ] or available_voices
            except Exception:
                pass

        return {
            "status": state,
            "installed": installed,
            "model_present": model_present,
            "model_dir": str(searched),
            "model_path": str(model_path) if model_path else None,
            "model_size_mb": size_mb,
            "loaded": self._kokoro is not None and self._state == "ready",
            "load_seconds": self._load_seconds,
            "warmup_seconds": self._warmup_seconds,
            "sample_rate": SAMPLE_RATE,
            "default_voice": DEFAULT_VOICE,
            "voices": available_voices,
            "error": self._error,
            "engine": "kokoro-onnx",
            "streaming": "sentence-level",
            "streaming_note": (
                "Phiona synthesizes one WAV clip per completed sentence and "
                "plays it while later sentences are still being generated. "
                "kokoro-onnx can also yield audio batches from one long text, "
                "but Phiona does not use that path."
            ),
            "offline": True,
        }

    # ---- loading ------------------------------------------------------
    def ensure_loaded(self) -> Any:
        """Load the model once (thread-safe). Raises RuntimeError on failure."""
        if self._kokoro is not None and self._state == "ready":
            return self._kokoro
        with self._init_lock:
            if self._kokoro is not None and self._state == "ready":
                return self._kokoro
            if importlib.util.find_spec("kokoro_onnx") is None:
                self._state = "error"
                self._error = (
                    "Kokoro engine is not installed. Run: uv pip install kokoro-onnx"
                )
                raise RuntimeError(self._error)
            model_path, voices_path, searched = _resolve_paths()
            if not model_path or not model_path.is_file():
                self._state = "error"
                self._error = (
                    f"Kokoro model file not found: {model_path}. "
                    f"Download {MODEL_FILENAME} into {searched}."
                )
                raise RuntimeError(self._error)
            if not voices_path or not voices_path.is_file():
                self._state = "error"
                self._error = (
                    f"Kokoro voices file not found: {voices_path}. "
                    f"Download {VOICES_FILENAME} into {searched}."
                )
                raise RuntimeError(self._error)

            self._state = "loading"
            self._error = None
            try:
                t0 = time.perf_counter()
                from kokoro_onnx import Kokoro

                engine = None
                # CPU session tuned for this class of laptop: 6 threads was
                # ~20% faster than the ONNX Runtime default on 8 logical CPUs
                # and leaves headroom for the LLM. Fall back to the library
                # default if a custom provider/session is requested.
                if not os.environ.get("ONNX_PROVIDER"):
                    try:
                        import onnxruntime as rt

                        so = rt.SessionOptions()
                        so.graph_optimization_level = (
                            rt.GraphOptimizationLevel.ORT_ENABLE_ALL
                        )
                        try:
                            threads = int(
                                os.environ.get("PHIONA_KOKORO_THREADS", "6")
                            )
                        except ValueError:
                            threads = 6
                        if threads > 0:
                            so.intra_op_num_threads = min(
                                threads, os.cpu_count() or threads
                            )
                            so.inter_op_num_threads = 1
                        session = rt.InferenceSession(
                            str(model_path),
                            sess_options=so,
                            providers=["CPUExecutionProvider"],
                        )
                        engine = Kokoro.from_session(session, str(voices_path))
                    except Exception as exc:  # pragma: no cover - defensive
                        logger.warning(
                            "Kokoro tuned session failed, using default: %s", exc
                        )
                        engine = None
                if engine is None:
                    engine = Kokoro(str(model_path), str(voices_path))
                self._load_seconds = round(time.perf_counter() - t0, 3)
                self._kokoro = engine
                # Warm up the ONNX session once so the first real sentence is
                # not slower than later ones. Warmup failure is not fatal.
                try:
                    w0 = time.perf_counter()
                    warm_voice = (
                        DEFAULT_VOICE
                        if DEFAULT_VOICE in engine.get_voices()
                        else engine.get_voices()[0]
                    )
                    engine.create(
                        "Hello.",
                        voice=warm_voice,
                        speed=1.0,
                        lang="en-us",
                        trim=True,
                    )
                    self._warmup_seconds = round(time.perf_counter() - w0, 3)
                except Exception as exc:  # pragma: no cover - defensive
                    logger.warning("Kokoro warmup failed: %s", exc)
                    self._warmup_seconds = None
                self._state = "ready"
                self._loaded_at = time.time()
                logger.info(
                    "Kokoro model loaded in %.2fs (warmup %.2fs)",
                    self._load_seconds or 0.0,
                    self._warmup_seconds or 0.0,
                )
                return engine
            except Exception as exc:
                self._state = "error"
                self._kokoro = None
                self._error = f"Kokoro model failed to load: {exc}"
                logger.exception("Kokoro model failed to load")
                raise RuntimeError(self._error) from exc

    def preload_background(self) -> None:
        """Start loading in a background thread if the model is installed."""
        if self._preload_started:
            return
        st = self.status()
        if st["status"] not in ("not_loaded", "loading"):
            return
        if os.environ.get("PHIONA_KOKORO_NO_PRELOAD", "").strip() in ("1", "true"):
            return
        self._preload_started = True

        def _run() -> None:
            try:
                self.ensure_loaded()
            except Exception as exc:
                logger.warning("Kokoro background preload failed: %s", exc)

        threading.Thread(target=_run, name="kokoro-preload", daemon=True).start()

    # ---- synthesis ----------------------------------------------------
    def synthesize_wav(
        self, text: str, voice: str = DEFAULT_VOICE, speed: float = 1.0
    ) -> Dict[str, Any]:
        """Synthesize one clip. Returns audio bytes and timing metadata."""
        voice = (voice or DEFAULT_VOICE).strip() or DEFAULT_VOICE
        if voice not in _VOICE_IDS:
            raise ValueError(
                f"Unknown Kokoro voice '{voice}'. Choose one of: "
                + ", ".join(v["id"] for v in VOICE_CATALOG)
            )
        try:
            speed = float(speed)
        except (TypeError, ValueError):
            speed = 1.0
        speed = max(0.5, min(2.0, speed))

        engine = self.ensure_loaded()
        if voice not in engine.get_voices():
            raise ValueError(
                f"Kokoro voices file does not contain voice '{voice}'."
            )

        t0 = time.perf_counter()
        with self._synth_lock:
            samples, sample_rate = engine.create(
                text,
                voice=voice,
                speed=speed,
                lang=voice_language(voice),
                trim=True,
            )
        wav = samples_to_wav(samples, sample_rate)
        duration = (
            float(len(samples)) / float(sample_rate) if sample_rate else 0.0
        )
        elapsed = time.perf_counter() - t0
        return {
            "audio": wav,
            "voice": voice,
            "speed": speed,
            "sample_rate": sample_rate,
            "duration_seconds": round(duration, 3),
            "synth_seconds": round(elapsed, 3),
            "realtime_factor": round(elapsed / duration, 3) if duration else None,
            "provider": "kokoro",
        }


_engine = KokoroEngine()


def get_kokoro_engine() -> KokoroEngine:
    return _engine
