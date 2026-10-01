@echo off
pushd "%~dp0"
set TEMP=%~dp0..\temp
set TMP=%TEMP%
set OMP_NUM_THREADS=2
set OPENBLAS_NUM_THREADS=2
set PYTHONUTF8=1
".venv\Scripts\python.exe" "app.py" --train --limit 30000
pause
popd
