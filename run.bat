@echo off
title PHOCUS - Facility management and HeFRA compliance
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Install Python 3.10+ from https://www.python.org/downloads/ and tick "Add Python to PATH".
  pause
  exit /b 1
)
if not exist ".venv" (
  echo First run: setting up... this takes a minute.
  python -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip >nul
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
if exist "backup.py" python backup.py
start "" http://localhost:5000
python run.py
pause
