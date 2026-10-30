"""Local CyberSentinel dashboard. Run: python app.py"""
from __future__ import annotations
import argparse
import csv
import io
import json
import secrets
import os
import threading
from pathlib import Path
from flask import Flask, jsonify, render_template, request, Response, send_from_directory
from werkzeug.exceptions import HTTPException
from access import install, RemoteGateway, is_remote, hosted_csrf_token
from scan_api import install as install_scans
from experiments import install as install_experiments

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('CYBERSENTINEL_DATA_DIR',str(ROOT.parent/'data')))
HOSTED = os.environ.get('CYBERSENTINEL_HOSTED') == '1'
PRIVATE = Path(os.environ.get('CYBERSENTINEL_PRIVATE_DIR',str(ROOT/'.private')))
UPLOADS = DATA/'uploads'
TOKEN = hosted_csrf_token(os.environ.get('CYBERSENTINEL_SECRET','')) if HOSTED else secrets.token_urlsafe(32)
app = Flask(__name__)
hosts=['127.0.0.1','localhost']
if HOSTED:
    public_host=os.environ.get('RENDER_EXTERNAL_HOSTNAME') or os.environ.get('CYBERSENTINEL_HOSTNAME')
    if not public_host:raise RuntimeError('Hosted mode requires its exact public hostname.')
    hosts.append(public_host)
    if os.environ.get('VERCEL') == '1':
        hosts.extend(host for key in ('VERCEL_URL','VERCEL_PROJECT_PRODUCTION_URL')
                     if (host := os.environ.get(key)))
else:
    hosts.append('.trycloudflare.com')
app.config.update(MAX_CONTENT_LENGTH=(10 if HOSTED else 200)*1024*1024, TRUSTED_HOSTS=hosts, HOSTED=HOSTED, PRIVATE_DIRECTORY=str(PRIVATE),SCAN_DIRECTORY=str(PRIVATE/'scans'))
app.config['SCAN_MAX_BYTES'] = 4 * 1024 * 1024 if os.environ.get('VERCEL') == '1' else 10 * 1024 * 1024
if os.environ.get('VERCEL') == '1':
    # Leave room for multipart form headers below Vercel's 4.5 MB request limit.
    app.config['MAX_CONTENT_LENGTH'] = 4 * 1024 * 1024 + 64 * 1024
state = {'bundle':None, 'training':False, 'message':'Ready', 'error':None}
state_lock = threading.Lock()


install(app,ROOT,state,TOKEN)
install_scans(app,ROOT,state)
install_experiments(app,ROOT,state)


