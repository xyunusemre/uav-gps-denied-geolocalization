@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-lg\Scripts\python.exe" (
  echo Python ortami bulunamadi. panel\README.md dosyasina bakin.
  pause
  exit /b 1
)
".venv-lg\Scripts\python.exe" panel\start.py
if errorlevel 1 pause
