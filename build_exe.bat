@echo off
rem Builds dist\E7SecretShop-<version>.zip (needs Python 3 and, the first time, an internet connection).
cd /d "%~dp0"
if not exist .venv-build\Scripts\python.exe (
  python -m venv .venv-build || goto :fail
  .venv-build\Scripts\python.exe -m pip install -r requirements-build.txt || goto :fail
)
.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean E7SecretShop.spec || goto :fail
rem Guides for the download: English README + Vietnamese README (kept in docs\ so the repo stays English) + screenshots
copy /y README.md dist\E7SecretShop\ >nul
copy /y LICENSE dist\E7SecretShop\ >nul
copy /y docs\README.vi.md dist\E7SecretShop\ >nul
mkdir dist\E7SecretShop\docs >nul 2>&1
copy /y docs\screenshot-*.png dist\E7SecretShop\docs\ >nul
for /f %%v in ('.venv-build\Scripts\python.exe -c "import e7bot; print(e7bot.VERSION)"') do set VERSION=%%v
powershell -NoProfile -Command "Compress-Archive -Force -Path dist\E7SecretShop -DestinationPath dist\E7SecretShop-%VERSION%.zip" || goto :fail
echo Done: dist\E7SecretShop-%VERSION%.zip
exit /b 0
:fail
echo Build failed.
exit /b 1
