import json, sys, time, urllib.request
sys.path.insert(0, r"C:\Phiona")
spec_src = open(r"C:\Phiona\Phase12-desktop-test.py").read()
ns = {}
exec(compile(spec_src, "dt", "exec"), ns)

cdp = ns["CDP"](ns["target"]()["webSocketDebuggerUrl"])
ns["install_probe"](cdp)
cdp.ev("window.__failTts = false; true")
ns["go_chat"](cdp)
ns["new_chat"](cdp)
r = ns["run_turn"](cdp, "Tell me three short facts about the moon. Use exactly three sentences.")
evs = r["events"]
for e in evs:
    if e["name"] in ("tts_request","tts_response","audio_play_started","audio_ended","audio_paused","audio_play_rejected","tts_fetch_error"):
        print(e["t"], e["name"], {k:v for k,v in e.items() if k not in ("t","name")})
print(json.dumps({k: r[k] for k in ("wall_s","final_label","text_chars","first_token_s","first_audio_play_s","tts_requests","audio_play_started","audio_ended","voice_error")}))
cdp.close()
