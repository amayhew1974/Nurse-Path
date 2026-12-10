@echo off
rem Double-click to start Data Analyzer on Windows.
rem The first run sets up a private Python environment (takes a minute); later runs start straight away.
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\pythonw.exe" (
    echo Setting up Data Analyzer for the first time...
    %PY% -m venv .venv || (echo Python 3.11 or newer is needed: https://www.python.org/downloads/ & pause & exit /b 1)
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Install failed. & pause & exit /b 1)
)
start "" ".venv\Scripts\pythonw.exe" -m analyzer
