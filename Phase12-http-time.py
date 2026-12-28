import json, sys, time, urllib.request
sys.path.insert(0, r'C:\Phiona\OpenJarvis-desktop-v1.0.2\src')
from openjarvis.server.auth_token import get_token
PORT = sys.argv[1] if len(sys.argv) > 1 else '8004'
BASE = f'http://127.0.0.1:{PORT}'
H = {'Authorization': 'Bearer ' + get_token(), 'Content-Type': 'application/json'}
for _ in range(120):
    try:
        with urllib.request.urlopen(BASE + '/health', timeout=2) as r:
            if r.status == 200:
                break
    except Exception:
        time.sleep(1)
for _ in range(60):
    with urllib.request.urlopen(urllib.request.Request(BASE + '/v1/phiona/voice/status', headers=H), timeout=10) as r:
        st = json.loads(r.read())
    print('status', st['kokoro']['status'], 'load', st['kokoro'].get('load_seconds'), 'warmup', st['kokoro'].get('warmup_seconds'))
    if st['kokoro']['status'] == 'ready':
        break
    time.sleep(1)
for text in ["Hello. I am Phiona. This is how I sound.", "Hello there, how are you today?", "The old lighthouse creaked softly as the wind howled outside the small window.", "Hello. I am Phiona. This is how I sound."]:
    req = urllib.request.Request(BASE + '/v1/phiona/voice/synthesize', data=json.dumps({'text': text, 'provider': 'kokoro', 'voice': 'af_heart'}).encode(), headers=H)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as r:
        d = r.read()
        print(round(time.perf_counter() - t0, 2), r.headers.get('x-phiona-synth-seconds'), r.headers.get('x-phiona-audio-seconds'), len(d))
