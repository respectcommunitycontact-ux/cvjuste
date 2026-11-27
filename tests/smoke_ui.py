"""Test de fumée : ouvre la vraie fenêtre Qt sans écran, simule une analyse et une réécriture."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["APPDATA"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from cvjuste.core import rewrite  # noqa: E402
from cvjuste.core.antislop import analyze_slop  # noqa: E402
from cvjuste.core.ats import analyze_offer, score_cv  # noqa: E402
from cvjuste.core.parsing import read_document  # noqa: E402
from cvjuste.ui.main_window import MainWindow  # noqa: E402
from cvjuste.ui.settings_dialog import SettingsDialog  # noqa: E402
from cvjuste.ui.widgets import init_fonts, stylesheet  # noqa: E402

root = Path(__file__).resolve().parents[1]
app = QApplication([])
app.setStyle("Fusion")
init_fonts()
app.setStyleSheet(stylesheet())
w = MainWindow()
w.show()
w._load_cv(str(root / "exemples" / "cv_exemple.docx"))
w.offer_text.setPlainText((root / "exemples" / "offre_exemple.txt").read_text(encoding="utf-8"))
cv = w.cv_text.toPlainText()
offer = analyze_offer(w.offer_text.toPlainText())
w._analysis_done((offer, score_cv(cv, offer), analyze_slop(cv), ""))
assert w.ats.score > 0
w.missing_chips[0].setChecked(True)
assert w._confirmed()

fake = {"cv": {"name": "Aïcha Bamba", "title": "Data Analyst", "contact": ["a@b.c", "+225 07 00 00 00 00"], "summary": "Analyste de données depuis 2019.",
               "experience": [{"role": "Chargée d'études", "company": "Orange", "location": "Abidjan", "dates": "03/2021 – aujourd'hui", "bullets": ["Requêtes SQL sur la base clients", "Tableaux de bord Power BI"]}],
               "education": [{"degree": "Master", "school": "ENSEA", "dates": "2019", "details": ""}], "skills": [{"category": "Données", "items": ["SQL", "Python"]}],
               "languages": ["Français"], "extra_sections": []},
        "changes": [{"section": "Titre", "before": "Analyste", "after": "Data Analyst", "why": "intitulé"}], "questions": ["As-tu utilisé dbt ?"]}
rewrite.chat_json = lambda *a, **k: fake
r = rewrite.tailor_cv(w.settings, cv, w.offer, w.ats, w._confirmed())
w._tailor_done(r)
for i in range(w.tabs.count()):
    w.tabs.setCurrentIndex(i)
    app.processEvents()
d = SettingsDialog(w.settings, w.runner, w)
for pid in ("openai", "gemini", "mistral", "ollama", "custom", "claude"):
    d.provider.setCurrentIndex(d.provider.findData(pid))
    app.processEvents()
assert d._collect().provider == "claude"
out = Path(tempfile.mkdtemp())
from cvjuste.core.export import export_docx, export_pdf  # noqa: E402
export_docx(r.cv, out / "cv.docx")
export_pdf(r.cv, out / "cv.pdf")
assert read_document(out / "cv.pdf").text
shots = os.environ.get("CAPTURES")
if shots:
    Path(shots).mkdir(parents=True, exist_ok=True)
    w.resize(1280, 800)
    for i in range(w.tabs.count()):
        w.tabs.setCurrentIndex(i)
        for _ in range(5):
            app.processEvents()
        w.grab().save(str(Path(shots) / f"page_{i}.png"))
    w.tabs.setCurrentIndex(3)
    w.result_tabs.setCurrentIndex(1)
    app.processEvents()
    w.grab().save(str(Path(shots) / "page_3_corrections.png"))
    d.resize(620, 640)
    d.show()
    app.processEvents()
    d.grab().save(str(Path(shots) / "reglages.png"))
print("Interface OK, score", w.ats.score, "->", r.ats_after.score)
