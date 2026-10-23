import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app as service


class ScanExplanationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service.load_model()
        cls.bundle = service.state['bundle']

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        config = patch.dict(service.app.config, SCAN_DIRECTORY=self.directory.name)
        config.start(); self.addCleanup(config.stop)
        state = patch.dict(service.state, bundle=self.bundle)
        state.start(); self.addCleanup(state.stop)
        self.client = service.app.test_client()
        raw = self.bundle['test_x'].head(2).to_csv(index=False).encode()
        response = self.client.post('/api/scans', data={'file': (io.BytesIO(raw), 'recorded-test.csv')},
                                    headers={'X-Session-Token': service.TOKEN})
        self.assertEqual(response.status_code, 201)
        self.summary = response.json['summary']
        self.path = '/api/scans/' + self.summary['id']

    def test_explanation_identifies_the_exact_saved_scan_record_and_model(self):
        row = self.client.get(self.path).json['records'][1]
        response = self.client.get(self.path + '/explain/1')
        self.assertEqual(response.status_code, 200)
        result = response.json
        self.assertEqual(result['scan_id'], self.summary['id'])
        self.assertEqual(result['record_id'], row['id'])
        self.assertEqual(result['record_index'], row['index'])
        self.assertEqual(result['run_id'], self.summary['run_id'])
        self.assertEqual(result['model'], self.summary['classifier'])
        self.assertEqual(result['predicted_class'], row['prediction'])
        self.assertEqual(result['output_unit'], 'raw model score')
        self.assertAlmostEqual(result['base_value'] + result['sum_contributions'], result['explained_output'], places=5)
        self.assertAlmostEqual(sum(term['value'] for term in result['terms']) + result['other_contribution'], result['sum_contributions'], places=5)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')

    def test_old_or_unloaded_model_never_calculates_an_explanation(self):
        with patch('scanner.explain_scan') as explain:
            with patch.dict(service.state, bundle=None):
                self.assertEqual(self.client.get(self.path + '/explain/0').status_code, 409)
            path = Path(self.directory.name) / (self.summary['id'] + '.json')
            stored = json.loads(path.read_text())
            stored['summary']['run_id'] = 'old-run'
            path.write_text(json.dumps(stored))
            self.assertEqual(self.client.get(self.path + '/explain/0').status_code, 409)
            explain.assert_not_called()

    def test_missing_record_and_remote_auth_remain_enforced(self):
        self.assertEqual(self.client.get(self.path + '/explain/999').status_code, 400)
        self.client.environ_base['cybersentinel.remote'] = True
        with patch('scanner.explain_scan') as explain:
            response = self.client.get(self.path + '/explain/0', base_url='https://phone.trycloudflare.com')
            self.assertEqual(response.status_code, 401)
            explain.assert_not_called()


if __name__ == '__main__':
    unittest.main()
