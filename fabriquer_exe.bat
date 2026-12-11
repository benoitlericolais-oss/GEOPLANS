@echo off
REM Fabrique GEO-PLANS5.exe. Prerequis : Python 3.12 ou 3.13 installe (python.org, case "Add to PATH").
setlocal
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
echo [1/4] Environnement isole...
%PY% -m venv .venv-build || goto erreur
call .venv-build\Scripts\activate.bat || goto erreur
python -m pip install --upgrade pip >nul
echo [2/4] Installation des dependances (quelques minutes la premiere fois)...
pip install -e .[dev,build] || goto erreur
echo [3/4] Tests...
pytest -q || goto erreur
echo [4/4] Fabrication de lexe...
pyinstaller --noconfirm --clean --onefile --windowed --name GEO-PLANS5 --collect-data pyproj --collect-all pymupdf lancer_geoplans.py || goto erreur
dist\GEO-PLANS5.exe --selftest
echo.
echo Termine : dist\GEO-PLANS5.exe
pause
exit /b 0
:erreur
echo ECHEC de la fabrication. Copiez les messages ci-dessus a Claude.
pause
exit /b 1
