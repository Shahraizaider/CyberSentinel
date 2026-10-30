"""Vercel entry point. Keep all requests behind the existing remote gateway."""
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ['CYBERSENTINEL_HOSTED'] = '1'
os.environ['CYBERSENTINEL_PRIVATE_DIR'] = str(Path(tempfile.gettempdir()) / 'cybersentinel')
os.environ['CYBERSENTINEL_DATA_DIR'] = str(ROOT / 'provenance')
os.environ['CYBERSENTINEL_EPHEMERAL'] = '0'
os.environ.setdefault('CYBERSENTINEL_HOSTNAME', os.environ.get('VERCEL_PROJECT_PRODUCTION_URL') or os.environ.get('VERCEL_URL',''))
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('NUMBA_CACHE_DIR', str(Path(tempfile.gettempdir()) / 'numba'))

from app import app, load_model
from access import RemoteGateway
from cloud_store import PrivateBlobStore

app.config['CLOUD_STORE'] = PrivateBlobStore()
app.wsgi_app = RemoteGateway(app.wsgi_app)
load_model()
