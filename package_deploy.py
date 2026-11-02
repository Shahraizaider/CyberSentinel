"""Build a reviewed, credential-free source archive for Render."""
import hashlib
import json
import os
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FILES=['Dockerfile','.dockerignore','.gitignore','render.yaml','requirements.hosted.txt','DEPLOYMENT.md',
       'app.py','access.py','engine.py','scan_api.py','scanner.py','reports.py','phone.py','connector_guard.py','experiments.py','ai_service.py',
       'research/results/rf-gridsearch-2026-10-15-verified.json','research/results/xgb-gridsearch-2026-10-16-checked.json',
       'research/results/validation-2026-10-23-checked.json',
       'artifacts/model.joblib','artifacts/metrics.json','artifacts/evaluation.json','provenance/source.json','provenance/fullweek-source.json',
       'frontend/package.json','frontend/pnpm-lock.yaml','frontend/index.html','frontend/vite.config.js',
       'frontend/src/api.js','frontend/src/main.jsx','frontend/src/ScanPage.jsx','frontend/src/ExperimentsPage.jsx',
       'frontend/src/FlowDetail.jsx','frontend/src/explanation.js','frontend/src/styles.css',
       'frontend/src/AiReviewPage.jsx','frontend/src/AiResult.jsx','frontend/src/RecordAssistant.jsx','frontend/src/assistant.css']


def private_credentials():
    """Scan allowlisted output for configured credentials without printing values."""
    values = [os.environ.get(name, '') for name in ('GEMINI_API_KEY', 'CYBERSENTINEL_SECRET', 'CYBERSENTINEL_PASSWORD')]
    for name, fields in [('access.json', ('password', 'secret')), ('gemini.json', ('api_key',)), ('llm.json', ('api_key',))]:
        path = ROOT / '.private' / name
        if path.exists():
            saved = json.loads(path.read_text(encoding='utf-8'))
            values.extend(saved.get(field, '') for field in fields)
    return [value.encode() for value in values if isinstance(value, str) and value]


def build():
    files=FILES+[str(p.relative_to(ROOT)).replace('\\','/') for folder in ['templates','static'] for p in (ROOT/folder).rglob('*') if p.is_file()]
    for name in files:
        if not (ROOT/name).is_file():raise FileNotFoundError(name)
    forbidden=private_credentials()
    manifest={}
    for name in files:
        data=(ROOT/name).read_bytes()
        if any(secret in data for secret in forbidden):raise ValueError('Credential in deployment file: '+name)
        manifest[name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    target=ROOT.parent/'deployment';target.mkdir(exist_ok=True)
    output=target/'cybersentinel-render.zip'
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for name in files:archive.write(ROOT/name,name)
        archive.writestr('PACKAGE-MANIFEST.json',json.dumps(manifest,indent=2))
    (target/'PACKAGE-MANIFEST.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps({'archive':str(output),'bytes':output.stat().st_size,'files':len(files),'credentials_included':False}))
    return output


if __name__=='__main__':build()
