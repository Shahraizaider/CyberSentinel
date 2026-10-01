"""Double-click launcher with a background server and readiness check."""
import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

root = Path(__file__).resolve().parent
url = 'http://127.0.0.1:8765'


def ready():
    try:
        with urllib.request.urlopen(url+'/health',timeout=1) as response:
            data = json.load(response)
            return data.get('service') == 'CyberSentinel' and data.get('version') == 3
    except Exception:
        return False


if not ready():
    env = os.environ.copy()
    env.update(TEMP=str(root.parent/'temp'),TMP=str(root.parent/'temp'),OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
    with (root/'server.log').open('a',encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable,str(root/'app.py')],cwd=root,env=env,
                                   stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    for _ in range(60):
        if ready():
            break
        if process.poll() is not None:
            raise SystemExit('Server could not start. Read server.log for details.')
        time.sleep(.5)
    else:
        raise SystemExit('Server did not become ready. Read server.log for details.')
if '--phone' in sys.argv:
    import re
    with urllib.request.urlopen(url,timeout=5) as response:
        token = re.search(r'name="session-token" content="([^"]+)"',response.read().decode()).group(1)
    req = urllib.request.Request(url+'/api/access/start',data=b'',headers={'X-Session-Token':token},method='POST')
    with urllib.request.urlopen(req,timeout=10) as response:
        json.load(response)
    url += '/#phone'
if '--no-browser' not in sys.argv:
    webbrowser.open(url)
print('CyberSentinel is running at '+url)
