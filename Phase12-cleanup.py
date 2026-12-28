import importlib.util, json, time
spec = importlib.util.spec_from_file_location("dt", r"C:\Phiona\Phase12-desktop-test.py")
dt = importlib.util.module_from_spec(spec); spec.loader.exec_module(dt)
cdp = dt.CDP(dt.target()["webSocketDebuggerUrl"])
JS = """(() => {
  const out = [];
  for (const b of [...document.querySelectorAll('button')]) {
    const parts = (b.innerText || '').trim().split(String.fromCharCode(10));
    if (parts[0] !== 'New chat' || !parts[1] || !parts[1].endsWith('m ago')) continue;
    if (parseInt(parts[1], 10) > 40) continue;
    const row = b.parentElement;
    const d = row ? row.querySelector('[title="Delete conversation"]') : null;
    if (d) { d.click(); out.push(parts[1]); }
  }
  return out;
})()"""
try:
    print("deleting:", cdp.ev(JS))
    time.sleep(2)
    print("confirm:", cdp.ev("(() => { const b = [...document.querySelectorAll('button')].find(b => ['Delete','Remove','Confirm','Yes'].includes((b.innerText||'').trim())); if (b) { b.click(); return b.innerText.trim(); } return null; })()"))
    time.sleep(1)
    print("after:", json.dumps(cdp.ev("[...document.querySelectorAll('button')].map(b=>(b.innerText||'').trim().split(String.fromCharCode(10))).filter(p=>p[1] && p[1].endsWith('ago')).map(p=>p.join(' | '))"), ensure_ascii=False))
finally:
    cdp.close()
