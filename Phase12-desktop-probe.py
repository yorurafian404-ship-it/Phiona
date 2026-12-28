"""Phase 12: probe the running real Tauri desktop app via WebView2 CDP (port 9334)."""
import json, time, urllib.request
from websockets.sync.client import connect

CDP_PORT = 9334


def target():
    with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=5) as r:
        items = json.loads(r.read())
    return [x for x in items if x.get("type") == "page" and "tauri.localhost" in x.get("url", "")][0]


class CDP:
    def __init__(self, ws_url):
        self.ws = connect(ws_url, max_size=50_000_000, open_timeout=10)
        self.next_id = 0

    def send(self, method, params=None):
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
        raise TimeoutError(method)

    def ev(self, expr, await_promise=False):
        res = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": await_promise})
        if "exceptionDetails" in res:
            raise RuntimeError(json.dumps(res["exceptionDetails"])[:1500])
        return res.get("result", {}).get("value")


if __name__ == "__main__":
    t = target()
    print("target:", t["url"], t["title"])
    c = CDP(t["webSocketDebuggerUrl"])
    print("url:", c.ev("location.href"))
    print("tauri:", c.ev("!!window.__TAURI_INTERNALS__"))
    print("settings:", c.ev("localStorage.getItem('phiona-settings') || localStorage.getItem('openjarvis-settings')"))
    print("body:", (c.ev("document.body.innerText") or "")[:1200].replace("\n", " | "))
    print("buttons:", c.ev("Array.from(document.querySelectorAll('button')).slice(0,40).map(b=>b.getAttribute('title')||b.innerText.trim()).filter(Boolean)"))
    print("links:", c.ev("Array.from(document.querySelectorAll('a')).map(a=>a.innerText.trim()+' -> '+a.getAttribute('href'))"))
    print("inputs:", c.ev("Array.from(document.querySelectorAll('textarea,input,select')).slice(0,30).map(e=>e.tagName+':'+(e.placeholder||e.type||''))"))
