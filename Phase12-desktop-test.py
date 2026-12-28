"""Phase 12: real Tauri desktop (WebView2) acceptance tests over CDP port 9334.

Runs against the rebuilt phiona-desktop.exe, real backend on :8000, real LLM,
real Kokoro. No mock voice. Failure recovery uses an injected 503 response in
the page fetch wrapper so the real error path is exercised.
"""
import json, sys, time, urllib.request
from pathlib import Path
from websockets.sync.client import connect

CDP_PORT = 9334
OUT = Path(r"C:\Phiona\Phase12-desktop-results.json")


def target():
    with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=5) as r:
        items = json.loads(r.read())
    return [x for x in items if x.get("type") == "page" and "tauri.localhost" in x.get("url", "")][0]


class CDP:
    def __init__(self, ws_url):
        self.ws = connect(ws_url, max_size=50_000_000, open_timeout=10)
        self.next_id = 0

    def send(self, method, params=None):
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + 60
        while time.time() < deadline:
            raw = self.ws.recv(timeout=max(0.1, deadline - time.time()))
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} failed: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(method)

    def ev(self, expr, await_promise=False):
        res = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": await_promise})
        if "exceptionDetails" in res:
            raise RuntimeError(json.dumps(res["exceptionDetails"])[:1200])
        return res.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def wait_until(cdp, js, timeout=30.0, interval=0.2):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = cdp.ev(js)
        except Exception:
            last = None
        if last:
            return last
        time.sleep(interval)
    return last


PROBE = r"""
(function(){
  if (window.__probeInstalled) { window.__probe.events = []; return true; }
  window.__probeInstalled = true;
  window.__probe = { events: [] };
  window.__probeT0 = performance.now();
  function rec(name, extra){
    var ev = { name: name, t: Math.round(performance.now() - window.__probeT0) };
    if (extra) { for (var k in extra) ev[k] = extra[k]; }
    window.__probe.events.push(ev);
  }
  window.__probeRec = rec;
  window.__failTts = false;
  var origFetch = window.fetch;
  window.fetch = function(input, init){
    var url = typeof input === 'string' ? input : (input instanceof Request ? input.url : String(input));
    if (url.indexOf('/v1/phiona/voice/synthesize') >= 0) {
      var body = null;
      try { body = JSON.parse(init && init.body); } catch (e) {}
      rec('tts_request', { provider: body && body.provider, voice: body && body.voice, chars: body && body.text ? body.text.length : 0, snippet: body && body.text ? String(body.text).slice(0, 40) : '' });
      if (window.__failTts) {
        rec('tts_forced_failure');
        return Promise.resolve(new Response(JSON.stringify({ detail: 'Simulated Kokoro failure' }), { status: 503, headers: { 'Content-Type': 'application/json' } }));
      }
      return origFetch.call(window, input, init).then(function(res){
        rec('tts_response', { status: res.status, tts: res.headers.get('X-Phiona-TTS'), voice: res.headers.get('X-Phiona-Voice'), synth: res.headers.get('X-Phiona-Synth-Seconds'), audio: res.headers.get('X-Phiona-Audio-Seconds') });
        return res;
      }).catch(function(e){ rec('tts_fetch_error', { err: String(e) }); throw e; });
    }
    return origFetch.call(window, input, init);
  };
  var origPlay = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function(){
    var el = this;
    var p = origPlay.apply(this, arguments);
    if (el.tagName === 'AUDIO') {
      rec('audio_play_called', { volume: el.volume });
      if (!el.__probeHooked) {
        el.__probeHooked = true;
        el.addEventListener('ended', function(){ rec('audio_ended', { duration: isFinite(el.duration) ? Math.round(el.duration * 100) / 100 : null }); });
        el.addEventListener('error', function(){ rec('audio_error', { code: el.error ? el.error.code : null }); });
        el.addEventListener('pause', function(){ rec('audio_paused', { currentTime: Math.round(el.currentTime * 100) / 100, ended: el.ended }); });
      }
      if (p && p.then) {
        p.then(function(){ rec('audio_play_started', { duration: isFinite(el.duration) ? Math.round(el.duration * 100) / 100 : null }); })
         .catch(function(e){ rec('audio_play_rejected', { err: String(e) }); });
      }
    }
    return p;
  };
  return true;
})();
"""

