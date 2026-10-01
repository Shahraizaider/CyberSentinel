import subprocess
import sys
import unittest
import io
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import phone


class ConnectorLifecycleTests(unittest.TestCase):
    def test_expired_tunnel_stops_instead_of_retrying_forever(self):
        fake=SimpleNamespace(stdout=io.StringIO('ERR Unauthorized: Tunnel not found\nINF Retrying connection\n'),
                             stdin=io.StringIO(),wait=lambda:0)
        state={'state':'connected','url':'https://expired.trycloudflare.com'}
        with tempfile.TemporaryDirectory(dir=ROOT.parent/'temp') as directory:
            with patch.object(phone,'ROOT',Path(directory)),patch.object(phone,'_process',fake),patch.object(phone,'_status',state):
                phone._watch(fake)
        self.assertTrue(fake.stdin.closed)
        self.assertEqual(state['state'],'failed')
        self.assertIsNone(state['url'])
        self.assertIn('expired',state['message'])

    def test_connector_stops_when_owner_pipe_closes(self):
        guard=subprocess.Popen([sys.executable,str(ROOT/'connector_guard.py'),sys.executable,'-u','-c',
                                "import time;print('ready',flush=True);time.sleep(30)"],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.assertEqual(guard.stdout.readline().strip(),b'ready')
            guard.stdin.close()
            self.assertIsNotNone(guard.wait(timeout=5))
        finally:
            if guard.poll() is None:
                guard.terminate();guard.wait(timeout=5)
            guard.stdout.close();guard.stderr.close()


if __name__=='__main__':
    unittest.main()
