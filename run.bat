@echo off
title QUASAR AI
cd /d "%~dp0"

echo.
echo   ==============================================
echo     QUASAR AI  -  reactor boot sequence
echo   ==============================================
echo.

where python >nul 2>&1
if errorlevel 1 goto :nopython

rem ---- Already running? open the browser and leave. Instant. ----
curl.exe -s --max-time 1 http://127.0.0.1:8000/api/status >nul 2>&1
if not errorlevel 1 (
  echo   QUASAR is already running - waking the window.
  start "" "http://127.0.0.1:8000"
  goto :end
)

echo   [1/4] Checking dependencies...
python -c "import fastapi, uvicorn, requests, psutil" >nul 2>&1
if errorlevel 1 (
  python -m pip install -q --disable-pip-version-check -r requirements.txt
)

echo   [2/4] Checking Ollama AI engine...
if not exist "tools\ollama\ollama.exe" goto :noollama

set OLLAMA_MODELS=%CD%\tools\ollama-models
curl.exe -s --max-time 2 http://localhost:11434/api/version >nul 2>&1
if not errorlevel 1 goto :ollamaup

echo         starting local Ollama...
start "QUASAR-Ollama" /min "tools\ollama\ollama.exe" serve
goto :ignite

:ollamaup
echo         Ollama already running.
goto :ignite

:noollama
echo         Ollama not bundled - using cloud mode or local fallback.

:ignite
echo   [3/4] Igniting reactor...
python backend\main.py
goto :end

:nopython
echo   [ERROR] Python not found on this machine.
echo   Install it from https://www.python.org and re-run.
pause
exit /b 1

:end
pause
