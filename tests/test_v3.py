import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import app as service
import engine
import scanner


class PartitionTests(unittest.TestCase):
    def test_day_overlap_removal_uses_numeric_values_and_model_features(self):
        def frame(start,count):
            return pd.DataFrame({'a':np.arange(start,start+count),'b':np.arange(start,start+count)*2,
                                 'c':np.arange(start,start+count)%11,'constant':1,
                                 'Label':['BENIGN']*int(count*.6)+['Attack']*(count-int(count*.6))})
        train=frame(0,300)
        validation=pd.concat([train.iloc[:5],frame(400,30)],ignore_index=True)
        validation[['a','b','c']]=validation[['a','b','c']].astype(float)
        validation['constant']=3  # Cannot disguise identical retained model inputs.
        test=pd.concat([train.iloc[:5],validation.iloc[5:10],frame(800,30)],ignore_index=True)
        x,y,indices,removed,_=engine.prepare_partitions(dict(train=train,validation=validation,test=test))
        self.assertNotIn('constant',x)
        sets=[set(pd.util.hash_pandas_object(x.iloc[i],index=False)) for i in indices]
        self.assertFalse(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
        self.assertEqual(removed,dict(train=0,validation=5,test=10))
        self.assertEqual([len(i) for i in indices],[300,30,30])


class ScannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle=joblib.load(ROOT/'artifacts/model.joblib')

    def setUp(self):
        self.frame=self.bundle['test_x'].head(30).copy()

    def test_predictions_match_existing_bundle_and_label_is_ignored(self):
        incoming=self.frame.copy();incoming['Label']='UNTRUSTED_LABEL';incoming['Destination IP']='1.2.3.4'
        incoming=incoming[incoming.columns[::-1]]
        incoming.columns=[' '+c.upper()+' ' for c in incoming.columns]
        frame,info=scanner.read_csv(incoming.to_csv(index=False).encode(),self.bundle['features'])
        rows,_,_=scanner.predict(self.bundle,frame)
        for new,old in zip(rows,self.bundle['records']):
            for key in ['prediction','random_forest','xgboost','status','isolation_flag','autoencoder_flag']:
                self.assertEqual(new[key],old[key],key)
            self.assertAlmostEqual(new['confidence'],old['confidence'],places=6)
            self.assertNotIn('actual',new)
        self.assertFalse(info['label_used'])
        self.assertEqual(len(info['ignored_columns']),2)

    def test_rejects_missing_duplicate_invalid_and_empty_data(self):
        invalids=[b'',b'one,two\n1,2',b'one, ONE\n1,2',b'a,b,c\n1,2,3,4']
        bad=self.frame.astype(object);bad.iloc[0,0]='not-a-number';invalids.append(bad.to_csv(index=False).encode())
        bad=self.frame.copy();bad.iloc[0,:]=np.nan;invalids.append(bad.to_csv(index=False).encode())
        for raw in invalids:
            with self.subTest(raw=raw[:30]),self.assertRaises(ValueError):scanner.read_csv(raw,self.bundle['features'])
        with patch.object(scanner,'MAX_ROWS',1),self.assertRaisesRegex(ValueError,'rows per file'):
            scanner.read_csv(self.frame.to_csv(index=False).encode(),self.bundle['features'])
        with patch.object(scanner,'MAX_BYTES',1),self.assertRaisesRegex(ValueError,'10 MB'):
            scanner.read_csv(b'ab',self.bundle['features'])

    def test_missing_and_nonfinite_values_use_training_imputer(self):
        self.frame.iloc[0,0]=np.nan;self.frame.iloc[1,0]=np.inf
        frame,info=scanner.read_csv(self.frame.to_csv(index=False).encode(),self.bundle['features'])
        self.assertGreaterEqual(info['imputed_cells'],2)
        stats=self.bundle['imputer'].statistics_.copy()
        records,_,_=scanner.predict(self.bundle,frame)
        self.assertEqual(len(records),30)
        np.testing.assert_array_equal(stats,self.bundle['imputer'].statistics_)

    def test_scanned_shap_is_additive_and_does_not_mutate_bundle(self):
        rows,_,_=scanner.predict(self.bundle,self.frame)
        original=self.bundle['records']
        result=scanner.explain_scan(self.bundle,self.frame,rows,0)
        self.assertAlmostEqual(result['base_value']+result['sum_contributions'],result['explained_output'],places=5)
        self.assertEqual(result['predicted_class'],rows[0]['prediction'])
        self.assertIs(self.bundle['records'],original)
        with self.assertRaises(ValueError):scanner.explain_scan(self.bundle,self.frame,rows,1000)


class ScanHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        service.load_model()

    def test_history_exports_pagination_and_stale_explanation(self):
        with tempfile.TemporaryDirectory(dir=ROOT.parent/'temp') as directory,patch.dict(service.app.config,SCAN_DIRECTORY=directory):
            c=service.app.test_client();b=service.state['bundle']
            self.assertEqual(c.post('/api/scans').status_code,403)
            raw=b['test_x'].head(30).to_csv(index=False).encode()
            response=c.post('/api/scans',data={'file':(io.BytesIO(raw),'scan.csv')},headers={'X-Session-Token':service.TOKEN})
            self.assertEqual(response.status_code,201,response.get_data(as_text=True))
            scan_id=response.json['summary']['id'];path='/api/scans/'+scan_id
            self.assertEqual(c.get('/api/scans').json['scans'][0]['rows'],30)
            self.assertEqual(len(c.get(path).json['records']),25)
            self.assertEqual(len(c.get(path+'?page=1').json['records']),5)
            self.assertEqual(c.get(path+'?q=SCAN-00001').json['total'],1)
            self.assertIn(b'prediction',c.get(path+'/export').data)
            self.assertNotIn(b'actual',c.get(path+'/export').data)
            self.assertEqual(c.get(path+'/explain/0').status_code,200)
            pdf=c.get(path+'/report');self.assertEqual(pdf.status_code,200)
            pages=PdfReader(io.BytesIO(pdf.data)).pages;text=' '.join(p.extract_text() for p in pages)
            self.assertIn('Flow scan report',text);self.assertIn('no accuracy or recall',text)
            (ROOT.parent/'temp/scan-report-preview.pdf').write_bytes(pdf.data)
            stored=Path(directory)/(scan_id+'.json');result=json.loads(stored.read_text());result['summary']['run_id']='old'
            stored.write_text(json.dumps(result))
            self.assertEqual(c.get(path+'/explain/0').status_code,409)
            self.assertEqual(c.get('/api/scans/not-a-real-id').status_code,404)
            self.assertIs(service.state['bundle'],b)

    def test_new_routes_cannot_bypass_remote_login(self):
        c=service.app.test_client();c.environ_base['cybersentinel.remote']=True
        for path in ['/api/scans','/api/scans/schema','/api/scans/example','/api/scans/abcd/export','/api/scans/abcd/report','/api/export/report','/api/evaluation']:
            self.assertEqual(c.get(path,base_url='https://phone.trycloudflare.com').status_code,401,path)

    def test_experiment_pdf_includes_negative_day_results(self):
        pdf=service.app.test_client().get('/api/export/report')
        self.assertEqual(pdf.status_code,200,pdf.data[:200])
        self.assertTrue(pdf.data.startswith(b'%PDF'))
        pages=PdfReader(io.BytesIO(pdf.data)).pages;text=' '.join(p.extract_text() for p in pages)
        self.assertGreaterEqual(len(pages),4)
        for expected in ['Independent-day stress test','SHAP','Experimental limits','Thursday','0.00%']:
            self.assertIn(expected,text)
        (ROOT.parent/'temp/experiment-report-preview.pdf').write_bytes(pdf.data)


class HostedTests(unittest.TestCase):
    def test_hosted_startup_gateway_auth_and_training_disabled(self):
        code='''import os,re
import app
from access import RemoteGateway
from werkzeug.test import Client
from werkzeug.wrappers import Response
c=app.app.test_client()
assert c.get('/api/status',base_url='https://cybersentinel.example').status_code==503
c=Client(RemoteGateway(app.app),Response)
base='https://cybersentinel.example'
assert c.get('/api/status',base_url=base).status_code==401
assert c.get('/health',base_url=base).json['version']==3
page=c.get('/login',base_url=base)
csrf=re.search('name="csrf" value="([^"]+)"',page.text).group(1)
assert c.post('/login',base_url=base,data={'csrf':csrf,'password':os.environ['CYBERSENTINEL_PASSWORD']}).status_code==302
assert c.get('/api/status',base_url=base).json['training_allowed'] is False
assert c.post('/api/train',base_url=base,headers={'X-Session-Token':app.TOKEN}).status_code==403
assert c.get('/api/access',base_url=base).status_code==403
assert c.get('/api/status',base_url='https://evil.example').status_code==400
print('Hosted gateway verified')'''
        with tempfile.TemporaryDirectory(dir=ROOT.parent/'temp') as directory:
            env=dict(os.environ,PYTHONPATH=str(ROOT),CYBERSENTINEL_HOSTED='1',CYBERSENTINEL_HOSTNAME='cybersentinel.example',
                     CYBERSENTINEL_PRIVATE_DIR=directory,CYBERSENTINEL_SECRET='test-secret-'*4,CYBERSENTINEL_PASSWORD='test-password-12345')
            result=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            env.pop('CYBERSENTINEL_SECRET')
            result=subprocess.run([sys.executable,'-c','import app'],env=env,capture_output=True,text=True,timeout=30)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('signing secret',result.stderr)


if __name__=='__main__':unittest.main()
