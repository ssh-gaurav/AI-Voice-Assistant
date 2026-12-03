@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    call setup.bat
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import sounddevice, faster_whisper, openwakeword, win32api, playwright" >nul 2>&1
if errorlevel 1 (
    call setup.bat
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" app.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Jarvis could not start. Check the error above and assistant.log.
pause
exit /b 1
