@echo off
cd /d "%~dp0"
if not exist .venv\installed.ok (
  echo Setting up the Python environment, first run only...
  if exist .venv rmdir /s /q .venv
  python -m venv .venv || goto :fail
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :fail
  .venv\Scripts\python.exe -c "import cv2, numpy, win32gui, tkinter" || goto :fail
  echo ok> .venv\installed.ok
)
if not exist assets\art\wide (
  echo Getting the hero pictures, first run only...
  .venv\Scripts\python.exe art.py || goto :fail
)
start "" .venv\Scripts\pythonw.exe app.py
exit /b 0
:fail
echo Setup failed. Check that Python 3 is installed and you are online, then run this file again.
pause
exit /b 1
