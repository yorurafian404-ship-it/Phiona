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
print(json.dumps({k: r[k] for k in ("wall_s","final_label","text_chars","first_token_s","first_audio_play_s","tts_requests","audio_play_started","audio_ended","audio_starts_s","audio_end_s","audio_durations","voice_error")}, indent=2))
cdp.close()
