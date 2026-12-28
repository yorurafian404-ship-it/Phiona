"""Phase 11 real-browser check: built Phiona UI + backend + real Kokoro TTS.

No mocks: the local Ollama model answers, and Kokoro synthesizes real WAV audio.
Uses Chrome DevTools Protocol on port 9333 (headless Chrome).
"""
import json
import sys
import time
from pathlib import Path

import httpx
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent / "OpenJarvis-desktop-v1.0.2"
sys.path.insert(0, str(ROOT / "src"))
from openjarvis.server.auth_token import get_token  # noqa: E402

CDP_PORT = 9333
APP = "http://127.0.0.1:8000"
MODEL = "qwen3.5:0.8b"


class CDP:
    def __init__(self, ws_url: str):
        self.ws = connect(ws_url, max_size=50_000_000, open_timeout=10)
        self.next_id = 0

    def send(self, method: str, params: dict | None = None):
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
        raise TimeoutError(f"CDP {method} timed out")

    def evaluate(self, expr: str, await_promise: bool = False):
        res = self.send(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": await_promise},
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS error: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def wait_until(cdp: CDP, js: str, timeout: float = 30.0, interval: float = 0.25):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = cdp.evaluate(js)
        except Exception:
            last = None
        if last:
            return last
        time.sleep(interval)
    return last


INIT = r"""
(function() {
  try {
    var settings = {
      theme: 'dark', apiUrl: '', fontSize: 'default', defaultModel: %(model)s,
      defaultAgent: '', temperature: 0.7, maxTokens: 512, speechEnabled: true,
      autoSpeak: true, continuousConversation: false, silenceMs: 3000,
      ttsProvider: 'kokoro', kokoroVoice: 'af_heart', ttsSpeed: 1.0, ttsVolume: 1.0,
      autoMode: false
    };
    localStorage.setItem('phiona-settings', JSON.stringify(settings));
    localStorage.setItem('openjarvis-optin-seen', 'true');
    localStorage.removeItem('phiona-conversations');
    localStorage.removeItem('openjarvis-conversations');
  } catch (e) {}
  var TOKEN = %(token)s;
  var BACKEND = %(app)s;
  window.__probe = { events: [] };
  function rec(name, extra) {
    var ev = { name: name, t: Math.round(performance.now()) };
    if (extra) { for (var k in extra) ev[k] = extra[k]; }
    window.__probe.events.push(ev);
  }
  window.__probeRec = rec;
  var origFetch = window.fetch;
  window.fetch = function(input, init) {
    var url = typeof input === 'string' ? input : (input instanceof Request ? input.url : String(input));
    var abs; try { abs = new URL(url, location.href).href; } catch (e) { abs = String(url); }
    var opts = init ? Object.assign({}, init) : {};
    if (abs.indexOf(location.origin) === 0 || abs.indexOf(BACKEND) === 0) {
      var headers = new Headers((init && init.headers) || (input instanceof Request ? input.headers : undefined));
      if (!headers.has('Authorization')) headers.set('Authorization', 'Bearer ' + TOKEN);
      opts.headers = headers;
    }
    if (abs.indexOf('/v1/phiona/voice/synthesize') >= 0) {
      var body = null; try { body = JSON.parse(opts.body); } catch (e) {}
      rec('tts_request', { provider: body && body.provider, voice: body && body.voice, chars: body && body.text && body.text.length });
      return origFetch.call(window, abs, opts).then(function(res) {
        rec('tts_response', { status: res.status, provider: res.headers.get('X-Phiona-TTS'), voice: res.headers.get('X-Phiona-Voice'), synth_s: res.headers.get('X-Phiona-Synth-Seconds'), audio_s: res.headers.get('X-Phiona-Audio-Seconds') });
        var ob = res.blob.bind(res);
        res.blob = function() { return ob().then(function(b) { rec('tts_blob', { bytes: b.size, type: b.type }); return b; }); };
        return res;
      }).catch(function(e) { rec('tts_fetch_error', { err: String(e) }); throw e; });
    }
    return origFetch.call(window, abs, opts);
  };
  var origPlay = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function() {
    var el = this;
    var p = origPlay.apply(this, arguments);
    if (el.tagName === 'AUDIO') {
      rec('audio_play_called', { volume: el.volume });
      if (!el.__probeHooked) {
        el.__probeHooked = true;
        el.addEventListener('ended', function() { rec('audio_ended', { duration: isFinite(el.duration) ? Math.round(el.duration * 100) / 100 : null }); });
        el.addEventListener('error', function() { rec('audio_error', { code: el.error ? el.error.code : null }); });
      }
      if (p && p.then) {
        p.then(function() { rec('audio_play_started', { duration: isFinite(el.duration) ? Math.round(el.duration * 100) / 100 : null }); })
         .catch(function(e) { rec('audio_play_rejected', { err: String(e) }); });
      }
    }
    return p;
  };
})();
""" % {"model": json.dumps(MODEL), "token": json.dumps(get_token()), "app": json.dumps(APP)}


def main() -> None:
    targets = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=5).json()
    pages = [t for t in targets if t.get("type") == "page"]
    page = pages[0] if pages else httpx.put(f"http://127.0.0.1:{CDP_PORT}/json/new?about:blank", timeout=5).json()
    cdp = CDP(page["webSocketDebuggerUrl"])
    out: dict = {}
    try:
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Page.addScriptToEvaluateOnNewDocument", {"source": INIT})
        cdp.send("Page.navigate", {"url": APP + "/"})
        ok = wait_until(
            cdp,
            """(() => {
              const ta = document.querySelector('textarea[placeholder="Message Phiona..."]');
              return !!ta && !ta.disabled;
            })()""",
            timeout=60,
        )
        out["chat_page_ready"] = bool(ok)
        if not ok:
            out["body_head"] = cdp.evaluate("document.body.innerText.slice(0, 600)")
            print(json.dumps(out, indent=2))
            return

        # ---------- Settings page ----------
        cdp.send("Page.navigate", {"url": APP + "/settings"})
        ok = wait_until(
            cdp,
            "document.body.innerText.includes('TTS provider') && document.body.innerText.includes('Kokoro model status')",
            timeout=30,
        )
        out["settings_page_ready"] = bool(ok)
        # Wait for the voice status fetch to settle (model ready, voices loaded).
        wait_until(
            cdp,
            """(() => {
              const selects = [...document.querySelectorAll('select')];
              const vs = selects.find(s => [...s.options].some(o => (o.textContent || '').includes('Heart')));
              const t = document.body.innerText;
              return t.includes('Ready') && t.includes('Configured (backup ready)') && !!vs && vs.options.length > 1;
            })()""",
            timeout=25,
        )
        out["settings_snapshot"] = cdp.evaluate(
            """(() => {
              const text = document.body.innerText;
              const rows = [...document.querySelectorAll('div')].filter(d => /TTS provider|Kokoro voice|Speech speed|Speech volume|Test voice|Kokoro model status|ElevenLabs backup status|Auto-speak responses|Continuous Conversation Mode/.test(d.innerText || '') && d.children.length < 8);
              const selects = [...document.querySelectorAll('select')].map(s => ({ value: s.value, options: [...s.options].map(o => o.textContent.trim()) }));
              const ranges = [...document.querySelectorAll('input[type=range]')].map(r => r.value);
              const statusRow = rows.find(d => (d.innerText || '').includes('Kokoro model status'));
              return {
                has_provider: text.includes('TTS provider'),
                has_voice: text.includes('Kokoro voice'),
                has_speed: text.includes('Speech speed'),
                has_volume: text.includes('Speech volume'),
                has_test: text.includes('Test voice'),
                has_model_status: text.includes('Kokoro model status'),
                has_el_status: text.includes('ElevenLabs backup status'),
                has_autospeak: text.includes('Auto-speak responses'),
                has_continuous: text.includes('Continuous Conversation Mode'),
                status_text: statusRow ? statusRow.innerText.replace(/\\s+/g, ' ').slice(0, 220) : null,
                tts_provider_select: selects.find(s => s.options.some(o => o.includes('Kokoro (local'))) || null,
                kokoro_voice_select: selects.find(s => s.options.some(o => o.includes('Heart'))) || null,
                ranges,
                el_configured_text: (text.match(/ElevenLabs backup status[\\s\\S]{0,160}/) || [null])[0],
              };
            })()"""
        )

        # ---------- Test voice button ----------
        cdp.evaluate("window.__probe.events = []; true")
        cdp.evaluate(
            """(() => {
              const btn = [...document.querySelectorAll('button')].find(b => (b.textContent || '').trim() === 'Test voice');
              if (btn) { btn.click(); return true; }
              return false;
            })()"""
        )
        wait_until(
            cdp,
            "window.__probe.events.some(e => e.name === 'audio_ended' || e.name === 'audio_play_rejected' || e.name === 'tts_fetch_error') || document.body.innerText.includes('Speech synthesis failed')",
            timeout=30,
        )
        out["test_voice_events"] = cdp.evaluate("window.__probe.events")
        out["test_voice_error_text"] = cdp.evaluate(
            "(document.body.innerText.match(/Speech synthesis failed[^\\n]*|Voice unavailable[^\\n]*/) || [null])[0]"
        )

        # ---------- Real chat turn with auto-speak ----------
        cdp.send("Page.navigate", {"url": APP + "/"})
        ok = wait_until(
            cdp,
            """(() => {
              const ta = document.querySelector('textarea[placeholder="Message Phiona..."]');
              const footer = [...document.querySelectorAll('span')].some(s => (s.textContent || '').trim() === 'Ollama · qwen3.5:0.8b');
              return !!ta && !ta.disabled && footer;
            })()""",
            timeout=60,
        )
        out["chat_ready_for_send"] = bool(ok)
        time.sleep(1.0)
        cdp.evaluate("window.__probe.events = []; true")
        t_submit = time.time()
        cdp.evaluate(
            """(() => {
              const ta = document.querySelector('textarea[placeholder="Message Phiona..."]');
              const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
              setter.call(ta, 'Hello');
              ta.dispatchEvent(new Event('input', { bubbles: true }));
              return true;
            })()"""
        )
        time.sleep(0.2)
        cdp.evaluate(
            """(() => {
              const btn = document.querySelector('[title="Send message"]');
              if (btn && !btn.disabled) { btn.click(); return true; }
              return false;
            })()"""
        )

        deadline = time.time() + 150
        speaking_seen = False
        final_state = None
        while time.time() < deadline:
            state = cdp.evaluate(
                """(() => {
                  const bubbles = [...document.querySelectorAll('.prose')];
                  const last = bubbles.length ? bubbles[bubbles.length - 1] : null;
                  const text = last ? last.innerText : '';
                  const body = document.body.innerText;
                  const stopBtn = !!document.querySelector('[title="Stop generating"]');
                  const ev = window.__probe.events;
                  const ttsReqs = ev.filter(e => e.name === 'tts_request').length;
                  const ttsRes = ev.filter(e => e.name === 'tts_response').length;
                  const ended = ev.filter(e => e.name === 'audio_ended').length;
                  const speaking = body.includes('Speaking');
                  return {
                    len: text.length, text: text, stopBtn: stopBtn, speaking: speaking,
                    ttsReqs: ttsReqs, ttsRes: ttsRes, ended: ended,
                    voiceError: (body.match(/Voice unavailable:[^\\n]*/) || [null])[0],
                  };
                })()"""
            )
            if state["speaking"]:
                speaking_seen = True
            final_state = state
            if state.get("voiceError"):
                break
            if (
                not state["stopBtn"]
                and not state["speaking"]
                and state["len"] > 0
                and (state["ttsReqs"] > 0 or 'No AI model' in (state.get("text") or ''))
                and state["ttsRes"] >= state["ttsReqs"]
                and state["ended"] >= state["ttsRes"]
                and (state["ended"] > 0 or 'No AI model' in (state.get("text") or ''))
            ):
                break
            time.sleep(0.5)

        # small settle for the last timings
        time.sleep(0.5)
        events = cdp.evaluate("window.__probe.events")
        out["chat_turn"] = {
            "wall_total_s": round(time.time() - t_submit, 2),
            "speaking_seen": speaking_seen,
            "final_state": final_state,
            "voice_error": final_state.get("voiceError") if final_state else None,
            "events": events,
            "timings": cdp.evaluate("(() => { try { return JSON.parse(localStorage.getItem('phiona-settings') || '{}'); } catch(e) { return null; } })()"),
        }
    finally:
        cdp.close()
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
