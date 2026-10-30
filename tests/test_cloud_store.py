import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import app as service
from access import hosted_csrf_token
from cloud_store import PrivateBlobStore
from werkzeug.exceptions import NotFound, ServiceUnavailable


class BlobNotFoundError(Exception):
    pass


class FakeBlob:
    BlobNotFoundError = BlobNotFoundError

    def __init__(self):
        self.objects = {}
        self.calls = []
        self.fail_prefix = None

    def put_blob(self, path, data, **options):
        self.calls.append(('put', path, options))
        if self.fail_prefix and self.fail_prefix in path:
            raise RuntimeError('provider detail with secret')
        if path in self.objects and not options.get('allow_overwrite'):
            raise RuntimeError('collision')
        self.objects[path] = (bytes(data), datetime.now(timezone.utc) + timedelta(microseconds=len(self.calls)))

    def get_blob(self, path, **options):
        self.calls.append(('get', path, options))
        if path not in self.objects:
            raise BlobNotFoundError()
        return SimpleNamespace(body=self.objects[path][0])

    def query_blobs(self, *, prefix, page_size):
        return iter(SimpleNamespace(pathname=path, uploaded_at=item[1])
                    for path, item in self.objects.items() if path.startswith(prefix))

    def delete_blob(self, path):
        self.objects.pop(path, None)


class CloudStoreTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeBlob()
        self.first = PrivateBlobStore(self.client)
        self.second = PrivateBlobStore(self.client)

    def test_scan_inputs_and_predictions_survive_a_different_worker(self):
        result = {'summary': {'id': 'a'*32, 'rows': 1}, 'records': [{'index': 0}]}
        self.first.save_scan('a'*32, result, 'a,b\n1,2\n')
        saved = self.second.read_scan('a'*32)
        self.assertEqual(saved['csv'], 'a,b\n1,2\n')
        self.assertEqual(saved['records'], result['records'])
        self.assertEqual(self.second.list_scans(), [result['summary']])
        self.assertTrue(all(options['access']=='private' for kind, path, options in self.client.calls))

    def test_incomplete_save_is_not_published_in_history(self):
        self.client.fail_prefix = '/scans/'
        with self.assertRaises(ServiceUnavailable) as error:
            self.first.save_scan('b'*32, {'summary':{},'records':[]}, '')
        self.assertNotIn('secret', str(error.exception))
        self.assertEqual(self.second.list_scans(), [])
        self.client.fail_prefix = '/history/'
        with self.assertRaises(ServiceUnavailable):
            self.first.save_scan('c'*32, {'summary':{},'records':[]}, '')
        self.assertEqual(self.second.list_scans(), [])

    def test_review_changes_preserve_other_alerts_and_runs(self):
        self.first.set_review('run1','FLOW-1',True)
        self.second.set_review('run1','FLOW-2',True)
        self.second.set_review('run2','FLOW-1',True)
        self.first.set_review('run1','FLOW-1',False)
        self.assertEqual(self.second.reviewed('run1'),['FLOW-2'])
        self.assertEqual(self.first.reviewed('run2'),['FLOW-1'])

    def test_missing_id_and_traversal_do_not_fetch_another_object(self):
        with self.assertRaises(NotFound):
            self.first.read_scan('a'*32)
        count = len(self.client.calls)
        for value in ('../access','a/b','',None):
            with self.assertRaises(ValueError):
                self.first.read_scan(value)
        self.assertEqual(len(self.client.calls),count)

    def test_history_is_newest_thirty_and_does_not_read_inputs(self):
        for index in range(32):
            scan_id = f'{index:032x}'
            self.first.save_scan(scan_id,{'summary':{'id':scan_id},'records':[]},'private input')
        self.client.calls.clear()
        history = self.second.list_scans()
        self.assertEqual(len(history),30)
        self.assertEqual(history[0]['id'],f'{31:032x}')
        self.assertTrue(all('/history/' in path for _,path,_ in self.client.calls))

    def test_hosted_tokens_share_a_key_but_rotate_with_it(self):
        self.assertEqual(hosted_csrf_token('a'*32),hosted_csrf_token('a'*32))
        self.assertNotEqual(hosted_csrf_token('a'*32),hosted_csrf_token('b'*32))
        with self.assertRaises(RuntimeError):
            hosted_csrf_token('short')


class CloudRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service.load_model()

    def test_upload_reopen_explain_and_exports_without_local_scan_files(self):
        sdk = FakeBlob()
        with tempfile.TemporaryDirectory() as temp, patch.dict(service.app.config,
                CLOUD_STORE=PrivateBlobStore(sdk),SCAN_DIRECTORY=temp,SCAN_MAX_BYTES=4*1024*1024):
            client = service.app.test_client()
            raw = service.state['bundle']['test_x'].head(12).to_csv(index=False).encode()
            response = client.post('/api/scans', data={'file':(io.BytesIO(raw),'example.csv')},
                                   headers={'X-Session-Token':service.TOKEN})
            self.assertEqual(response.status_code,201,response.data)
            scan_id = response.json['summary']['id']
            service.app.config['CLOUD_STORE'] = PrivateBlobStore(sdk)
            path = '/api/scans/'+scan_id
            self.assertEqual(client.get('/api/scans').json['scans'][0]['id'],scan_id)
            detail = client.get(path)
            self.assertEqual(detail.status_code,200)
            self.assertNotIn('csv',detail.json)
            self.assertEqual(len(detail.json['records']),12)
            explanation = client.get(path+'/explain/0')
            self.assertEqual(explanation.status_code,200,explanation.data)
            self.assertEqual(explanation.json['scan_id'],scan_id)
            self.assertIn(b'prediction',client.get(path+'/export').data)
            self.assertTrue(client.get(path+'/report').data.startswith(b'%PDF'))
            self.assertEqual(list(Path(temp).iterdir()),[])

    def test_remote_guard_and_limit_still_apply_to_cloud_storage(self):
        sdk = FakeBlob()
        with patch.dict(service.app.config,CLOUD_STORE=PrivateBlobStore(sdk),SCAN_MAX_BYTES=10):
            remote = service.app.test_client()
            remote.environ_base['cybersentinel.remote'] = True
            self.assertEqual(remote.get('/api/scans',base_url='https://test.trycloudflare.com').status_code,401)
            client = service.app.test_client()
            self.assertEqual(client.get('/api/session').json['scan_max_bytes'],10)
            response = client.post('/api/scans',data={'file':(io.BytesIO(b'X'*11),'big.csv')},
                                   headers={'X-Session-Token':service.TOKEN})
            self.assertEqual(response.status_code,413)
            self.assertEqual(sdk.objects,{})


if __name__ == '__main__':
    unittest.main()
