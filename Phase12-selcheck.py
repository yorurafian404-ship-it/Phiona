import importlib.util
spec = importlib.util.spec_from_file_location("vt", r"C:\Phiona\Phase12-voice-intent-test.py")
vt = importlib.util.module_from_spec(spec); spec.loader.exec_module(vt)
cdp = vt.dt.CDP(vt.dt.target()["webSocketDebuggerUrl"])
try:
    print("qwen:", vt.select_model(cdp, "qwen3.5:0.8b"), flush=True)
    print("gemini:", vt.select_model(cdp, "gemini/gemini-2.5-flash-lite"), flush=True)
    print("autospeak:", vt.set_autospeak(cdp, True), flush=True)
finally:
    cdp.close()
