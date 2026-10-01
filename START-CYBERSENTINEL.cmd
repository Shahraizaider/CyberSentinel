@echo off
pushd "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment is missing. Read README.md for setup instructions.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "launcher.py"
if errorlevel 1 pause
popd
