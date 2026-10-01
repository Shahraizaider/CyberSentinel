import http.client,http.cookies,json,re,time,urllib.request
from urllib.parse import urlsplit,urlencode
from pathlib import Path
local='http://127.0.0.1:8765'
info=json.load(urllib.request.urlopen(local+'/api/access',timeout=5));base=info['url']
assert info['state']=='connected'
conn=http.client.HTTPSConnection(urlsplit(base).hostname,timeout=45)
cookies=http.cookies.SimpleCookie();start=time.time()
def request(path,method='GET',body=None,extra=None):
    headers={'User-Agent':'CyberSentinel-verification'}
    if cookies:headers['Cookie']='; '.join(f'{k}={v.value}' for k,v in cookies.items())
    headers.update(extra or {})
    conn.request(method,path,body,headers)
    response=conn.getresponse();data=response.read()
    for key,value in response.getheaders():
        if key.lower()=='set-cookie': cookies.load(value)
    return response.status,data
status,_=request('/api/status');assert status==401,status
print('Unauthenticated public API blocked',flush=True)
status,html=request('/login');assert status==200
csrf=re.search(r'name="csrf" value="([^"]+)"',html.decode()).group(1)
status,_=request('/login','POST',urlencode({'csrf':csrf,'password':info['password']}),{'Content-Type':'application/x-www-form-urlencoded'});assert status==302,status
status,html=request('/');html=html.decode();assert status==200 and 'remote-access" content="true"' in html
csrf=re.search(r'name="session-token" content="([^"]+)"',html).group(1)
print('HTTPS login and authenticated dashboard passed',flush=True)
def get(path):
    status,data=request(path);assert status==200,(path,status);return json.loads(data)
summary=get('/api/summary');flows=get('/api/flows');assert len(flows['records'])==summary['test_rows']
flow=next(r for r in flows['records'] if r['status']!='Benign')
explanation=get('/api/explain/'+str(flow['index'])+'?run='+summary['run_id'])
assert abs(explanation['base_value']+explanation['sum_contributions']-explanation['explained_output'])<1e-5
print('Public model data and live Tree SHAP passed',flush=True)
previous=get('/api/reviews')['reviewed'];was_reviewed=flow['id'] in previous
def review(value):
    payload={'run_id':summary['run_id'],'id':flow['id'],'reviewed':value}
    status,data=request('/api/reviews','POST',json.dumps(payload),{'Content-Type':'application/json','X-Session-Token':csrf})
    assert status==200,(status,data)
try:
    review(not was_reviewed)
    local_reviews=json.load(urllib.request.urlopen(local+'/api/reviews',timeout=5))['reviewed']
    assert (flow['id'] in local_reviews) != was_reviewed
finally:review(was_reviewed)
status,_=request('/api/access');assert status==403
assert b'<svg' in urllib.request.urlopen(local+'/api/access/qr',timeout=5).read()
conn.close()
result={'status':'PASS','url':base,'run_id':summary['run_id'],'flows':len(flows['records']),'seconds':round(time.time()-start,1),'checks':['unauthenticated public API blocked','HTTPS password login','remote dashboard','model data','live Tree SHAP','phone-to-laptop reviews sync','review restored','remote settings forbidden','QR SVG']}
Path(r'D:\CyberSentinel-support\project\artifacts\phone-verification.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
