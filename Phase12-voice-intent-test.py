"""Phase 12b: voice intent + capability tests on the real Tauri desktop app.

Covers Gemini and Ollama: auto-speak on/off, explicit spoken requests,
read-last-response, stop speaking, text only, capability question.
"""
import importlib.util, json, time
from pathlib import Path

spec = importlib.util.spec_from_file_location("dt", r"C:\Phiona\Phase12-desktop-test.py")
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)

OUT = Path(r"C:\Phiona\Phase12-voice-intent-results.json")


ROW_JS = """(id => [...document.querySelectorAll('button')].find(b => { const t = (b.innerText || '').trim(); return t === id || t === id + '\\nActive' || t.startsWith(id + '\\n'); }))(%s)"""


def select_model(cdp, model_id):
    if not dt.go_chat(cdp):
        return {"ok": False, "why": "chat page not ready"}
    # Open the model palette from the sidebar model button (it shows the current model and ⌘K).
    if not cdp.ev("!!(%s)" % (ROW_JS % json.dumps(model_id))):
        cdp.ev("""(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('\u2318K')); if (b) { b.click(); return true; } return false; })()""")
    ok = dt.wait_until(cdp, "!!(%s)" % (ROW_JS % json.dumps(model_id)), timeout=10)
    if not ok:
        return {"ok": False, "why": "model row not found"}
    cdp.ev("""(id => { const b = %s; if (b) { b.click(); return true; } return false; })(%s)""" % (ROW_JS % 'id', json.dumps(model_id)))
    # wait until the palette closes and the sidebar button shows the chosen model
    shown = dt.wait_until(cdp, """(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('\u2318K')); return b && (b.innerText || '').trim().startsWith(%s); })()""" % json.dumps(model_id), timeout=12)
    time.sleep(0.8)
    footer = cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('\u2318K')); return b ? b.innerText.replace(/\s+/g, ' ').trim() : null; })()")
    return {"ok": bool(shown), "footer": footer}


def set_autospeak(cdp, on):
    cur = cdp.ev("""(() => { const b = [...document.querySelectorAll('button')].find(b => /Auto-speak (on|off)/.test((b.innerText || '').trim())); return b ? b.innerText.trim() : null; })()""")
    want = "Auto-speak on" if on else "Auto-speak off"
    if cur != want:
        cdp.ev("""(want => { const b = [...document.querySelectorAll('button')].find(b => /Auto-speak (on|off)/.test((b.innerText || '').trim())); if (b) { b.click(); return true; } return false; })(%s)""" % json.dumps(want))
        time.sleep(0.6)
    after = cdp.ev("""(() => { const b = [...document.querySelectorAll('button')].find(b => /Auto-speak (on|off)/.test((b.innerText || '').trim())); return b ? b.innerText.trim() : null; })()""")
    return after


def compact(r, extra=()):
    keys = ("wall_s", "final_label", "text_chars", "last_text", "tts_requests", "tts_providers", "tts_ok", "audio_play_started", "audio_ended", "audio_rejected", "voice_error", "audio_overlaps_text_stream") + tuple(extra)
    d = {k: r.get(k) for k in keys}
    if "tts_requests" not in r and "events" in r:
        evs = r["events"]
        d["tts_requests"] = len([e for e in evs if e["name"] == "tts_request"])
        d["tts_providers"] = sorted({str(e.get("provider")) for e in evs if e["name"] == "tts_request"})
        d["tts_ok"] = len([e for e in evs if e["name"] == "tts_response" and e.get("status") == 200])
        d["audio_play_started"] = len([e for e in evs if e["name"] == "audio_play_started"])
        d["audio_ended"] = len([e for e in evs if e["name"] == "audio_ended"])
        d["audio_rejected"] = len([e for e in evs if e["name"] == "audio_play_rejected"])
    d["first_tts_snippets"] = [e.get("snippet") for e in r.get("events", []) if e["name"] == "tts_request"][:3]
    return d


