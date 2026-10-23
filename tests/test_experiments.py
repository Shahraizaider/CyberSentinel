import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app as service
import experiments


class ExperimentRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = service.app.test_client()

    def test_catalogue_uses_checked_scores_and_separates_cv_from_validation(self):
        with patch.dict(service.state, bundle={'metadata': {'run_id': '20260929-171353'}}):
            response = self.client.get('/api/experiments')
        self.assertEqual(response.status_code, 200)
        body = response.json
        self.assertEqual(body['schema_version'], 1)
        records = {record['id']: record for record in body['experiments']}
        for report_id, record in records.items():
            report, _ = experiments.load_report(ROOT, report_id)
            self.assertTrue(record['matches_active_run'])
            self.assertEqual(record['status'], 'available')
            if record['kind'] == 'cv':
                self.assertEqual(record['best'], report['search']['best'])
                self.assertEqual(record['candidates'], report['search']['candidates'])
                self.assertEqual(record['fold_count'], 3)
                self.assertNotIn('models', record)
            else:
                self.assertEqual(record['models'], report['refitted_candidates'])
                self.assertEqual(record['validation_rows'], 5909)
                self.assertEqual(record['decision'], report['decision'])
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertNotIn('Access-Control-Allow-Origin', response.headers)
        self.assertNotIn('D:\\', response.get_data(as_text=True))

    def test_historical_records_remain_available_without_active_or_with_different_run(self):
        for bundle, expected in [(None, None), ({'metadata': {'run_id': 'new-run'}}, False)]:
            with patch.dict(service.state, bundle=bundle):
                data = self.client.get('/api/experiments').json
            self.assertEqual(len(data['experiments']), 3)
            self.assertTrue(all(item['status'] == 'available' for item in data['experiments']))
            self.assertTrue(all(item['matches_active_run'] is expected for item in data['experiments']))

    def test_one_unavailable_report_does_not_hide_other_results_or_expose_paths(self):
        original = experiments.load_report
        def load(root, report_id):
            if report_id == 'rf-cv':
                raise OSError('Sensitive local path should stay off the response')
            return original(root, report_id)
        with patch.object(experiments, 'load_report', side_effect=load):
            data = self.client.get('/api/experiments').json
            download = self.client.get('/api/experiments/rf-cv/report')
        self.assertEqual([item['status'] for item in data['experiments']], ['unavailable', 'available', 'available'])
        self.assertNotIn('Sensitive', json.dumps(data))
        self.assertNotIn('download_url', data['experiments'][0])
        self.assertEqual(download.status_code, 503)

    def test_changed_report_fails_checksum_and_all_missing_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'research/results'
            folder.mkdir(parents=True)
            (folder / experiments.REPORTS['rf-cv'][2]).write_text('{"search": {"best": 1}}')
            with self.assertRaises(ValueError):
                experiments.load_report(root, 'rf-cv')
        with patch.object(experiments, 'load_report', side_effect=FileNotFoundError):
            data = self.client.get('/api/experiments').json
        self.assertEqual(len(data['experiments']), 3)
        self.assertTrue(all(item['status'] == 'unavailable' for item in data['experiments']))

    def test_downloads_are_exact_allowlisted_files_and_no_arbitrary_file_is_served(self):
        for report_id in experiments.REPORTS:
            response = self.client.get(f'/api/experiments/{report_id}/report')
            _, payload = experiments.load_report(ROOT, report_id)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, payload)
            self.assertIn('attachment;', response.headers['Content-Disposition'])
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
        for path in ['/api/experiments/access.json/report', '/api/experiments/unknown/report',
                     '/api/experiments/..%2F.private%2Faccess.json/report']:
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_remote_catalogue_and_download_require_login(self):
        self.client.environ_base['cybersentinel.remote'] = True
        base = 'https://phone.trycloudflare.com'
        paths = ['/api/experiments', '/api/experiments/validation/report']
        for path in paths:
            self.assertEqual(self.client.get(path, base_url=base).status_code, 401)
        with self.client.session_transaction(base_url=base) as session:
            session['authenticated'] = True
        for path in paths:
            self.assertEqual(self.client.get(path, base_url=base).status_code, 200)

    def test_reads_do_not_train_or_change_artifacts_and_post_is_not_supported(self):
        paths = [ROOT / 'artifacts' / name for name in ('model.joblib', 'metrics.json', 'predictions.csv')]
        before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]
        with patch('engine.train', side_effect=AssertionError('Reads must not train')):
            self.assertEqual(self.client.get('/api/experiments').status_code, 200)
            self.assertEqual(self.client.get('/api/experiments/validation/report').status_code, 200)
        for path in ('/api/experiments', '/api/experiments/validation/report'):
            response = self.client.post(path, headers={'X-Session-Token': service.TOKEN})
            self.assertEqual(response.status_code, 405)
        self.assertEqual(before, [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths])


if __name__ == '__main__':
    unittest.main()
