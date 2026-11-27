@echo off
REM Compile CV Juste en application Windows (dossier dist\CV Juste\CV Juste.exe)
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name "CV Juste" ^
  --collect-data reportlab ^
  --collect-submodules keyring ^
  --collect-data certifi ^
  run.py
echo.
echo Termine : dist\CV Juste\CV Juste.exe
pause