def main():
    t = dt.target()
    cdp = dt.CDP(t["webSocketDebuggerUrl"])
    results = {"desktop_target": t["url"]}
    try:
        dt.install_probe(cdp)
        cdp.ev("window.__failTts = false; true")
        results["tauri"] = bool(cdp.ev("!!window.__TAURI_INTERNALS__"))
        results["settings"] = {}
        results["models"] = {}
        for label, model_id in (("gemini", "gemini/gemini-2.5-flash-lite"), ("ollama", "qwen3.5:0.8b")):
            r = select_model(cdp, model_id)
            if not r.get("ok") and model_id.startswith("gemini"):
                for alt in ("gemini/gemini-3.5-flash-lite", "gemini/gemini-2.5-flash", "gemini-2.5-flash", "gemini-3-flash-preview"):
                    r = select_model(cdp, alt)
                    if r.get("ok"):
                        model_id = alt
                        break
            res = {"model": model_id, "select": r}
            results["models"][label] = {"id": model_id, "footer": r.get("footer")}
            print(f"[{label}] model: {model_id} -> {r}", flush=True)
            turns = {}

            # 1. Auto-speak ON + ordinary text message
            print(f"[{label}] 1 auto ON", flush=True)
            res["autospeak_on"] = set_autospeak(cdp, True)
            dt.new_chat(cdp)
            turns["auto_on"] = dt.run_turn(cdp, "Hello")

            # 2. Auto-speak OFF + ordinary text message
            print(f"[{label}] 2 auto OFF", flush=True)
            res["autospeak_off"] = set_autospeak(cdp, False)
            dt.new_chat(cdp)
            turns["auto_off"] = dt.run_turn(cdp, "What is two plus two? Answer in one short sentence.")

            # 3. Auto-speak OFF + explicit "Say your answer aloud."
            print(f"[{label}] 3 say aloud", flush=True)
            dt.new_chat(cdp)
            turns["say_aloud"] = dt.run_turn(cdp, "Say your answer aloud. What is the capital of France? Answer in one short sentence.")

            # 4. Read your previous response aloud.
            print(f"[{label}] 4 read previous", flush=True)
            turns["read_previous"] = dt.run_turn(cdp, "Read your previous response aloud.")

            # 5. Stop speaking during playback of a fresh spoken reply
            print(f"[{label}] 5 stop speaking", flush=True)
            dt.new_chat(cdp)
            turns["speak_for_stop"] = dt.run_turn(cdp, "Say your answer aloud in about 30 words: why is the sky blue?")
            # start read-last and stop mid-playback
            dt.reset_probe(cdp)
            dt.type_and_send(cdp, "Read your previous response aloud.")
            t0 = time.time()
            stopped = False
            while time.time() - t0 < 60:
                st = dt.state(cdp)
                if st["playStarted"] >= 1 and st["label"] == "speaking":
                    break
                time.sleep(0.2)
            dt.reset_probe(cdp)
            before_tts = dt.state(cdp)
            dt.type_and_send(cdp, "Stop speaking.")
            t_stop = time.time()
            time.sleep(4.5)
            after = dt.state(cdp)
            reqs = [e for e in dt.events(cdp) if e["name"] == "tts_request"]
            evs = dt.events(cdp)
            turns["stop_speaking"] = {
                "before": {"label": before_tts["label"], "playStarted": before_tts["playStarted"]},
                "after": {"label": after["label"], "hasStopVoice": after["hasStopVoice"], "playStarted": after["playStarted"], "last_text": after["lastText"]},
                "tts_requests_after_stop": len(reqs),
                "audio_paused": len([e for e in evs if e["name"] == "audio_paused"]),
                "audio_ended": len([e for e in evs if e["name"] == "audio_ended"]),
            }

            # 6. Text only override with auto-speak ON
            print(f"[{label}] 6 text only", flush=True)
            res["autospeak_on_again"] = set_autospeak(cdp, True)
            dt.new_chat(cdp)
            turns["text_only"] = dt.run_turn(cdp, "Answer using text only. Tell me one fun fact about cats in one short sentence.")

            # 7. Capability question (auto-speak OFF, answer from app state)
            print(f"[{label}] 7 capability", flush=True)
            res["autospeak_off_again"] = set_autospeak(cdp, False)
            dt.new_chat(cdp)
            turns["capability"] = dt.run_turn(cdp, "Do you have voice configured?")

            res["turns"] = turns
            results[label] = res
            for k, v in turns.items():
                print(f"  [{label}] {k}: {json.dumps(compact(v), ensure_ascii=False)[:400]}", flush=True)

        # restore auto-speak ON (original setting)
        set_autospeak(cdp, True)
        results["paid_elevenlabs_request"] = any(
            e.get("provider") == "elevenlabs"
            for m in ("gemini", "ollama")
            for v in results.get(m, {}).get("turns", {}).values()
            for e in v.get("events", [])
            if e.get("name") == "tts_request"
        )
        # delete test conversations
        prefixes = ["Hello", "What is two plus two", "Say your answer aloud", "Read your previous response aloud", "Stop speaking", "Answer using text only", "Do you have voice configured"]
        cdp.ev("""(prefixes => {
          const btns = [...document.querySelectorAll('button')].filter(b => prefixes.some(p => (b.innerText || '').trim().startsWith(p)) && b.querySelector('[title="Delete conversation"]') === null);
          for (const b of btns) { const d = b.parentElement ? b.parentElement.querySelector('[title="Delete conversation"]') : null; if (d) d.click(); }
          return btns.length;
        })(%s)""" % json.dumps(prefixes))
    finally:
        cdp.close()
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("saved", OUT)


if __name__ == "__main__":
    main()
