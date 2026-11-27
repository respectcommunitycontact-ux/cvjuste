# CV Juste

Application de bureau (Windows et macOS) pour adapter ton CV à une offre d'emploi sans le transformer en texte générique d'IA.

1. **Mon CV** : charge ton CV (PDF ou DOCX). L'app montre le texte tel qu'un ATS le lit et signale ce qui le gêne (colonnes, tableaux, images, zones de texte, en-tête, PDF scanné).
2. **L'offre** : colle l'annonce. L'analyse repère les compétences exigées, celles qui sont « un plus », l'intitulé et les années d'expérience demandées.
3. **Analyse ATS** : score sur 100, détaillé critère par critère, plus un score « naturel » qui relève les clichés de ton CV. Tu coches les compétences manquantes que tu maîtrises vraiment.
4. **CV ajusté** : l'IA réécrit ton CV pour l'offre. Tu vois le score avant et après, chaque modification, les raisons, les questions à te poser, et la liste de ce qu'il faut vérifier. Export en Word ou PDF.
5. **Historique** : toutes tes candidatures analysées, et les compétences qui te manquent le plus souvent d'une offre à l'autre.

## Ce qui rend l'écriture « anti-slop »

- **Aucune invention.** L'IA ne peut utiliser que ton CV, tes notes et les compétences que tu as cochées. Un contrôle compare ensuite la nouvelle version à l'originale et signale chaque chiffre, nom ou outil qui n'existait pas avant.
- **Un détecteur de clichés FR/EN** (≈ 65 règles : « passionné », « force de proposition », « dynamique », « leverage », « spearheaded », « robuste », « au cœur de »…) et des contrôles de style : tirets cadratins, puces toutes de la même longueur, mêmes verbes en tête, tournures « …, permettant de… » en série, listes de trois adjectifs.
- **Une boucle de correction** : si la réécriture contient encore des tics, l'app renvoie les lignes fautives à l'IA (deux passes au plus) et garde la meilleure version.
- **Ta voix** : dans Réglages, colle un texte que tu as écrit (e-mail, post). L'IA s'en sert pour le ton.
- **Trois intensités** : légère (presque tout est gardé), modérée (seul le vague est reformulé), forte.
- **Des questions plutôt que des chiffres inventés** : l'IA te demande ce qui renforcerait le CV. Tu réponds dans « Faits vrais » et tu régénères.

## Le score ATS

Il est calculé sur ton ordinateur, sans IA, donc il donne le même résultat à chaque fois :

| Critère | Points |
|---|---|
| Mots-clés de l'offre (exigés ×3, cités ×2, « un plus » ×1, qualités générales comptées à moitié ; un mot-clé illustré dans une expérience compte plus qu'un mot-clé seulement listé) | 50 |
| Intitulé du poste repris en haut du CV | 10 |
| Années d'expérience détectées par rapport à celles demandées | 10 |
| Sections standard reconnues | 12 |
| Coordonnées (e-mail, téléphone, LinkedIn) | 6 |
| Format lisible (longueur, tableaux, images, colonnes…) | 12 |

Aucun éditeur d'ATS (Workday, Taleo, Greenhouse, etc.) ne publie sa formule. Ce score reproduit ce que la plupart vérifient : prends-le comme un repère, pas comme une note officielle. Après chaque export, l'app relit le fichier produit comme le ferait un ATS et affiche son score.

## Installation

Il faut **Python 3.10 ou plus récent** ([python.org](https://www.python.org/downloads/)). Sous Windows, coche « Add Python to PATH » pendant l'installation.

**Le plus simple (Windows) : `setup.bat`**
Extrais le zip (clic droit → « Extraire tout »), ouvre le dossier `cvjuste` et double-clique sur `setup.bat`. Il installe Python si besoin, crée l'application et met une icône « CV Juste » sur le bureau et dans le menu Démarrer. Compte 5 à 10 minutes la première fois. Il faut une connexion Internet.

**Lancer directement**
- Windows : double-clic sur `lancer_windows.bat`
- macOS : dans le Terminal, `chmod +x lancer_macos.command build_macos.sh` une fois, puis double-clic sur `lancer_macos.command`

Le premier lancement installe les dépendances (quelques minutes).

**Créer une vraie application**
- Windows : `build_windows.bat` → `dist\CV Juste\CV Juste.exe`
- macOS : `./build_macos.sh` → `dist/CV Juste.app`

Chaque système doit être compilé sur lui-même : on ne peut pas créer le `.exe` depuis un Mac, ni l'inverse.

## Choisir le moteur d'IA (Réglages)

Fournisseurs disponibles : **Claude**, **OpenAI (ChatGPT)**, **Google Gemini**, **Mistral**, **DeepSeek**, **OpenRouter** (une clé pour des centaines de modèles), **Groq**, **Ollama** (local) et tout **serveur compatible OpenAI** (LM Studio, vLLM…). Choisis le fournisseur, colle ta clé, puis clique sur « Lister les modèles » pour voir ceux de ton compte. Chaque clé est gardée séparément dans le trousseau du système.


**API Claude** : meilleure qualité d'écriture. Crée une clé sur [console.anthropic.com](https://console.anthropic.com), colle-la dans Réglages. Elle est rangée dans le trousseau du système (Gestionnaire d'identification sous Windows, Trousseau sous macOS). Une réécriture coûte en général quelques centimes avec Sonnet.

**Ollama (local, gratuit)** : installe [Ollama](https://ollama.com), puis un modèle, par exemple :
```
ollama pull qwen3:14b
```
Dans Réglages, choisis Ollama puis « Lister mes modèles ». Il faut un modèle d'au moins 12 à 14 milliards de paramètres et environ 16 Go de RAM. Les petits modèles suivent mal les consignes anti-slop et produisent du JSON instable.

L'analyse ATS et le détecteur de clichés fonctionnent sans IA.

## Personnaliser

- `cvjuste/core/skills_data.py` : dictionnaire des compétences et de leurs synonymes. Ajoute celles de ton métier.
- `cvjuste/core/antislop.py` : listes des tournures bannies (`SLOP_FR`, `SLOP_EN`).
- `cvjuste/core/rewrite.py` : consignes données à l'IA (`REWRITE_SYSTEM`).

## Données

Tout reste sur ton ordinateur (`%APPDATA%\CVJuste` sous Windows, `~/Library/Application Support/CVJuste` sous macOS), sauf le texte envoyé à l'API Claude si tu choisis ce moteur. Avec Ollama, rien ne sort de ta machine.

## Structure

```
run.py                     point d'entrée
cvjuste/core/parsing.py    lecture PDF / DOCX / TXT et alertes de format
cvjuste/core/ats.py        analyse d'offre et score ATS
cvjuste/core/antislop.py   détecteur de clichés et contrôle des faits
cvjuste/core/llm.py        API Claude et Ollama (bibliothèque standard uniquement)
cvjuste/core/rewrite.py    consignes de réécriture et boucle anti-slop
cvjuste/core/export.py     export DOCX et PDF à une colonne
cvjuste/core/history.py    historique SQLite
cvjuste/ui/                interface PySide6
exemples/                  un CV et une offre pour essayer
```
