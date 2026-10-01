"""Verify the running local service and actual authenticated public HTTPS route."""
import http.client
import http.cookies
import io
import json
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlencode,urlsplit
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
info=json.load(urllib.request.urlopen('http://127.0.0.1:8765/api/access',timeout=5))
assert info['state']=='connected'
base=info['url'];conn=http.client.HTTPSConnection(urlsplit(base).hostname,timeout=45)
cookies=http.cookies.SimpleCookie();started=time.time()


def request(path,method='GET',body=None,extra=None):
    headers={'User-Agent':'CyberSentinel-v3-check'}
    if cookies:headers['Cookie']='; '.join(f'{k}={v.value}' for k,v in cookies.items())
    headers.update(extra or {});conn.request(method,path,body,headers)
    response=conn.getresponse();data=response.read()
    for k,v in response.getheaders():
        if k.lower()=='set-cookie':cookies.load(v)
    return response.status,data


def get(path):
    status,data=request(path);assert status==200,(path,status);return json.loads(data)


assert request('/api/scans')[0]==401
assert request('/api/export/report')[0]==401
status,page=request('/login');assert status==200
csrf=re.search('name="csrf" value="([^"]+)"',page.decode()).group(1)
assert request('/login','POST',urlencode({'csrf':csrf,'password':info['password']}),{'Content-Type':'application/x-www-form-urlencoded'})[0]==302
status,page=request('/');assert status==200 and b'/static/scanner.js' in page
token=re.search('name="session-token" content="([^"]+)"',page.decode()).group(1)
print('Public HTTPS login and v3 dashboard passed',flush=True)
assert get('/health')['version']==3
assert get('/api/status')['run_id']=='20260929-171353'
status,example=request('/api/scans/example');assert status==200
boundary='CyberSentinelVerificationBoundary'
body=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="Recorded example.csv"\r\nContent-Type: text/csv\r\n\r\n'.encode()+example+f'\r\n--{boundary}--\r\n'.encode())
history=get('/api/scans')['scans']
saved=next((s for s in history if s['filename']=='Recorded example.csv' and s['run_id']=='20260929-171353'),None)
if saved:scan_id=saved['id']
else:
    status,data=request('/api/scans','POST',body,{'Content-Type':'multipart/form-data; boundary='+boundary,'X-Session-Token':token})
    assert status==201,(status,data);scan_id=json.loads(data)['summary']['id']
scan=get('/api/scans/'+scan_id);assert scan['summary']['rows']==12
assert all('actual' not in r for r in scan['records'])
ex=get('/api/scans/'+scan_id+'/explain/0')
assert abs(ex['base_value']+ex['sum_contributions']-ex['explained_output'])<1e-5
print('Public CSV scan, history and SHAP passed',flush=True)
for path,expected in [('/api/scans/'+scan_id+'/report','CSV scan report'),('/api/export/report','Independent-day stress test')]:
    status,pdf=request(path);assert status==200 and pdf.startswith(b'%PDF'),(path,status)
    text=' '.join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert expected in text
assert request('/api/scans/'+scan_id+'/export')[0]==200
evaluation=get('/api/evaluation');assert evaluation['test_rows']==57101
assert evaluation['models']['Selected alerts']['tp']==0
assert request('/api/access')[0]==403
assert request('/api/logout','POST',b'',{'X-Session-Token':token})[0]==200
assert request('/api/scans')[0]==401
conn.close()
result={'status':'PASS','version':3,'url':base,'scan_id':scan_id,'model_run':'20260929-171353',
        'seconds':round(time.time()-started,1),'checks':['public route auth','HTTPS login','v3 dashboard','preserved model',
        'CSV upload','scan history','scan SHAP additivity','scan PDF','experiment PDF','CSV export','day evaluation','private controls denied','logout']}
(ROOT/'artifacts/v3-phone-verification.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
