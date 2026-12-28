import json, sys, time, urllib.request
sys.path.insert(0, r"C:\Phiona")
spec_src = open(r"C:\Phiona\Phase12-desktop-test.py").read()
ns = {}
exec(compile(spec_src, "dt", "exec"), ns)

cdp = ns["CDP"](ns["target"]()["webSocketDebuggerUrl"])
ns["install_probe"](cdp)
cdp.ev("window.__failTts = false; true")
ns["go_chat"](cdp)

out = {}
# Long response
ns["new_chat"](cdp)
r = ns["run_turn"](cdp, "Explain in about 120 words how rain forms. Use several short sentences.")
starts = r["audio_starts_s"]
ends = r["audio_end_s"]
gaps = [round(starts[i] - ends[i-1], 2) for i in range(1, min(len(starts), len(ends)))]
out["long"] = {
    "wall_s": r["wall_s"], "final_label": r["final_label"], "text_chars": r["text_chars"],
    "first_token_s": r["first_token_s"], "first_audio_s": r["first_audio_play_s"],
    "tts_requests": r["tts_requests"], "play_started": r["audio_play_started"],
    "ended": r["audio_ended"], "rejected": r["audio_rejected"],
    "gaps_s": gaps, "max_gap_s": max(gaps) if gaps else None,
    "last_text": r["last_text"][-120:], "voice_error": r["voice_error"],
}

# Stop during playback
ns["new_chat"](cdp)
r2 = ns["run_turn"](cdp, "Tell me a medium length story about a cat in a garden. Use six short sentences.",
                   stop_when=lambda st, el: st["playStarted"] >= 1 and st["label"] == "speaking", settle=2.5)
out["stop"] = {
    "stopped": r2["stopped"], "stop_at_s": r2["stop_at_s"], "final_label": r2["final_label"],
    "tts_requests": r2["tts_requests"], "play_started": r2["audio_play_started"],
    "ended": r2["audio_ended"], "voice_error": r2["voice_error"],
}
print(json.dumps(out, indent=2))
cdp.close()