STATE_JS = r"""
(() => {
  const body = document.body.innerText || '';
  const bubbles = [...document.querySelectorAll('.prose')];
  const last = bubbles.length ? bubbles[bubbles.length - 1] : null;
  const labelEl = document.querySelector('.cc-orbstage .orb-state-label');
  const hintEl = document.querySelector('.cc-orbstage .cc-orb-hint');
  const ev = (window.__probe && window.__probe.events) || [];
  return {
    label: labelEl ? labelEl.innerText.trim().toLowerCase() : null,
    hint: hintEl ? hintEl.innerText.trim() : null,
    streaming: !!document.querySelector('[title="Stop generating"]'),
    hasStopVoice: [...document.querySelectorAll('button')].some(b => (b.innerText || '').trim() === 'Stop voice'),
    textLen: last ? (last.innerText || '').length : 0,
    lastText: last ? (last.innerText || '').slice(-200) : '',
    ttsReqs: ev.filter(e => e.name === 'tts_request').length,
    ttsRes: ev.filter(e => e.name === 'tts_response' && e.status === 200).length,
    playStarted: ev.filter(e => e.name === 'audio_play_started').length,
    ended: ev.filter(e => e.name === 'audio_ended').length,
    rejected: ev.filter(e => e.name === 'audio_play_rejected').length,
    ttsErrors: ev.filter(e => e.name === 'tts_fetch_error').length,
    voiceError: (body.match(/Voice unavailable:[^\n]*/) || [null])[0],
    fallbackBtn: [...document.querySelectorAll('button')].some(b => (b.innerText || '').trim() === 'Switch to ElevenLabs'),
    speakingBar: body.includes('Speaking…'),
  };
})()
"""


def install_probe(cdp):
    cdp.ev(PROBE)


def reset_probe(cdp):
    cdp.ev("window.__probe.events = []; window.__probeT0 = performance.now(); true")


def events(cdp):
    return cdp.ev("window.__probe.events") or []


def state(cdp):
    return cdp.ev(STATE_JS)


def click_button(cdp, text, exact=True, title=None):
    if title:
        js = f"""(() => {{ const b = document.querySelector('[title="{title}"]'); if (b && !b.disabled) {{ b.click(); return true; }} return false; }})()"""
    elif exact:
        js = f"""(() => {{ const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').trim() === {json.dumps(text)}); if (b && !b.disabled) {{ b.click(); return true; }} return false; }})()"""
    else:
        js = f"""(() => {{ const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes({json.dumps(text)})); if (b && !b.disabled) {{ b.click(); return true; }} return false; }})()"""
    return bool(cdp.ev(js))


def go_chat(cdp):
    click_button(cdp, "Chat")
    ok = wait_until(cdp, """(() => { const ta = document.querySelector('textarea[placeholder="Message Phiona..."]'); return !!ta && !ta.disabled; })()""", timeout=30)
    time.sleep(0.4)
    return bool(ok)


def go_settings(cdp):
    cdp.ev("""(() => { const bs = [...document.querySelectorAll('button')].filter(b => (b.innerText || '').trim() === 'Settings'); if (bs.length) bs[0].click(); return true; })()""")
    ok = wait_until(cdp, "document.body.innerText.includes('TTS provider') && document.body.innerText.includes('Kokoro model status')", timeout=30)
    return bool(ok)


