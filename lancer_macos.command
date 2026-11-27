#!/bin/bash
# Lance CV Juste sans compiler. Double-clic dans le Finder. Premier lancement : installe les dépendances.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Création de l'environnement Python…"
  python3 -m venv .venv
  source .venv/bin/activate
  python -m pip install --upgrade pip
  pip install -r requirements.txt
else
  source .venv/bin/activate
fi
python run.py
