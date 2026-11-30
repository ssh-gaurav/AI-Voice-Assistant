@echo off
setlocal
cd /d "%~dp0"
set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not exist "%OLLAMA_EXE%" (
    echo Ollama installation must finish first. Then run this file again.
    pause
    exit /b 1
)
"%OLLAMA_EXE%" pull qwen3:1.7b
if errorlevel 1 (
    echo Open Ollama from the Start menu, then retry this file.
    pause
    exit /b 1
)
echo Qwen is downloaded. Start Jarvis with run.bat.
pause
