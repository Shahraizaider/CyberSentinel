"""Authenticated scan history, exports and per-record explanations."""
import csv
import io
import json
import re
import secrets
import threading
from datetime import datetime,timezone
from pathlib import Path
from flask import jsonify,request,Response
from werkzeug.exceptions import NotFound,Conflict,RequestEntityTooLarge


def install(app,root,state):
    app.config.setdefault('SCAN_DIRECTORY',str(root/'.private/scans'))
    lock=threading.Lock()

    def directory():
        path=Path(app.config['SCAN_DIRECTORY']);path.mkdir(parents=True,exist_ok=True);return path

    def read(scan_id):
        if not re.fullmatch(r'[a-f0-9]{32}',scan_id):
            raise NotFound('Scan does not exist.')
        if app.config.get('CLOUD_STORE') is not None:
            return app.config['CLOUD_STORE'].read_scan(scan_id)
        path=directory()/(scan_id+'.json')
        if not path.exists():
            raise NotFound('Scan does not exist.')
        return json.loads(path.read_text(encoding='utf-8'))

    @app.get('/api/scans/schema')
    def scan_schema():
        b=state['bundle']
        if not b:raise Conflict('Train a model first.')
        out=io.StringIO(newline='');writer=csv.writer(out)
        writer.writerow(b['features'])
        return Response(out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=cybersentinel-feature-template.csv'})

    @app.get('/api/scans/example')
    def scan_example():
        b=state['bundle']
        if not b:raise Conflict('Train a model first.')
        if request.args.get('format') == 'json':
            return Response(b['test_x'].head(12).to_json(orient='records'),mimetype='application/json',
                            headers={'Content-Disposition':'attachment; filename=recorded-example-not-new-traffic.json'})
        return Response(b['test_x'].head(12).to_csv(index=False),mimetype='text/csv',
                        headers={'Content-Disposition':'attachment; filename=recorded-example-not-new-traffic.csv'})

    @app.route('/api/scans',methods=['GET','POST'])
    def scans():
        if request.method=='GET':
            if app.config.get('CLOUD_STORE') is not None:
                return jsonify(scans=app.config['CLOUD_STORE'].list_scans())
            files=sorted(directory().glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:30]
            return jsonify(scans=[json.loads(p.read_text(encoding='utf-8'))['summary'] for p in files])
        b=state['bundle']
        if not b:raise Conflict('Train a model first.')
        if not lock.acquire(blocking=False):
            return jsonify(error='Another scan is processing. Try again shortly.'),429
        try:
            import scanner
            upload=request.files.get('file')
            if not upload or not upload.filename:
                raise ValueError('Choose a CSV or JSON file to scan.')
            max_bytes=min(scanner.MAX_BYTES,app.config.get('SCAN_MAX_BYTES',scanner.MAX_BYTES))
            raw=upload.read(max_bytes+1)
            if len(raw)>max_bytes:
                raise RequestEntityTooLarge(f'Choose a flow file of {max_bytes // (1024*1024)} MB or smaller.')
            frame,info=scanner.read_upload(raw,upload.filename,b['features'])
            records,counts,mix=scanner.predict(b,frame)
            scan_id=secrets.token_hex(16)
            summary=dict(id=scan_id,filename=upload.filename.replace('\\','/').split('/')[-1][:180],
                         created_at=datetime.now(timezone.utc).isoformat(),run_id=b['metadata']['run_id'],
                         classifier=b['metadata']['operational_classifier'],policy=b['metadata']['alert_policy']['name'],
                         counts=counts,prediction_mix=mix,**info)
            result={'summary':summary,'records':records}
            if app.config.get('CLOUD_STORE') is not None:
                app.config['CLOUD_STORE'].save_scan(scan_id,result,frame.to_csv(index=False))
                return jsonify(summary=summary),201
            frame.to_csv(directory()/(scan_id+'.csv'),index=False)
            target=directory()/(scan_id+'.json');temp=target.with_suffix('.tmp')
            temp.write_text(json.dumps(result,allow_nan=False),encoding='utf-8');temp.replace(target)
            return jsonify(summary=summary),201
        finally:
            lock.release()

    @app.get('/api/scans/<scan_id>')
    def scan_detail(scan_id):
        result=read(scan_id);query=request.args.get('q','').strip().lower();kind=request.args.get('filter','all')
        rows=[r for r in result['records'] if (not query or query in (r['id']+' '+r['prediction']+' '+r['status']).lower())
              and (kind=='all' or (r['status']!='Benign' if kind=='alerts' else r['status']=='Benign'))]
        page=max(0,int(request.args.get('page','0')));page=min(page,max(0,(len(rows)-1)//25))
        return jsonify(summary=result['summary'],records=rows[page*25:page*25+25],total=len(rows),page=page,page_size=25)

    @app.get('/api/scans/<scan_id>/explain/<int:index>')
    def scan_explain(scan_id,index):
        return jsonify(explanation_for(scan_id,index))

    def explanation_for(scan_id,index):
        result=read(scan_id);b=state['bundle']
        if not b or result['summary']['run_id']!=b['metadata']['run_id']:
            raise Conflict('This scan uses an older model. Scan the flow file again for current-model explanations.')
        import pandas as pd
        import scanner
        frame=pd.read_csv(io.StringIO(result['csv']) if app.config.get('CLOUD_STORE') is not None else directory()/(scan_id+'.csv'))
        explanation=scanner.explain_scan(b,frame,result['records'],index)
        return dict(**explanation,scan_id=scan_id,record_index=index,
                    record_id=result['records'][index]['id'],run_id=result['summary']['run_id'])

    @app.get('/api/scans/<scan_id>/export')
    def scan_export(scan_id):
        result=read(scan_id)
        out=io.StringIO(newline='');writer=csv.DictWriter(out,fieldnames=result['records'][0].keys());writer.writeheader()
        for row in result['records']:
            writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in row.items()})
        return Response(out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=cybersentinel-scan-results.csv'})

    @app.get('/api/scans/<scan_id>/report')
    def scan_report(scan_id):
        from reports import scan_pdf
        return Response(scan_pdf(read(scan_id)),mimetype='application/pdf',
                        headers={'Content-Disposition':'attachment; filename=cybersentinel-scan-report.pdf'})

    from ai_service import install as install_ai
    install_ai(app, root, explanation_for)
