@echo off
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" "%~dp0tools\laptop_capture\finish_capture.py" %*
echo.
pause
