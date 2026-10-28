@echo off
echo CyberSentinel - local laptop traffic capture
echo Right-click this file and choose Run as administrator.
echo The capture stops automatically after 60 seconds.
set "CAPTURE_PWSH=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\powershell\pwsh.exe"
if exist "%CAPTURE_PWSH%" goto capture
where pwsh >nul 2>nul
if errorlevel 1 goto missing
set "CAPTURE_PWSH=pwsh"
:capture
"%CAPTURE_PWSH%" -NoProfile -File "%~dp0tools\Capture-LaptopTraffic.ps1" -Seconds 60
if errorlevel 1 goto end
echo Capture stopped. Creating the local CSV...
"%~dp0.venv\Scripts\python.exe" "%~dp0tools\laptop_capture\finish_capture.py"
goto end
:missing
echo PowerShell 7 was not found. Install it or add pwsh to PATH.
:end
echo.
if exist "%~dp0.private\laptop-traffic\latest-status.json" type "%~dp0.private\laptop-traffic\latest-status.json"
echo.
pause
