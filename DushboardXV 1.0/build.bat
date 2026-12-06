@echo off
chcp 65001 >nul
cd /d "%~dp0"
".venv\Scripts\python.exe" -m pip install pyinstaller
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onedir --noconsole --name DushboardXV --icon assets\icon.ico --add-data "app\ui;app\ui" main.py
echo Done: dist\DushboardXV\DushboardXV.exe
pause
