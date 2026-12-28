"""Phase 11 real-browser check: consecutive turns + cancel during speech."""
import json
import sys
import time
from pathlib import Path

import httpx
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent / "OpenJarvis-desktop-v1.0.2"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from openjarvis.server.auth_token import get_token  # noqa: E402
from importlib import import_module  # noqa: E402

ui = import_module("Phase11-ui-test")

INIT = ui.INIT.replace(
    "rec('audio_error', { code: el.error ? el.error.code : null }); });",
    "rec('audio_error', { code: el.error ? el.error.code : null }); });\n"
    "        el.addEventListener('pause', function() { rec('audio_paused', { t: Math.round(el.currentTime * 100) / 100 }); });",
)


def page_ready(cdp):
    return ui.wait_until(
        cdp,
        """(() => {
          const ta = document.querySelector('textarea[placeholder="Message Phiona..."]');
          const footer = [...document.querySelectorAll('span')].some(s => (s.textContent || '').trim() === 'Ollama · qwen3.5:0.8b');
          return !!ta && !ta.disabled && footer;
        })()""",
        timeout=60,
    )


def send(cdp, text):
    cdp.evaluate(
        """((text) => {
          const ta = document.querySelector('textarea[placeholder="Message Phiona..."]');
          const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
          setter.call(ta, text);
          ta.dispatchEvent(new Event('input', { bubbles: true }));
          return true;
        })(%s)"""
        % json.dumps(text)
    )
    time.sleep(0.25)
    return cdp.evaluate(
        """(() => { const b = document.querySelector('[title="Send message"]'); if (b && !b.disabled) { b.click(); return true; } return false; })()"""
    )


def state(cdp):
    return cdp.evaluate(
        """(() => {
          const bubbles = [...document.querySelectorAll('.prose')];
          const last = bubbles.length ? bubbles[bubbles.length - 1] : null;
          const text = last ? last.innerText : '';
          const body = document.body.innerText;
          const ev = window.__probe.events;
          return {
            len: text.length, text: text,
            stopBtn: !!document.querySelector('[title="Stop generating"]'),
            speaking: body.includes('Speaking'),
            ttsReqs: ev.filter(e => e.name === 'tts_request').length,
            ttsRes: ev.filter(e => e.name === 'tts_response').length,
            started: ev.filter(e => e.name === 'audio_play_started').length,
            ended: ev.filter(e => e.name === 'audio_ended').length,
            paused: ev.filter(e => e.name === 'audio_paused').length,
            voiceError: (body.match(/Voice unavailable:[^\\n]*/) || [null])[0],
          };
        })()"""
    )


def wait_turn_done(cdp, prev_reqs=0, timeout=120):
    deadline = time.time() + timeout
    speaking_seen = False
    st = None
    while time.time() < deadline:
        st = state(cdp)
        if st["speaking"]:
            speaking_seen = True
        if st.get("voiceError"):
            break
        new_reqs = st["ttsReqs"] - prev_reqs
        if (
            not st["stopBtn"] and not st["speaking"] and st["len"] > 0
            and new_reqs > 0
            and st["ttsRes"] >= st["ttsReqs"]
            and st["ended"] + st["paused"] >= st["ttsRes"]
        ):
            break
        time.sleep(0.5)
    return st, speaking_seen


def main():
    targets = httpx.get(f"http://127.0.0.1:{ui.CDP_PORT}/json/list", timeout=5).json()
    pages = [t for t in targets if t.get("type") == "page"]
    page = pages[0]
    cdp = ui.CDP(page["webSocketDebuggerUrl"])
    out = {}
    try:
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Page.addScriptToEvaluateOnNewDocument", {"source": INIT})
        cdp.send("Page.navigate", {"url": ui.APP + "/"})
        out["ready"] = bool(page_ready(cdp))
        time.sleep(1.0)
        cdp.evaluate("window.__probe.events = []; true")

        # ---- Consecutive turns ----
        turns = []
        base = 0
        for prompt in ["Hello", "What is two plus two?"]:
            if not send(cdp, prompt):
                turns.append({"prompt": prompt, "error": "send failed"})
                break
            t0 = time.time()
            st, spoke = wait_turn_done(cdp, prev_reqs=base)
            base = st["ttsReqs"]
            turns.append({
                "prompt": prompt,
                "wall_s": round(time.time() - t0, 2),
                "text": st["text"],
                "tts_clips": st["ttsReqs"],
                "played": st["ended"],
                "speaking_seen": spoke,
                "voice_error": st.get("voiceError"),
            })
            time.sleep(0.6)
        out["consecutive_turns"] = turns

        # ---- Cancel during speech ----
        cdp.evaluate("window.__probe.events = []; true")
        base = 0
        started = send(cdp, "Please tell me about the ocean in four short sentences.")
        cancel = {"submitted": bool(started)}
        if started:
            t0 = time.time()
            while time.time() - t0 < 90:
                st = state(cdp)
                if st["voiceError"]:
                    cancel["voice_error"] = st["voiceError"]
                    break
                if st["started"] >= 1:
                    break
                time.sleep(0.25)
            cancel["first_audio_seen"] = st["started"] >= 1 if st else False
            cancel["before_stop"] = {k: st[k] for k in ("ttsReqs", "started", "ended")} if st else None
            # Click the Stop button in the speaking banner (same handler as
            # the global stop-speaking control).
            clicked = cdp.evaluate(
                """(() => {
                  const b = [...document.querySelectorAll('button')].find(x => (x.textContent || '').trim() === 'Stop');
                  if (b) { b.click(); return true; }
                  return false;
                })()"""
            )
            cancel["stop_clicked"] = bool(clicked)
            time.sleep(1.0)
            cancel["immediately_after_stop"] = {k: state(cdp)[k] for k in ("ttsReqs", "started", "ended", "paused", "speaking")}
            time.sleep(4.0)
            after = state(cdp)
            cancel["four_seconds_after_stop"] = {k: after[k] for k in ("ttsReqs", "started", "ended", "paused", "speaking")}
            cancel["events_after_stop"] = cdp.evaluate("window.__probe.events")
        out["cancel_during_speech"] = cancel
    finally:
        cdp.close()
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
