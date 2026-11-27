@echo off
REM Lance CV Juste sans compiler. Premier lancement : installe les dependances.
cd /d "%~dp0"
if not exist .venv (
    echo Creation de l'environnement Python...
    py -3 -m venv .venv || python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)
python run.py
