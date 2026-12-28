import importlib.util, json, time
spec = importlib.util.spec_from_file_location("dt", r"C:\Phiona\Phase12-desktop-test.py")
dt = importlib.util.module_from_spec(spec); spec.loader.exec_module(dt)
cdp = dt.CDP(dt.target()["webSocketDebuggerUrl"])
try:
    print("open:", cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('\u2318K')); if (b) { b.click(); return b.innerText; } return null; })()"))
    time.sleep(1.5)
    print("click auto:", cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('Auto (Hybrid AI)')); if (b) { b.click(); return true; } return false; })()"))
    time.sleep(2)
    print("footer:", json.dumps(cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('\u2318K')); return b ? b.innerText.replace(/\s+/g, ' ').trim() : null; })()")))
    print("autospeak:", cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => /Auto-speak (on|off)/.test((b.innerText || '').trim())); return b ? b.innerText.trim() : null; })()"))
finally:
    cdp.close()
