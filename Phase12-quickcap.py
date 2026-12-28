import importlib.util, json, time
spec = importlib.util.spec_from_file_location("dt", r"C:\Phiona\Phase12-desktop-test.py")
dt = importlib.util.module_from_spec(spec); spec.loader.exec_module(dt)
t = dt.target(); cdp = dt.CDP(t["webSocketDebuggerUrl"])
try:
    dt.install_probe(cdp)
    print("settings_ok:", dt.go_settings(cdp))
    time.sleep(1.5)
    print("cap_row:", cdp.ev("(() => { const b = document.body.innerText; const i = b.indexOf('Voice capability'); return i < 0 ? null : b.slice(i, i + 160).replace(/\s+/g, ' '); })()"))
    print("chat:", dt.go_chat(cdp)); dt.new_chat(cdp)
    r = dt.run_turn(cdp, "Do you have voice configured?")
    print(json.dumps({k: r.get(k) for k in ("wall_s","final_label","text_chars","lastText","tts_requests","audio_play_started","audio_ended","voice_error")}, indent=1))
    print("alive:", bool(cdp.ev("1+1")))
finally:
    cdp.close()
