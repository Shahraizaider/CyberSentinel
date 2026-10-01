"""Explicitly started HTTPS demo tunnel; the origin stays bound to loopback."""
import atexit
import json
import re
import secrets
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_lock = threading.RLock()
_process = None
_generation = 0
_status = {'state':'off','url':None,'message':'Phone access is off.'}


def status():
    with _lock:
        return dict(_status)


def _watch(process):
    expired = False
    with (ROOT/'phone.log').open('a',encoding='utf-8') as log:
        for line in process.stdout:
            log.write(line); log.flush()
            with _lock:
                if process is not _process:
                    continue
                found = re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',line)
                if found:
                    _status['url'] = found.group(0)
                if 'Registered tunnel connection' in line:
                    _status.update(state='connected',message='HTTPS tunnel connected. Keep this laptop awake and online.')
                if 'Retrying connection' in line:
                    _status.update(state='reconnecting',message='Reconnecting to the phone link…')
                if 'Unauthorized: Tunnel not found' in line:
                    expired = True
                    _status.update(state='failed',url=None,message='The temporary phone link expired. Start phone access again for a new link.')
                    if not process.stdin.closed:
                        process.stdin.close()
        process.wait()
        with _lock:
            if process is _process:
                _status.update(state='failed',url=None,message=(
                    'The temporary phone link expired. Start phone access again for a new link.' if expired else
                    'Phone connection stopped. Start it again from this laptop.'))


def _launch(generation):
    global _process
    broker = None
    try:
        # The connector has a fixed 15-second provisioning timeout. Provision via
        # verified HTTPS with a longer timeout, then hand the response to its
        # documented quick-service interface once, on a random loopback port.
        cached = ROOT/'.private/pending-tunnel.json'
        if cached.exists():
            payload = cached.read_bytes()
            cached.unlink()
        else:
            req = urllib.request.Request('https://api.trycloudflare.com/tunnel',data=b'',
                                          headers={'User-Agent':'CyberSentinel','Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=60) as response:
                payload = response.read(1024*1024)
        data = json.loads(payload)
        if not data.get('success') or not re.fullmatch(r'[a-z0-9-]+\.trycloudflare\.com',data['result']['hostname']):
            raise ValueError('Phone-link provider returned an invalid response.')
        path = '/'+secrets.token_urlsafe(24)
        class Handoff(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.path != path+'/tunnel':
                    self.send_error(404);return
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(payload)))
                self.end_headers();self.wfile.write(payload)
            def log_message(self,*args):
                pass
        broker = HTTPServer(('127.0.0.1',0),Handoff)
        broker.timeout = 20
        def handoff_once():
            try:
                broker.handle_request()
            finally:
                broker.server_close()
        threading.Thread(target=handoff_once,daemon=True).start()
        binary = ROOT.parent/'runtime'/'cloudflared.exe'
        with _lock:
            if generation != _generation:
                return
            _process = subprocess.Popen([sys.executable,str(ROOT/'connector_guard.py'),str(binary),
                                         'tunnel','--no-autoupdate','--protocol','http2',
                                         '--quick-service',f'http://127.0.0.1:{broker.server_port}{path}',
                                         '--url','http://127.0.0.1:8766','--http-host-header','localhost'],
                                        cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                        text=True,encoding='utf-8',errors='replace',
                                        creationflags=subprocess.CREATE_NO_WINDOW)
            process = _process
        _watch(process)
    except Exception as exc:
        with _lock:
            if generation == _generation:
                _status.update(state='failed',url=None,message='Phone connection failed. Check your internet connection and try again.')
        with (ROOT/'phone.log').open('a',encoding='utf-8') as log:
            log.write(f'Provisioning failed: {type(exc).__name__}\n')
    finally:
        if broker:
            broker.server_close()


def start():
    global _generation
    with _lock:
        if _status['state'] in ('starting','connected','reconnecting'):
            return status()
        binary = ROOT.parent/'runtime'/'cloudflared.exe'
        if not binary.exists():
            raise ValueError('Phone connector is not installed yet.')
        _status.update(state='starting',url=None,message='Creating an HTTPS phone link…')
        _generation += 1
        threading.Thread(target=_launch,args=(_generation,),daemon=True).start()
        return status()


def stop():
    global _process, _generation
    with _lock:
        _generation += 1
        process,_process = _process,None
        _status.update(state='off',url=None,message='Phone access is off.')
        if process and process.poll() is None:
            process.stdin.close()
        return status()


atexit.register(stop)
