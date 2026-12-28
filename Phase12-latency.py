import time, urllib.request, sys, json
sys.path.insert(0, r'C:\Phiona\OpenJarvis-desktop-v1.0.2\src')
from openjarvis.server.auth_token import get_token
H = {'Authorization': 'Bearer ' + get_token(), 'Content-Type': 'application/json'}
BASE = 'http://127.0.0.1:8000'
for _ in range(90):
    try:
        with urllib.request.urlopen(BASE + '/health', timeout=2) as r:
            if r.status == 200:
                break
    except Exception:
        time.sleep(1)
for _ in range(60):
    with urllib.request.urlopen(urllib.request.Request(BASE + '/v1/phiona/voice/status', headers=H), timeout=30) as r:
        st = json.loads(r.read())
    if st['kokoro']['status'] == 'ready':
        print('kokoro ready', st['kokoro'].get('load_seconds'), st['kokoro'].get('warmup_seconds'))
        break
    time.sleep(1)
for path in ('/v1/system/stats', '/v1/system/activity?limit=20', '/v1/approvals/pending', '/v1/system/stats', '/v1/system/stats', '/v1/phiona/voice/status'):
    t0 = time.perf_counter()
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers=H), timeout=60) as r:
        r.read()
        print(path, round(time.perf_counter() - t0, 3), flush=True)
for text in ["Hello. I am Phiona. This is how I sound.", "Hello there, how are you today?", "The old lighthouse creaked softly as the wind howled outside the small window."]:
    req = urllib.request.Request(BASE + '/v1/phiona/voice/synthesize', data=json.dumps({'text': text, 'provider': 'kokoro', 'voice': 'af_heart'}).encode(), headers=H)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as r:
        d = r.read()
        print('tts', round(time.perf_counter() - t0, 2), 'synth', r.headers.get('x-phiona-synth-seconds'), 'audio', r.headers.get('x-phiona-audio-seconds'), flush=True)