@app.after_request
def headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
    if request.path.startswith('/api/') or request.path in ('/','/login','/react/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.errorhandler(Exception)
def handle_error(error):
    if isinstance(error,HTTPException):
        return jsonify(error=error.description),error.code
    if isinstance(error,(ValueError,KeyError,TypeError)):
        return jsonify(error=str(error)),400
    app.logger.exception('Request failed')
    return jsonify(error='The operation failed. See server.log for details.'),500


@app.get('/')
def index():
    return render_template('index.html',token=TOKEN,remote=is_remote(),hosted=HOSTED,
                           ephemeral=HOSTED and os.environ.get('CYBERSENTINEL_EPHEMERAL')=='1')


@app.get('/react/')
def react_overview():
    if not (ROOT/'static/react/index.html').is_file():
        return jsonify(error='The React frontend has not been built yet. Run pnpm build in frontend.'),503
    return send_from_directory(ROOT/'static/react','index.html')


@app.get('/api/session')
def session_context():
    # The existing access boundary protects remote API requests; this response
    # inherits no-store and supplies the same POST token as the legacy page.
    return jsonify(csrf_token=TOKEN,scan_max_bytes=app.config['SCAN_MAX_BYTES'])


@app.get('/api/status')
def status():
    b = state['bundle']
    return jsonify(service='CyberSentinel',training=state['training'],message=state['message'],error=state['error'],
                   hosted=HOSTED,training_allowed=not HOSTED,scan_max_bytes=app.config['SCAN_MAX_BYTES'],ready=b is not None,run_id=b['metadata']['run_id'] if b else None)


@app.get('/api/summary')
def summary():
    b = state['bundle']
    if b is None:
        return jsonify(error='Train the models first in the Training lab.'),409
    return jsonify(b['metadata'])


@app.get('/api/flows')
def flows():
    b = state['bundle']
    if b is None:
        return jsonify(error='No trained model yet.'),409
    return jsonify(run_id=b['metadata']['run_id'],records=b['records'])


@app.get('/api/explain/<int:index>')
def explain(index):
    import engine
    b = state['bundle']
    if b is None:
        return jsonify(error='No trained model yet.'),409
    if request.args.get('run') != b['metadata']['run_id']:
        return jsonify(error='A new training run is ready. Refresh the dashboard.'),409
    return jsonify(engine.explain(b,index))


@app.get('/api/dataset')
def dataset():
    manifest = DATA/'source.json'
    source = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    return jsonify(source=source,files=[dict(name=p.name,size=p.stat().st_size) for p in sorted(DATA.glob('*.parquet'))],
                   location=str(DATA),project_location=str(ROOT))


def train_worker(paths,limit,source):
    try:
        import engine
        def progress(message):
            state['message'] = message
            print(message,flush=True)
        b = engine.train(paths,progress=progress,limit=limit,source=source)
        state['bundle'] = b
        state['message'] = 'Training complete. Test results are ready.'
    except Exception as exc:
        app.logger.exception('Training failed')
        state['error'] = str(exc)
        state['message'] = 'Training failed. Your previous model remains available.'
    finally:
        state['training'] = False


@app.post('/api/train')
def train():
    if HOSTED:
        return jsonify(error='Training runs on the laptop. This hosted workspace uses the published model.'),403
    with state_lock:
        if state['training']:
            return jsonify(error='A training run is already active.'),409
        limit = int(request.form.get('limit','30000'))
        if limit < 1000 or limit > 60000:
            raise ValueError('Sample limit must be between 1,000 and 60,000.')
        upload = request.files.get('file')
        if upload and upload.filename:
            if Path(upload.filename).suffix.lower() != '.csv':
                raise ValueError('Upload a labeled CSV file.')
            UPLOADS.mkdir(exist_ok=True)
            path = UPLOADS/f'{secrets.token_hex(8)}.csv'
            upload.save(path)
            paths,source = [path],f'Uploaded CSV: {Path(upload.filename).name}'
        else:
            paths = sorted(DATA.glob('*.parquet'))
            if not paths:
                raise ValueError('Dataset is not downloaded. Upload a labeled CSV.')
            source = 'CIC-IDS2017 · Friday subset · public Parquet mirror'
        state.update(training=True,error=None,message='Starting training')
        threading.Thread(target=train_worker,args=(paths,limit,source),daemon=True).start()
    return jsonify(started=True),202


@app.get('/api/export/<kind>')
def export(kind):
    b = state['bundle']
    if b is None:
        return jsonify(error='No trained model yet.'),409
    if kind == 'metrics':
        return Response(json.dumps(b['metadata'],indent=2),mimetype='application/json',
                        headers={'Content-Disposition':'attachment; filename=cybersentinel-metrics.json'})
    if kind == 'report':
        from reports import experiment_pdf
        evaluation_path=ROOT/'artifacts/evaluation.json'
        evaluation=json.loads(evaluation_path.read_text(encoding='utf-8')) if evaluation_path.exists() else None
        return Response(experiment_pdf(b,evaluation),mimetype='application/pdf',headers={'Content-Disposition':'attachment; filename=cybersentinel-experiment.pdf'})
    if kind != 'flows':
        raise ValueError('Unknown export.')
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=list(b['records'][0]))
    writer.writeheader()
    for record in b['records']:
        # Prevent imported labels being interpreted as spreadsheet formulas.
        writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in record.items()})
    return Response(output.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=cybersentinel-flows.csv'})


@app.get('/api/evaluation')
def evaluation():
    path=ROOT/'artifacts/evaluation.json'
    if not path.exists():
        return jsonify(ready=False,message='The fixed day-held-out evaluation has not completed yet.')
    return jsonify(ready=True,**json.loads(path.read_text(encoding='utf-8')))


def load_model():
    path = ROOT/'artifacts/model.joblib'
    if path.exists():
        import joblib
        # Only load artifacts generated locally by this application, never user-uploaded pickle files.
        state['bundle'] = joblib.load(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--train',action='store_true')
    parser.add_argument('--limit',type=int,default=30000)
    parser.add_argument('--port',type=int,default=8765)
    args = parser.parse_args()
    if args.train:
        import engine
        paths = sorted(DATA.glob('*.parquet'))
        if not paths:
            raise SystemExit('No dataset found in '+str(DATA))
        engine.train(paths,progress=lambda message:print(message,flush=True),limit=args.limit,
                     source='CIC-IDS2017 · Friday subset · public Parquet mirror')
    else:
        from waitress import serve
        load_model()
        if HOSTED:
            serve(RemoteGateway(app),host='0.0.0.0',port=int(os.environ.get('PORT','10000')),threads=2,max_request_body_size=10*1024*1024)
            raise SystemExit(0)
        threading.Thread(target=lambda:serve(RemoteGateway(app),host='127.0.0.1',port=8766,threads=4,
                                            max_request_body_size=200*1024*1024),daemon=True).start()
        serve(app,host='127.0.0.1',port=args.port,threads=4,max_request_body_size=200*1024*1024)
