@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
if not defined PORT set PORT=8000
echo Open http://localhost:%PORT% after the server starts.
.venv\Scripts\python.exe server.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Check Python 3.12 with the Python launcher, your network, and the error above.
pause
exit /b 1