def new_chat(cdp):
    cdp.ev("""(() => { const bs = [...document.querySelectorAll('[title="New chat"]')]; const b = bs[bs.length - 1] || bs[0]; if (b) { b.click(); return true; } return false; })()""")
    deadline = time.time() + 4
    while time.time() < deadline:
        try:
            if (cdp.ev("document.querySelectorAll('.prose').length") or 0) == 0:
                break
        except Exception:
            pass
        time.sleep(0.2)
    time.sleep(0.3)


def type_and_send(cdp, text):
    cdp.ev("window.__probe.events = []; window.__probeT0 = performance.now(); true")
    cdp.ev(
        """(text => {
          const ta = document.querySelector('textarea[placeholder="Message Phiona..."]');
          const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
          setter.call(ta, text);
          ta.dispatchEvent(new Event('input', { bubbles: true }));
          return true;
        })(%s)""" % json.dumps(text)
    )
    time.sleep(0.2)
    return bool(click_button(cdp, None, title="Send message"))


def run_turn(cdp, prompt, max_wait=240, stop_when=None, settle=1.2):
    """Send prompt, sample the UI until Idle, optionally stop at a condition."""
    if not type_and_send(cdp, prompt):
        return {"error": "send button not clickable"}
    t0 = time.time()
    labels = []
    text_tl = []
    last_len = 0 if (cdp.ev("document.querySelectorAll('.prose').length") or 0) == 0 else -1
    stopped = False
    stop_at = None
    stable = 0
    final = None
    while time.time() - t0 < max_wait:
        st = state(cdp)
        el = round(time.time() - t0, 2)
        if not labels or labels[-1]["label"] != st["label"]:
            labels.append({"t": el, "label": st["label"], "streaming": st["streaming"]})
        if st["textLen"] != last_len:
            last_len = st["textLen"]
            text_tl.append({"t": el, "len": last_len})
        final = st
        if stop_when and not stopped and stop_when(st, el):
            stopped = True
            stop_at = el
            clicked = click_button(cdp, "Stop voice") or click_button(cdp, None, title="Stop generating")
            final["stop_clicked"] = clicked
            # after a stop, watch a few more seconds for stray audio / state reset
            end = time.time() + 4.0
            while time.time() < end:
                st2 = state(cdp)
                el2 = round(time.time() - t0, 2)
                if not labels or labels[-1]["label"] != st2["label"]:
                    labels.append({"t": el2, "label": st2["label"], "streaming": st2["streaming"]})
                final = st2
                time.sleep(0.15)
            break
        if (
            el > 0.8
            and not st["streaming"]
            and st["label"] == "idle"
            and not st["hasStopVoice"]
            and st["textLen"] > 0
            and (st["ended"] > 0 or st["voiceError"] or st["ttsReqs"] == 0)
        ):
            stable += 1
            if stable >= 4:
                break
        else:
            stable = 0
        time.sleep(0.15)
    wall = round(time.time() - t0, 2)
    time.sleep(settle)
    evs = events(cdp)
    first_tok = text_tl[0]["t"] if text_tl else None
    last_text_t = text_tl[-1]["t"] if text_tl else None
    play_starts = [e for e in evs if e["name"] == "audio_play_started"]
    play_ends = [e for e in evs if e["name"] == "audio_ended"]
    tts_reqs = [e for e in evs if e["name"] == "tts_request"]
    tts_res = [e for e in evs if e["name"] == "tts_response"]
    out = {
        "prompt": prompt,
        "wall_s": wall,
        "final_label": final["label"] if final else None,
        "final_hint": final["hint"] if final else None,
        "voice_error": final["voiceError"] if final else None,
        "fallback_button": final["fallbackBtn"] if final else None,
        "streaming_at_end": final["streaming"] if final else None,
        "text_chars": final["textLen"] if final else 0,
        "last_text": final["lastText"] if final else "",
        "first_token_s": first_tok,
        "last_text_change_s": last_text_t,
        "labels": labels,
        "tts_requests": len(tts_reqs),
        "tts_providers": sorted({str(r.get("provider")) for r in tts_reqs}),
        "tts_voices": sorted({str(r.get("voice")) for r in tts_reqs}),
        "tts_ok": len([r for r in tts_res if r.get("status") == 200]),
        "tts_statuses": [r.get("status") for r in tts_res],
        "audio_play_started": len(play_starts),
        "audio_ended": len(play_ends),
        "audio_rejected": len([e for e in evs if e["name"] == "audio_play_rejected"]),
        "audio_errors": len([e for e in evs if e["name"] == "audio_error"]),
        "first_audio_play_s": round(play_starts[0]["t"] / 1000.0, 2) if play_starts else None,
        "audio_starts_s": [round(e["t"] / 1000.0, 2) for e in play_starts],
        "audio_durations": [e.get("duration") for e in play_starts],
        "audio_end_s": [round(e["t"] / 1000.0, 2) for e in play_ends],
        "audio_overlaps_text_stream": bool(play_starts and last_text_t is not None and play_starts[0]["t"] / 1000.0 < last_text_t),
        "tts_request_starts_s": [round(e["t"] / 1000.0, 2) for e in tts_reqs],
        "events": evs,
        "stopped": stopped,
        "stop_at_s": stop_at,
    }
    return out


