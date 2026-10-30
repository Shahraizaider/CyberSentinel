"""Remote login and shared review state. Never infer local access from proxy headers."""
import io
import hmac
import os
from pathlib import Path
import json
import secrets
import sqlite3
import threading
import time
from datetime import timedelta
from contextlib import contextmanager
from flask import jsonify, redirect, render_template, request, session, Response


class RemoteGateway:
    """Trusted tunnel and hosted entry points set this WSGI marker."""
    def __init__(self, application):
        self.application = application

    def __call__(self,environ,start_response):
        environ['cybersentinel.remote'] = True
        return self.application(environ,start_response)


def is_remote():
    return bool(request.environ.get('cybersentinel.remote'))


def hosted_csrf_token(secret):
    """A shared signing key keeps POSTs valid across hosted worker processes."""
    if len(secret) < 32:
        raise RuntimeError('Hosted mode needs a 32+ character signing secret.')
    return hmac.new(secret.encode(), b'CyberSentinel POST token v1', 'sha256').hexdigest()


def install(app,root,state,csrf_token):
    private = Path(app.config.get('PRIVATE_DIRECTORY',root/'.private'))
    private.mkdir(parents=True,exist_ok=True)
    config_path = private/'access.json'
    if app.config.get('HOSTED'):
        secret=os.environ.get('CYBERSENTINEL_SECRET','')
        password=os.environ.get('CYBERSENTINEL_PASSWORD','')
        if len(secret)<32 or len(password)<16:
            raise RuntimeError('Hosted mode needs a 32+ character signing secret and a 16+ character access password.')
        config={'secret':secret,'password':password}
    else:
        if not config_path.exists():
            config_path.write_text(json.dumps({'secret':secrets.token_urlsafe(48),
                                              'password':secrets.token_urlsafe(15)},indent=2),encoding='utf-8')
        config = json.loads(config_path.read_text(encoding='utf-8'))
    app.config.update(SECRET_KEY=config['secret'],SESSION_COOKIE_NAME='cybersentinel_session',
                      SESSION_COOKIE_SECURE=True,SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE='Lax',PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                      REVIEW_DATABASE=str(private/'reviews.sqlite3'))
    attempts = []
    attempts_lock = threading.Lock()

    @app.before_request
    def boundary():
        # Validate the host before authentication can short-circuit routing.
        host=request.host.split(':')[0]
        if app.config.get('HOSTED') and not is_remote():
            return jsonify(error='Hosted gateway configuration error.'),503
        if not is_remote():
            if host not in ('127.0.0.1','localhost'):
                return jsonify(error='Use the local dashboard address.'),400
        elif request.endpoint not in ('login','static','health') and not session.get('authenticated'):
            if request.path.startswith('/api/'):
                return jsonify(error='Please sign in again.',login_required=True),401
            return redirect('/login')
        if request.method == 'POST' and request.endpoint != 'login':
            if not secrets.compare_digest(request.headers.get('X-Session-Token',''),csrf_token):
                return jsonify(error='Session expired. Reload the page.'),403

    @app.get('/health')
    def health():
        return jsonify(service='CyberSentinel',gateway='remote' if is_remote() else 'local',version=3)

    @app.route('/login',methods=['GET','POST'])
    def login():
        if not is_remote():
            return redirect('/')
        if request.method == 'GET' and session.get('authenticated'):
            return redirect('/')
        error = None
        code = 200
        if request.method == 'POST':
            submitted = request.form.get('csrf','')
            if not submitted or not secrets.compare_digest(submitted,session.get('login_csrf','')):
                error,code = 'Please reload this page and try again.',403
            else:
                with attempts_lock:
                    now = time.monotonic()
                    attempts[:] = [t for t in attempts if now-t < 300]
                    limited = len(attempts) >= 15
                    if not limited:
                        attempts.append(now)
                if limited:
                    error,code = 'Too many attempts. Please wait five minutes.',429
                elif secrets.compare_digest(request.form.get('password','').encode('utf-8'),config['password'].encode('utf-8')):
                    session.clear()
                    session['authenticated'] = True
                    session.permanent = True
                    return redirect('/')
                else:
                    error,code = 'That password did not match. Check Phone access on your laptop.',401
        session['login_csrf'] = secrets.token_urlsafe(24)
        return render_template('login.html',error=error,csrf=session['login_csrf']),code

    @app.post('/api/logout')
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get('/api/access')
    def access_status():
        if is_remote():
            return jsonify(error='Connection settings are available on the laptop only.'),403
        import phone
        return jsonify(**phone.status(),password=config['password'])

    @app.post('/api/access/<action>')
    def access_action(action):
        if is_remote():
            return jsonify(error='Change phone access from the laptop.'),403
        import phone
        if action not in ('start','stop'):
            return jsonify(error='Unknown action.'),400
        return jsonify(phone.start() if action=='start' else phone.stop())

    @app.get('/api/access/qr')
    def access_qr():
        if is_remote():
            return jsonify(error='Available on the laptop only.'),403
        import phone
        url = phone.status().get('url')
        if not url:
            return jsonify(error='Start phone access first.'),409
        import qrcode
        from qrcode.image.svg import SvgPathImage
        image = qrcode.make(url,image_factory=SvgPathImage,box_size=8,border=3)
        output = io.BytesIO(); image.save(output)
        return Response(output.getvalue(),mimetype='image/svg+xml')

    @contextmanager
    def database():
        con = sqlite3.connect(app.config['REVIEW_DATABASE'],timeout=10)
        try:
            with con:
                con.execute('CREATE TABLE IF NOT EXISTS reviews (run TEXT NOT NULL, flow TEXT NOT NULL, PRIMARY KEY(run,flow))')
                yield con
        finally:
            con.close()

    @app.route('/api/reviews',methods=['GET','POST'])
    def reviews():
        bundle = state.get('bundle')
        if not bundle:
            return jsonify(error='Train a model first.'),409
        run = bundle['metadata']['run_id']
        store = app.config.get('CLOUD_STORE')
        if store is not None:
            if request.method == 'POST':
                data = request.get_json(silent=True) or {}
                if data.get('run_id') != run:
                    return jsonify(error='The training run changed. Reload the dashboard.'),409
                if type(data.get('reviewed')) is not bool:
                    return jsonify(error='reviewed must be true or false.'),400
                flow = data.get('id')
                if not isinstance(flow,str) or not any(r['id']==flow and r['status']!='Benign' for r in bundle['records']):
                    return jsonify(error='Alert does not exist.'),400
                store.set_review(run, flow, data['reviewed'])
            return jsonify(run_id=run,reviewed=store.reviewed(run))
        with database() as con:
            if request.method=='POST':
                data = request.get_json(silent=True) or {}
                if data.get('run_id') != run:
                    return jsonify(error='The training run changed. Reload the dashboard.'),409
                if type(data.get('reviewed')) is not bool:
                    return jsonify(error='reviewed must be true or false.'),400
                flow = data.get('id')
                if not isinstance(flow,str) or not any(r['id']==flow and r['status']!='Benign' for r in bundle['records']):
                    return jsonify(error='Alert does not exist.'),400
                if data['reviewed']:
                    con.execute('INSERT OR IGNORE INTO reviews(run,flow) VALUES (?,?)',(run,flow))
                else:
                    con.execute('DELETE FROM reviews WHERE run=? AND flow=?',(run,flow))
            ids = [r[0] for r in con.execute('SELECT flow FROM reviews WHERE run=? ORDER BY flow',(run,))]
        return jsonify(run_id=run,reviewed=ids)
