import importlib.util, json, time
spec = importlib.util.spec_from_file_location("dt", r"C:\Phiona\Phase12-desktop-test.py")
dt = importlib.util.module_from_spec(spec); spec.loader.exec_module(dt)
t = dt.target(); cdp = dt.CDP(t["webSocketDebuggerUrl"])
try:
    print("chat:", dt.go_chat(cdp))
    print("clicked:", cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('⌘K')); if (b) { b.click(); return b.innerText; } return false; })()"))
    time.sleep(1.5)
    print("model buttons:", cdp.ev("[...document.querySelectorAll('button')].map(b=>(b.innerText||'').trim()).filter(t=>/gemini|qwen3|hybrid/i.test(t)).slice(0,20)"))
    print("click gemini:", cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').trim() === 'gemini/gemini-2.5-flash-lite'); if (b) { b.click(); return true; } return false; })()"))
    time.sleep(2.5)
    print("footer:", json.dumps(cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => (b.innerText || '').includes('⌘K')); return b ? b.innerText : null; })()")))
    print("chat open:", cdp.ev("!!document.querySelector('textarea[placeholder=\"Message Phiona...\"]')"))
finally:
    cdp.close()
