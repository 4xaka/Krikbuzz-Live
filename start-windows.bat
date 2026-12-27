@echo off
setlocal
cd /d "%~dp0"
if not exist "static\index.html" (
    echo Missing static\index.html. Extract the complete project ZIP into a new folder.
    goto fail
)
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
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
echo See the error above. Check Python 3.11 or newer, your network, and the extracted project files.
pause
exit /b 1
