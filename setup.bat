@echo off
setlocal
cd /d "%~dp0"
if not exist privacy_config.json copy /y privacy_config.example.json privacy_config.json >nul
if not exist ".venv\Scripts\python.exe" (
    py -3.11 -m venv .venv
    if errorlevel 1 goto failed
)
if exist requirements-lock.txt (
    ".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" prepare_models.py
if errorlevel 1 goto failed
echo Setup completed. Start Jarvis with run.bat.
pause
exit /b 0
:failed
echo Setup failed. Check the message above. Python 3.11 and an internet connection are required.
pause
exit /b 1
