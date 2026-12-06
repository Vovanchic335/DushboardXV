@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo First start: installing libraries, please wait...
  py -3.12 -m venv .venv || python -m venv .venv
  if errorlevel 1 (
    echo Python 3.12 was not found. Download: https://www.python.org/downloads/windows/
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Could not install libraries. Check the internet connection.
    pause
    exit /b 1
  )
)
start "" ".venv\Scripts\pythonw.exe" main.py
