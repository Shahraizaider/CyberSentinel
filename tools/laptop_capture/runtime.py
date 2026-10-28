"""Paths shared by the local capture setup, converter and checks."""
import os
from pathlib import Path
import shutil

PROJECT = Path(__file__).resolve().parents[2]
TOOLS = PROJECT.parent / 'capture-tools'


def java_executable(name='java'):
    candidates = []
    if os.environ.get('JAVA_HOME'):
        candidates.append(Path(os.environ['JAVA_HOME']) / 'bin')
    candidates.append(Path(r'C:\Program Files\Java\jdk-24\bin'))
    # Resolve both commands from one JDK. PATH can contain an unrelated Java 8 JRE.
    found = shutil.which('javac')
    if found:
        candidates.append(Path(found).resolve().parent)
    for directory in candidates:
        if all((directory / executable).is_file() for executable in ('java.exe', 'javac.exe')):
            return directory / (name + '.exe')
    raise RuntimeError('Java JDK is missing. Install a JDK and set JAVA_HOME, then run SETUP-LAPTOP-TOOLS.cmd.')
