import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import app as service


class RemoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service.load_model()
        cls.private=json.loads((ROOT/'.private/access.json').read_text())

    def setUp(self):
        self.directory=tempfile.TemporaryDirectory(dir=ROOT.parent/'temp')
        self.previous_db=service.app.config['REVIEW_DATABASE']
        service.app.config['REVIEW_DATABASE']=str(Path(self.directory.name)/'test.sqlite3')
        self.client=service.app.test_client()
        self.client.environ_base['cybersentinel.remote']=True
        self.base='https://phone.trycloudflare.com'

    def tearDown(self):
        service.app.config['REVIEW_DATABASE']=self.previous_db
        self.directory.cleanup()

    def login(self,client=None):
        client=client or self.client
        page=client.get('/login',base_url=self.base)
        csrf=re.search(r'name="csrf" value="([^"]+)"',page.get_data(as_text=True)).group(1)
        return client.post('/login',base_url=self.base,data={'csrf':csrf,'password':self.private['password']})

    def test_remote_requires_login_even_with_spoofed_local_headers(self):
        for route in ['/api/status','/api/summary','/api/flows','/api/export/metrics','/api/dataset','/api/reviews','/api/access']:
            response=self.client.get(route,base_url=self.base,headers={'X-Forwarded-For':'127.0.0.1','X-Forwarded-Host':'localhost'})
            self.assertEqual(response.status_code,401,route)
        self.assertEqual(self.client.get('/',base_url=self.base).status_code,302)
        self.assertEqual(self.client.post('/api/train',base_url=self.base,headers={'X-Session-Token':service.TOKEN}).status_code,401)

    def test_login_csrf_password_and_cookie_flags(self):
        self.assertEqual(self.client.post('/login',base_url=self.base,data={'password':self.private['password']}).status_code,403)
        response=self.login()
        self.assertEqual(response.status_code,302)
        cookie=response.headers['Set-Cookie']
        for flag in ['Secure','HttpOnly','SameSite=Lax']:
            self.assertIn(flag,cookie)
        self.assertEqual(self.client.get('/api/summary',base_url=self.base).status_code,200)
        self.assertEqual(self.client.get('/api/access',base_url=self.base).status_code,403)
        self.assertEqual(self.client.get('/api/access/qr',base_url=self.base).status_code,403)
        self.assertEqual(self.client.post('/api/access/start',base_url=self.base,headers={'X-Session-Token':service.TOKEN}).status_code,403)
        self.assertEqual(self.client.post('/api/train',base_url=self.base).status_code,403)
        self.client.post('/api/logout',base_url=self.base,headers={'X-Session-Token':service.TOKEN})
        self.assertEqual(self.client.get('/api/summary',base_url=self.base).status_code,401)

    def test_reviews_sync_between_clients_and_reject_old_run(self):
        self.login()
        local=service.app.test_client()
        bundle=service.state['bundle']
        run=bundle['metadata']['run_id']
        flow=next(r['id'] for r in bundle['records'] if r['status']!='Benign')
        payload={'run_id':run,'id':flow,'reviewed':True}
        response=local.post('/api/reviews',json=payload,headers={'X-Session-Token':service.TOKEN})
        self.assertEqual(response.status_code,200)
        self.assertIn(flow,self.client.get('/api/reviews',base_url=self.base).json['reviewed'])
        payload['reviewed']=False
        response=self.client.post('/api/reviews',base_url=self.base,json=payload,headers={'X-Session-Token':service.TOKEN})
        self.assertEqual(response.status_code,200)
        self.assertNotIn(flow,local.get('/api/reviews').json['reviewed'])
        payload['run_id']='stale-run'
        self.assertEqual(local.post('/api/reviews',json=payload,headers={'X-Session-Token':service.TOKEN}).status_code,409)


if __name__=='__main__':
    unittest.main()
