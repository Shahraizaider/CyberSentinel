import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app as service


class ReactRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = service.app.test_client()

    def test_built_page_uses_local_assets_and_current_security_headers(self):
        response = self.client.get('/react/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="root"', response.get_data(as_text=True))
        self.assertIn('/static/react/assets/', response.get_data(as_text=True))
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
        response.close()

    def test_remote_page_and_api_remain_behind_login(self):
        self.client.environ_base['cybersentinel.remote'] = True
        base = 'https://phone.trycloudflare.com'
        response = self.client.get('/react/', base_url=base)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers['Location'], '/login')
        self.assertEqual(self.client.get('/api/summary', base_url=base).status_code, 401)
        with self.client.session_transaction(base_url=base) as session:
            session['authenticated'] = True
        response = self.client.get('/react/', base_url=base)
        self.assertEqual(response.status_code, 200)
        response.close()

    def test_missing_build_returns_a_clear_error(self):
        with patch.object(service, 'ROOT', ROOT/'frontend/missing-build'):
            response = self.client.get('/react/')
        self.assertEqual(response.status_code, 503)
        self.assertIn('not been built', response.json['error'])


if __name__ == '__main__':
    unittest.main()
