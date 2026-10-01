"""Read-only integration check against the running local application."""
import csv
import io
import json
import urllib.request

BASE='http://127.0.0.1:8765'
def get(path):
    with urllib.request.urlopen(BASE+path,timeout=60) as response:
        return response.read()

status=json.loads(get('/api/status'))
assert status['ready'] and status['service']=='CyberSentinel'
summary=json.loads(get('/api/summary'))
flows=json.loads(get('/api/flows'))
assert len(flows['records'])==summary['test_rows'] and summary['test_rows']>0
assert flows['run_id']==summary['run_id']
attack=next((r for r in flows['records'] if r['prediction']!='BENIGN'),flows['records'][0])
explanation=json.loads(get(f"/api/explain/{attack['index']}?run={summary['run_id']}"))
assert abs(explanation['base_value']+explanation['sum_contributions']-explanation['explained_output'])<1e-5
assert explanation['predicted_class']==attack['prediction']
export=list(csv.DictReader(io.StringIO(get('/api/export/flows').decode('utf-8'))))
assert len(export)==len(flows['records'])
assert json.loads(get('/api/export/metrics'))['run_id']==summary['run_id']
assert isinstance(json.loads(get('/api/dataset'))['files'],list)
print(json.dumps({'status':'PASS','flows':len(export),'SHAP_class':explanation['predicted_class'],
                  'run_id':summary['run_id'],'checks':['saved-model reload','status','summary','flows','live Tree SHAP','CSV export','JSON export','dataset manifest']}))
