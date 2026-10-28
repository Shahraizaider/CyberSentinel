"""Prepare only the isolated, pinned offline converter dependencies."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
import urllib.request

from runtime import PROJECT, TOOLS, java_executable


def ensure_file(relative, url, expected):
    target = (TOOLS / relative).resolve()
    if not target.is_relative_to(TOOLS.resolve()):
        raise ValueError('Dependency path leaves the isolated tools folder.')
    if target.exists():
        data = target.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=45) as response:
            data = response.read(10 * 1024 * 1024 + 1)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('Dependency checksum mismatch: ' + relative)
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as output:
            output.write(data)
    return target


def setup():
    java, javac = java_executable(), java_executable('javac')
    lock = json.loads((Path(__file__).parent / 'dependencies.lock.json').read_text())
    TOOLS.mkdir(parents=True, exist_ok=True)
    sources = [ensure_file(row['file'], row['url'], row['sha256']) for row in lock['source']]
    for row in lock['libraries']:
        ensure_file('java-lib/' + row['file'], row['url'], row['sha256'])
    ensure_file('CICFLOWMETER-LICENSE.txt', lock['license']['url'], lock['license']['sha256'])
    (TOOLS / 'CICFLOWMETER-COMMIT.txt').write_text(lock['commit'], encoding='utf-8')
    python_libs = TOOLS / 'python-libs'
    distributions = {d.metadata['Name'].lower(): d.version for d in importlib.metadata.distributions(path=[str(python_libs)])}
    if distributions.get('scapy') != lock['scapy']:
        uv = PROJECT.parent / 'runtime/uv/uv.exe'
        if not uv.is_file():
            raise RuntimeError('Pinned Scapy is missing. Install scapy==' + lock['scapy'] + ' into ' + str(python_libs) + ' using uv or pip, then rerun setup.')
        subprocess.run([str(uv), 'pip', 'install', '--python', sys.executable,
                        '--target', str(python_libs), 'scapy==' + lock['scapy']], check=True, timeout=180)
    adapters = sorted((Path(__file__).parent / 'java').rglob('*.java'))
    classes = TOOLS / 'java-classes'
    classes.mkdir(exist_ok=True)
    subprocess.run([str(javac), '-cp', str(TOOLS / 'java-lib' / '*'), '-d', str(classes),
                    *map(str, sources + adapters)], check=True, timeout=90)
    result = {'sources_verified': len(sources), 'jars_verified': len(lock['libraries']),
              'scapy': lock['scapy'], 'java': str(java), 'javac': str(javac), 'compiled': True}
    (TOOLS / 'setup-status.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        setup()
    except Exception as error:
        print('Setup failed: ' + str(error), file=sys.stderr)
        sys.exit(1)
