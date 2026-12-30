@echo off
cd /d "%~dp0"
if not exist draft-helper\data\model.npz goto :fail
set ISCC=
for %%p in ("%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe") do if exist %%p set ISCC=%%p
if not defined ISCC goto :no_inno
if not exist .venv-build\Scripts\python.exe (
  python -m venv .venv-build || goto :fail
  .venv-build\Scripts\python.exe -m pip install -r packaging\requirements-build.txt || goto :fail
)
.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean --log-level WARN packaging\Arkysuite.spec || goto :fail
for /f %%v in ('.venv-build\Scripts\python.exe -c "import re; print(re.search(r'VERSION = .([0-9.]+).', open('shared/hub_link.py', encoding='utf-8').read()).group(1))"') do set VERSION=%%v
%ISCC% /Q /DAppVersion=%VERSION% packaging\Arkysuite.iss || goto :fail
powershell -NoProfile -Command "(Get-FileHash dist\Arkysuite-Setup.exe).Hash.ToLower() + '  Arkysuite-Setup.exe' | Out-File -Encoding ascii dist\Arkysuite-Setup.exe.sha256" || goto :fail
echo Done: dist\Arkysuite-Setup.exe
exit /b 0
:no_inno
echo Inno Setup 6 is missing: install it from https://jrsoftware.org/isdl.php
:fail
echo Build failed.
exit /b 1
