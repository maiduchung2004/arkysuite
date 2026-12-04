@echo off
rem Builds dist\Arkysuite.zip and its SHA-256 (needs Python 3 and, the first time, an internet connection).
rem draft-helper\data must hold a learned model: press Update in the Data tab of Draft Helper first.
cd /d "%~dp0"
if not exist draft-helper\data\model.npz goto :fail
if not exist .venv-build\Scripts\python.exe (
  python -m venv .venv-build || goto :fail
  .venv-build\Scripts\python.exe -m pip install -r requirements-build.txt || goto :fail
)
.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean --log-level WARN Arkysuite.spec || goto :fail
powershell -NoProfile -Command "Compress-Archive -Force -Path dist\Arkysuite -DestinationPath dist\Arkysuite.zip; (Get-FileHash dist\Arkysuite.zip).Hash.ToLower() + '  Arkysuite.zip' | Out-File -Encoding ascii dist\Arkysuite.zip.sha256" || goto :fail
echo Done: dist\Arkysuite.zip
exit /b 0
:fail
echo Build failed.
exit /b 1
