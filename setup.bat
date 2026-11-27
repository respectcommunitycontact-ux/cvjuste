@echo off
chcp 65001 >nul
title Installation de CV Juste
cd /d "%~dp0"

echo ============================================
echo   Installation de CV Juste
echo ============================================
echo.

if not exist "%~dp0run.py" (
    echo ERREUR : ce fichier doit rester dans le dossier cvjuste extrait du zip.
    echo Fais un clic droit sur cvjuste.zip puis "Extraire tout", et relance setup.bat depuis le dossier extrait.
    pause
    exit /b 1
)

REM ---------- 1. Trouver ou installer Python ----------
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python --version >nul 2>&1 && set "PY=python"
)
if not defined PY (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY="%%D\python.exe""
)
if not defined PY (
    echo [1/4] Python est absent. Installation automatique en cours...
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY="%%D\python.exe""
)
if not defined PY (
    echo.
    echo Impossible d'installer Python automatiquement.
    echo Installe-le depuis https://www.python.org/downloads/ en cochant "Add Python to PATH",
    echo puis relance setup.bat.
    start https://www.python.org/downloads/
    pause
    exit /b 1
)
echo [1/4] Python trouve.

REM ---------- 2. Environnement et dependances ----------
echo [2/4] Installation des composants, quelques minutes...
if not exist .venv (
    %PY% -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip --quiet
pip install -r requirements.txt pyinstaller --quiet
if errorlevel 1 (
    echo ERREUR pendant l'installation des composants. Verifie ta connexion Internet et relance setup.bat.
    pause
    exit /b 1
)

REM ---------- 3. Compilation ----------
echo [3/4] Creation de l'application...
pyinstaller --noconfirm --clean --windowed --name "CV Juste" --collect-data reportlab --collect-submodules keyring --collect-data certifi run.py >build.log 2>&1
if not exist "dist\CV Juste\CV Juste.exe" (
    echo ERREUR pendant la creation de l'application. Le detail est dans build.log.
    pause
    exit /b 1
)

REM ---------- 4. Installation et raccourcis ----------
echo [4/4] Installation dans ton dossier utilisateur et creation du raccourci...
set "DEST=%LOCALAPPDATA%\CV Juste"
if exist "%DEST%" rmdir /s /q "%DEST%"
xcopy "dist\CV Juste" "%DEST%\" /e /i /q /y >nul
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell); foreach($p in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))){ $l=$s.CreateShortcut((Join-Path $p 'CV Juste.lnk')); $l.TargetPath='%DEST%\CV Juste.exe'; $l.WorkingDirectory='%DEST%'; $l.Save() }"

echo.
echo ============================================
echo   Termine ! L'icone "CV Juste" est sur ton bureau
echo   et dans le menu Demarrer.
echo ============================================
echo.
start "" "%DEST%\CV Juste.exe"
pause
