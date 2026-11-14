@echo off
cd /d "%~dp0"
if not exist .venv\installed.ok (
  echo Setting up the Python environment (first run only)...
  if exist .venv rmdir /s /q .venv
  python -m venv .venv || goto :fail
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :fail
  .venv\Scripts\python.exe -c "import cv2, numpy, win32gui, keyboard" || goto :fail
  echo ok> .venv\installed.ok
)
start "" .venv\Scripts\pythonw.exe app.py
exit /b 0
:fail
echo Setup failed. Check that Python 3 is installed and you are online, then run run.bat again.
if exist .venv rmdir /s /q .venv
pause
exit /b 1
