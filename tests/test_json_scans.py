import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app as service
import scanner


class JsonScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service.load_model(); cls.bundle = service.state['bundle']

    def test_csv_and_json_have_same_order_values_and_predictions(self):
        frame = self.bundle['test_x'].head(12).copy()
        frame['Label'] = 'ignored'
        frame.columns = [' '+c.upper()+' ' for c in frame.columns]
        csv, _ = scanner.read_upload(frame.to_csv(index=False).encode(), 'test.csv', self.bundle['features'])
        js, info = scanner.read_upload(frame.to_json(orient='records', double_precision=15).encode(), 'test.JSON', self.bundle['features'])
        pd.testing.assert_frame_equal(csv, js, check_dtype=False, atol=1e-8)
        self.assertEqual(scanner.predict(self.bundle, csv), scanner.predict(self.bundle, js))
        self.assertEqual(info['input_format'], 'json'); self.assertFalse(info['label_used'])

    def test_malformed_nested_duplicate_partial_and_oversized_json(self):
        invalid = [b'[]', b'{}', b'null', b'[1]', b'[{"a":1," A ":2}]', b'[{"a":{}}]', b'[{"a":true}]',
                   b'[{"a":NaN}]', b'[{"a":1e400}]', b'[{"a":1},{}]', b'[{"a":"bad"}]', b'[{"a":null}]']
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError): scanner.read_json(raw, ['a'])
        with patch.object(scanner, 'MAX_ROWS', 1), self.assertRaises(ValueError): scanner.read_json(b'[{"a":1},{"a":2}]', ['a'])
        with patch.object(scanner, 'MAX_BYTES', 2), self.assertRaises(ValueError): scanner.read_json(b'[{"a":1}]', ['a'])

    def test_json_upload_history_exports_shap_and_example(self):
        c = service.app.test_client()
        with tempfile.TemporaryDirectory(dir=ROOT.parent/'temp') as folder, patch.dict(service.app.config, SCAN_DIRECTORY=folder):
            example = c.get('/api/scans/example?format=json')
            self.assertEqual(example.mimetype, 'application/json'); self.assertEqual(len(example.json), 12)
            response = c.post('/api/scans', data={'file': (io.BytesIO(example.data), 'flows.json')}, headers={'X-Session-Token': service.TOKEN})
            self.assertEqual(response.status_code, 201, response.text)
            summary = response.json['summary']; self.assertEqual(summary['input_format'], 'json')
            path = '/api/scans/'+summary['id']
            self.assertEqual(c.get(path).json['total'], 12)
            self.assertEqual(c.get(path+'/explain/0').status_code, 200)
            self.assertEqual(c.get(path+'/export').mimetype, 'text/csv')
            self.assertEqual(c.get(path+'/report').mimetype, 'application/pdf')


if __name__ == '__main__': unittest.main()