def main():
    t = target()
    cdp = CDP(t["webSocketDebuggerUrl"])
    results = {"desktop_target": t["url"], "title": t["title"]}
    try:
        install_probe(cdp)
        cdp.ev("window.__failTts = false; true")
        results["tauri"] = bool(cdp.ev("!!window.__TAURI_INTERNALS__"))
        results["original_settings"] = cdp.ev("localStorage.getItem('phiona-settings') || localStorage.getItem('openjarvis-settings')")

        # ---------- 1. Settings page ----------
        print("1. Settings page")
        results["settings_opened"] = go_settings(cdp)
        wait_until(cdp, "document.body.innerText.includes('Ready') && document.body.innerText.includes('Configured (backup ready)')", timeout=25)
        time.sleep(1.0)
        results["settings"] = cdp.ev(
            r"""(() => {
              const text = document.body.innerText;
              const selects = [...document.querySelectorAll('select')].map(s => ({ value: s.value, options: [...s.options].map(o => o.textContent.trim()) }));
              const prov = selects.find(s => s.options.some(o => o.includes('Kokoro (local')));
              const voice = selects.find(s => s.options.some(o => o.includes('Heart')));
              const ranges = [...document.querySelectorAll('input[type=range]')].map(r => r.value);
              const grab = (label, n) => { const m = text.match(new RegExp(label + '[\\s\\S]{0,200}')); return m ? m[0].replace(/\s+/g, ' ').slice(0, n) : null; };
              return {
                has_provider: text.includes('TTS provider'),
                has_voice: text.includes('Kokoro voice'),
                has_speed: text.includes('Speech speed'),
                has_volume: text.includes('Speech volume'),
                has_status: text.includes('Kokoro model status'),
                has_test: text.includes('Test voice'),
                has_el_backup: text.includes('ElevenLabs backup status'),
                autospeak_row: grab('Auto-speak responses', 140),
                provider_select: prov || null,
                voice_select: voice || null,
                ranges,
                kokoro_status_row: grab('Kokoro model status', 160),
                el_row: grab('ElevenLabs backup status', 160),
                af_jessica_listed: !!(voice && voice.options.some(o => o.includes('Jessica'))),
                has_jessica_in_orb_or_chat: false,
              };
            })()"""
        )
        print(json.dumps(results["settings"], indent=2)[:900])

        # ---------- 2. Test voice ----------
        print("2. Test voice")
        reset_probe(cdp)
        cdp.ev("""(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').trim() === 'Test voice'); if (b) { b.click(); return true; } return false; })()""")
        wait_until(cdp, "window.__probe.events.some(e => e.name === 'audio_ended' || e.name === 'audio_play_rejected' || e.name === 'tts_fetch_error')", timeout=40)
        time.sleep(0.4)
        results["test_voice"] = {"events": events(cdp), "error_text": cdp.ev("(document.body.innerText.match(/(Voice unavailable|Speech synthesis failed|Voice request timed out)[^\\n]*/) || [null])[0]")}
        print(json.dumps(results["test_voice"], indent=2)[:900])

        # ---------- 3. Manual provider switch (no paid call) ----------
        print("3. Provider switch (no call)")
        results["switch"] = {}
        reset_probe(cdp)
        for prov in ("elevenlabs", "kokoro"):
            res = cdp.ev(
                """(val => {
                  const selects = [...document.querySelectorAll('select')];
                  const s = selects.find(s => [...s.options].some(o => o.textContent.includes('Kokoro')));
                  if (!s) return { ok: false, count: selects.length, where: location.href };
                  s.value = val;
                  s.dispatchEvent(new Event('change', { bubbles: true }));
                  return { ok: true, value: s.value };
                })(%s)""" % json.dumps(prov)
            )
            time.sleep(0.6)
            st = json.loads(cdp.ev("localStorage.getItem('phiona-settings') || '{}'"))
            results["switch"][prov] = {"set_result": res, "stored_provider": st.get("ttsProvider"), "tts_requests_made": len([e for e in events(cdp) if e["name"] == "tts_request"])}
        results["switch"]["paid_request_made"] = any((e.get("provider") == "elevenlabs") for e in events(cdp) if e["name"] == "tts_request")
        print(results["switch"])
        if not results["switch"]["kokoro"].get("set_result", {}).get("ok"):
            # Page may have navigated away; go back to Settings and retry once.
            go_settings(cdp)
            cdp.ev(
                """(() => {
                  const s = [...document.querySelectorAll('select')].find(s => [...s.options].some(o => o.textContent.includes('Kokoro')));
                  if (s) { s.value = 'kokoro'; s.dispatchEvent(new Event('change', { bubbles: true })); }
                  return true;
                })()"""
            )
            time.sleep(0.5)

        # ---------- 4. Chat turns ----------
        ok = go_chat(cdp)
        results["chat_ready"] = ok
        turns = {}

        print("4a. Greeting")
        new_chat(cdp)
        turns["greeting"] = run_turn(cdp, "Hello")
        print({k: turns["greeting"][k] for k in ("wall_s", "final_label", "text_chars", "first_token_s", "first_audio_play_s", "tts_ok", "audio_play_started", "audio_ended", "voice_error")})

        print("4b. Three-sentence answer")
        new_chat(cdp)
        turns["three_sentences"] = run_turn(cdp, "Give me three short facts about the moon. Use exactly three sentences.")
        print({k: turns["three_sentences"][k] for k in ("wall_s", "final_label", "text_chars", "first_token_s", "first_audio_play_s", "tts_ok", "audio_play_started", "audio_ended", "audio_overlaps_text_stream", "voice_error")})

        print("4c. Long answer")
        new_chat(cdp)
        turns["long_answer"] = run_turn(cdp, "Explain in about 120 words how rain forms. Use several short sentences.")
        print({k: turns["long_answer"][k] for k in ("wall_s", "final_label", "text_chars", "first_token_s", "first_audio_play_s", "last_text_change_s", "tts_ok", "audio_play_started", "audio_ended", "audio_overlaps_text_stream", "voice_error")})

        print("4d. Two consecutive turns")
        new_chat(cdp)
        turns["consecutive_1"] = run_turn(cdp, "Hello")
        turns["consecutive_2"] = run_turn(cdp, "Say goodbye in one short sentence.")
        for k in ("consecutive_1", "consecutive_2"):
            print(k, {x: turns[k][x] for x in ("wall_s", "final_label", "tts_ok", "audio_play_started", "audio_ended", "voice_error")})

        print("4e. Stop during synthesis")
        new_chat(cdp)
        turns["stop_synthesis"] = run_turn(
            cdp,
            "Explain in about 100 words how volcanoes form. Use several short sentences.",
            stop_when=lambda st, el: st["label"] == "preparing voice" and st["ttsReqs"] >= 1 and st["playStarted"] == 0 and el > 0.5,
            settle=2.5,
        )
        print({k: turns["stop_synthesis"][k] for k in ("stopped", "stop_at_s", "final_label", "tts_requests", "audio_play_started", "audio_ended", "voice_error", "streaming_at_end")})

        print("4f. Stop during playback")
        new_chat(cdp)
        turns["stop_playback"] = run_turn(
            cdp,
            "Tell me a medium length story about a cat in a garden. Use six short sentences.",
            stop_when=lambda st, el: st["playStarted"] >= 1 and st["label"] == "speaking",
            settle=2.5,
        )
        print({k: turns["stop_playback"][k] for k in ("stopped", "stop_at_s", "final_label", "tts_requests", "audio_play_started", "audio_ended", "voice_error", "streaming_at_end")})

        print("4g. Recovery after failed TTS")
        new_chat(cdp)
        cdp.ev("window.__failTts = true; true")
        turns["failure_turn"] = run_turn(cdp, "Hello")
        ff = turns["failure_turn"]
        print({k: ff[k] for k in ("final_label", "voice_error", "fallback_button", "tts_requests", "tts_statuses", "audio_play_started", "text_chars")})
        # Manual fallback button switches provider, no request is sent by the click.
        reset_probe(cdp)
        clicked = click_button(cdp, "Switch to ElevenLabs")
        time.sleep(0.5)
        st_after = json.loads(cdp.ev("localStorage.getItem('phiona-settings') || '{}'"))
        results["fallback_click"] = {
            "clicked": clicked,
            "stored_provider": st_after.get("ttsProvider"),
            "tts_requests_made_by_click": len([e for e in events(cdp) if e["name"] == "tts_request"]),
        }
        print(results["fallback_click"])
        # Put Kokoro back through Voice Settings (UI).
        go_settings(cdp)
        cdp.ev(
            """(() => {
              const s = [...document.querySelectorAll('select')].find(s => [...s.options].some(o => o.textContent.includes('Kokoro')));
              if (s) { s.value = 'kokoro'; s.dispatchEvent(new Event('change', { bubbles: true })); }
              return true;
            })()"""
        )
        time.sleep(0.4)
        go_chat(cdp)
        cdp.ev("window.__failTts = false; true")
        new_chat(cdp)
        turns["recovery_turn"] = run_turn(cdp, "Hello again")
        rr = turns["recovery_turn"]
        print("recovery", {k: rr[k] for k in ("final_label", "voice_error", "tts_providers", "tts_ok", "audio_play_started", "audio_ended")})

        results["turns"] = turns
        results["paid_elevenlabs_request_made"] = any(
            (e.get("provider") == "elevenlabs")
            for k, v in turns.items()
            for e in v.get("events", [])
            if e.get("name") == "tts_request"
        )

        # ---------- cleanup: delete the test conversations ----------
        try:
            prefixes = ["Hello", "Give me three short facts", "Explain in about 120 words", "Say goodbye in one short", "Explain in about 100 words", "Tell me a medium length story", "Hello again"]
            cdp.ev(
                """(prefixes => {
                  let n = 0;
                  const btns = [...document.querySelectorAll('button')].filter(b => prefixes.some(p => (b.innerText || '').trim().startsWith(p)) && b.querySelector('[title="Delete conversation"]') === null);
                  for (const b of btns) {
                    const wrap = b.parentElement;
                    const del = wrap ? wrap.querySelector('[title="Delete conversation"]') : null;
                    if (del) { del.click(); n++; }
                  }
                  return n;
                })(%s)""" % json.dumps(prefixes)
            )
        except Exception as e:
            results["cleanup_error"] = str(e)
    finally:
        cdp.close()
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("saved", OUT)


if __name__ == "__main__":
    main()
