#!/bin/bash
# Compile CV Juste en application macOS (dist/CV Juste.app)
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name "CV Juste" \
  --osx-bundle-identifier com.cvjuste.app \
  --collect-data reportlab \
  --collect-submodules keyring \
  --collect-data certifi \
  run.py
# L'app n'est pas signée : on retire l'attribut de quarantaine pour pouvoir l'ouvrir
xattr -cr "dist/CV Juste.app" || true
echo "Terminé : dist/CV Juste.app (glisse-la dans Applications)"
