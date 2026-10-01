import urllib.request,urllib.error,urllib.parse,http.cookiejar,json,re,time
from pathlib import Path
local='http://127.0.0.1:8765'
info=json.load(urllib.request.urlopen(local+'/api/access',timeout=5));base=info['url']
assert info['state']=='connected' and base.startswith('https://')
start=time.time()
try:
    urllib.request.urlopen(base+'/api/status',timeout=45)
    raise AssertionError('Unauthenticated access was allowed')
except urllib.error.HTTPError as e:
    assert e.code==401,e.code
jar=http.cookiejar.CookieJar();client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
page=client.open(base+'/login',timeout=45).read().decode()
csrf=re.search(r'name="csrf" value="([^"]+)"',page).group(1)
form=urllib.parse.urlencode({'csrf':csrf,'password':info['password']}).encode()
page=client.open(urllib.request.Request(base+'/login',data=form),timeout=45).read().decode()
assert 'Security overview' in page and 'remote-access" content="true"' in page
assert 'Open on phone' not in page
session_token=re.search(r'name="session-token" content="([^"]+)"',page).group(1)
def get(path):
    return json.load(client.open(base+path,timeout=45))
summary=get('/api/summary');flows=get('/api/flows');assert len(flows['records'])==summary['test_rows']
flow=next(r for r in flows['records'] if r['status']!='Benign')
explain=get('/api/explain/'+str(flow['index'])+'?run='+summary['run_id'])
assert explain['model']==summary['operational_classifier']
assert abs(explain['base_value']+explain['sum_contributions']-explain['explained_output'])<1e-5
previous=get('/api/reviews')['reviewed'];was_reviewed=flow['id'] in previous
payload={'run_id':summary['run_id'],'id':flow['id'],'reviewed':not was_reviewed}
def set_review(value):
    payload['reviewed']=value
    req=urllib.request.Request(base+'/api/reviews',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','X-Session-Token':session_token})
    return json.load(client.open(req,timeout=45))
try:
    set_review(not was_reviewed)
    local_reviews=json.load(urllib.request.urlopen(local+'/api/reviews',timeout=5))['reviewed']
    assert (flow['id'] in local_reviews) is not was_reviewed
finally:
    set_review(was_reviewed)
try:
    client.open(base+'/api/access',timeout=45)
    raise AssertionError('Remote password settings should be forbidden')
except urllib.error.HTTPError as e: assert e.code==403
assert b'<svg' in urllib.request.urlopen(local+'/api/access/qr',timeout=10).read()
result={'status':'PASS','url':base,'run_id':summary['run_id'],'flows':len(flows['records']),'seconds':round(time.time()-start,1),'checks':['unauthenticated API blocked','HTTPS cookie login','remote HTML','model data','live XGBoost Tree SHAP','phone-to-laptop review sync','review restored','remote settings forbidden','QR SVG']}
Path(r'D:\CyberSentinel-support\project\artifacts\phone-verification.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
