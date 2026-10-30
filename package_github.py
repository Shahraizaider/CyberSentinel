"""Prepare an allowlisted source snapshot for the user-authorized GitHub upload."""
import hashlib
import json
from pathlib import Path
import package_deploy

ROOT=Path(__file__).resolve().parent
DOCS=['docs/IMPLEMENTATION-STEP-09.md','README.md','CHANGELOG.md','GUIDE-ROMAN-URDU.md','V3-RESULTS.md','docs/IMPLEMENTATION-STEP-01.md',
      'docs/IMPLEMENTATION-STEP-02.md','docs/IMPLEMENTATION-STEP-03.md','docs/IMPLEMENTATION-STEP-04.md','docs/IMPLEMENTATION-STEP-05.md','docs/IMPLEMENTATION-STEP-06.md','docs/IMPLEMENTATION-STEP-07.md','docs/PROPOSAL-REFINED.md','docs/PROJECT-MAP.md',
      'UPGRADE-RESULTS.md','EXPERIMENT-RESULTS.md','PROJECT_BRIEF.md','docs/IMPLEMENTATION-STEP-08.md',
      'docs/PROJECT-EXPLAINED-ROMAN-URDU.md','docs/PC-TRAFFIC-GUIDE-ROMAN-URDU.md',
      'docs/PRESENTATION-GUIDE-ROMAN-URDU.md','docs/PROJECT-CROSSCHECK-2026-10-28.md']
EXTRA=['vercel_app.py','cloud_store.py','vercel.json','pyproject.toml','tools/build_vercel.mjs',
       'launcher.py','evaluate_days.py','requirements.txt','requirements.lock.txt','frontend/tests/api.test.js',
       'research/__init__.py','research/rf_search.py','research/results/rf-gridsearch-2026-10-15-verified.json',
       'research/xgb_search.py','research/results/xgb-gridsearch-2026-10-16-checked.json',
       'research/validation_compare.py','research/validation-plan.json','research/results/validation-2026-10-23-checked.json',
       'package_deploy.py','package_github.py','START-CYBERSENTINEL.cmd',
       'START-PHONE-ACCESS.cmd','TRAIN-MODELS.cmd','docs/evidence/step-01-before.png',
       'docs/evidence/step-01-react-desktop.png','docs/evidence/step-01-react-phone.png',
       'docs/evidence/step-02-existing-scan.png','docs/evidence/step-02-react-scan-desktop.png',
       'docs/evidence/step-02-react-scan-phone.png','docs/evidence/step-06-experiments-validation-desktop.png',
       'docs/evidence/step-06-experiments-validation-phone.png','docs/evidence/step-06-experiments-cv-desktop.png',
       'docs/evidence/step-07-scan-detail-phone.png','docs/evidence/step-07-shap-phone.png',
       'START-LAPTOP-CAPTURE.cmd','FINISH-LAPTOP-CAPTURE.cmd','SETUP-LAPTOP-TOOLS.cmd',
       'tools/Capture-LaptopTraffic.ps1','tools/laptop_capture/runtime.py',
       'tools/laptop_capture/setup_capture.py','tools/laptop_capture/finish_capture.py',
       'tools/laptop_capture/README.md','tools/laptop_capture/dependencies.lock.json',
       'tools/laptop_capture/convert_capture.py','tools/laptop_capture/test_conversion.py',
       'tools/laptop_capture/java/OfflineFlows.java',
       'tools/laptop_capture/java/cic/cs/unb/ca/jnetpcap/Utils.java',
       'tools/laptop_capture/java/org/jnetpcap/packet/format/FormatUtils.java']


def build():
    files=package_deploy.FILES+DOCS+EXTRA
    for folder in ['templates','static','tests']:
        files += [p.relative_to(ROOT).as_posix() for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and not p.is_relative_to(ROOT/'static/react')]
    private=json.loads((ROOT/'.private/access.json').read_text())
    secrets=[private['password'].encode(),private['secret'].encode()]
    target=ROOT.parent/'github-upload';target.mkdir(exist_ok=True)
    manifest={}
    for name in sorted(set(files)):
        source=ROOT/name;data=source.read_bytes()
        if any(secret in data for secret in secrets):raise ValueError('Credential found in '+name)
        destination=target/name;destination.parent.mkdir(parents=True,exist_ok=True)
        destination.write_bytes(data)
        manifest[name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    (ROOT.parent/'deployment/GITHUB-MANIFEST.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps({'directory':str(target),'files':len(manifest),'total_bytes':sum(x['bytes'] for x in manifest.values()),'credentials_included':False}))


if __name__=='__main__':build()
