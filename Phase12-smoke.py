"""Phase 12 smoke test on the final rebuilt desktop binary."""
import importlib.util, json, time

spec = importlib.util.spec_from_file_location("dt", r"C:\Phiona\Phase12-desktop-test.py")
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)

t = dt.target()
cdp = dt.CDP(t["webSocketDebuggerUrl"])
try:
    dt.install_probe(cdp)
    cdp.ev("window.__failTts = false; true")
    print("tauri:", cdp.ev("!!window.__TAURI_INTERNALS__"))
    ok = dt.go_settings(cdp)
    dt.wait_until(cdp, "document.body.innerText.includes('Ready') && document.body.innerText.includes('Configured (backup ready)')", timeout=30)
    time.sleep(1)
    info = cdp.ev(
        r"""(() => {
          const text = document.body.innerText;
          const selects = [...document.querySelectorAll('select')];
          const prov = selects.find(s => [...s.options].some(o => o.textContent.includes('Kokoro')));
          const voice = selects.find(s => [...s.options].some(o => o.textContent.includes('Heart')));
          return {
            provider: prov ? prov.value : null,
            providers: prov ? [...prov.options].map(o => o.textContent.trim()) : [],
            voice: voice ? voice.value : null,
            voice_count: voice ? voice.options.length : 0,
            has_jessica: !!(voice && [...voice.options].some(o => o.textContent.includes('Jessica'))),
            has_speed: text.includes('Speech speed'),
            has_volume: text.includes('Speech volume'),
            has_test: text.includes('Test voice'),
            status_ready: text.includes('Ready'),
            el_ready: text.includes('Configured (backup ready)'),
            autospeak_desc: (text.match(/Auto-speak responses ([^\n]*)/) || [null, null])[1],
          };
        })()"""
    )
    print("settings:", info)
    print("chat ready:", dt.go_chat(cdp))
    dt.new_chat(cdp)
    r = dt.run_turn(cdp, "Hello")
    keep = {k: r[k] for k in ("wall_s", "final_label", "final_hint", "text_chars", "first_token_s", "first_audio_play_s", "tts_providers", "tts_ok", "audio_play_started", "audio_ended", "audio_rejected", "voice_error", "labels")}
    print("turn:", json.dumps(keep, indent=2))
    # cleanup the test conversation
    cdp.ev("""(() => {
      const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').trim().startsWith('Hello') && b.querySelector('[title="Delete conversation"]') === null);
      if (b && b.parentElement) { const d = b.parentElement.querySelector('[title="Delete conversation"]'); if (d) d.click(); }
      return true;
    })()""")
finally:
    cdp.close()
