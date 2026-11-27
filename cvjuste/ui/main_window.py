"""Fenêtre principale : CV → offre → analyse ATS → CV ajusté → historique."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core import history
from ..core.antislop import analyze_slop
from ..core.ats import ATSResult, OfferInfo, analyze_offer, merge_ai_requirements, score_cv
from ..core.config import APP_NAME, Settings
from ..core.export import export_docx, export_pdf
from ..core.parsing import ParsedDocument, read_document
from ..core.rewrite import TailorResult, extract_offer, tailor_cv
from .settings_dialog import SettingsDialog
from .widgets import BAD, GOOD, MUTED, Runner, ScoreGauge, cv_html, diff_html, score_color

IMPORTANCE_FR = {"must": "exigé", "normal": "cité", "nice": "un plus"}
WHERE_FR = {"experience": "dans une expérience", "skills": "dans les compétences seulement", "ailleurs": "ailleurs dans le CV"}


def hint(text: str) -> QLabel:
    l = QLabel(text)
    l.setWordWrap(True)
    l.setProperty("hint", True)
    return l


def primary(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("primary", True)
    return b


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.runner = Runner()
        self.cv_doc: ParsedDocument | None = None
        self.offer: OfferInfo | None = None
        self.ats: ATSResult | None = None
        self.result: TailorResult | None = None
        self.history_id: int | None = None

        self.setWindowTitle(APP_NAME)
        scr = self.screen().availableGeometry() if self.screen() else None
        if scr is not None:
            self.resize(min(1180, int(scr.width() * 0.95)), min(800, int(scr.height() * 0.92)))
        else:
            self.resize(1180, 760)
        self.setAcceptDrops(True)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_cv_tab(), "1. Mon CV")
        self.tabs.addTab(self._build_offer_tab(), "2. L'offre")
        self.tabs.addTab(self._build_analysis_tab(), "3. Analyse ATS")
        self.tabs.addTab(self._build_tailor_tab(), "4. CV ajusté")
        self.tabs.addTab(self._build_history_tab(), "Historique")
        self.tabs.currentChanged.connect(lambda i: i == 4 and self._load_history())
        self.setCentralWidget(self.tabs)

        tb = self.addToolBar("Principal")
        tb.setMovable(False)
        act = QAction("Réglages", self)
        act.setShortcut(QKeySequence(QKeySequence.StandardKey.Preferences))
        act.triggered.connect(self._open_settings)
        tb.addAction(act)
        self.engine_lbl = QLabel()
        self.engine_lbl.setStyleSheet(f"color:{MUTED};padding-left:12px")
        tb.addWidget(self.engine_lbl)
        self._update_engine_label()
        self.statusBar().showMessage("Commence par charger ton CV (PDF ou DOCX), ou glisse-le dans la fenêtre.")

        if self.settings.last_cv_path and Path(self.settings.last_cv_path).exists():
            self._load_cv(self.settings.last_cv_path, quiet=True)

    # ================================================================ onglet 1 : CV
    def _build_cv_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        b = primary("Charger mon CV…")
        b.clicked.connect(self._pick_cv)
        self.cv_path_lbl = QLabel("Aucun CV chargé")
        self.cv_path_lbl.setStyleSheet(f"color:{MUTED}")
        row.addWidget(b)
        row.addWidget(self.cv_path_lbl, 1)
        lay.addLayout(row)
        lay.addWidget(hint("Voici le texte tel qu'un ATS le lit. S'il est en désordre ou incomplet, c'est ce que verra le logiciel du recruteur. "
                           "Tu peux corriger ce texte ici avant l'analyse : la réécriture partira de cette version."))
        self.cv_warn = QLabel()
        self.cv_warn.setWordWrap(True)
        self.cv_warn.setStyleSheet(f"color:{BAD}")
        lay.addWidget(self.cv_warn)
        self.cv_text = QPlainTextEdit()
        self.cv_text.setPlaceholderText("Le texte extrait de ton CV apparaîtra ici.")
        lay.addWidget(self.cv_text, 1)
        nxt = QPushButton("Étape suivante : l'offre →")
        nxt.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        lay.addWidget(nxt, 0, Qt.AlignRight)
        return w

    def _pick_cv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir un CV", str(Path.home()), "CV (*.pdf *.docx *.txt)")
        if path:
            self._load_cv(path)

    def _load_cv(self, path: str, quiet: bool = False):
        try:
            doc = read_document(path)
        except Exception as e:  # noqa: BLE001
            if not quiet:
                QMessageBox.warning(self, "Lecture impossible", str(e))
            return
        self.cv_doc = doc
        self.cv_text.setPlainText(doc.text)
        self.cv_path_lbl.setText(Path(path).name)
        self.cv_warn.setText("\n".join("⚠ " + x for x in doc.warnings))
        self.settings.last_cv_path = path
        self.settings.save()
        self.statusBar().showMessage(f"CV chargé : {len(doc.text.split())} mots lus. Passe à l'offre.")

    # ================================================================ onglet 2 : offre
    def _build_offer_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        lb = QPushButton("Charger depuis un fichier…")
        lb.clicked.connect(self._pick_offer)
        row.addWidget(QLabel("Colle le texte complet de l'offre :"))
        row.addStretch(1)
        row.addWidget(lb)
        lay.addLayout(row)
        self.offer_text = QPlainTextEdit()
        self.offer_text.setPlaceholderText("Intitulé, missions, profil recherché… Copie toute l'annonce, y compris le titre.")
        lay.addWidget(self.offer_text, 1)
        row2 = QHBoxLayout()
        self.use_ai_offer = QCheckBox("Faire lire l'offre par l'IA aussi (repère mieux ce qui est exigé ou facultatif)")
        self.use_ai_offer.setChecked(self.settings.use_ai_for_offer)
        row2.addWidget(self.use_ai_offer, 1)
        self.analyze_btn = primary("Analyser mon CV pour cette offre")
        self.analyze_btn.clicked.connect(self._analyze)
        row2.addWidget(self.analyze_btn)
        lay.addLayout(row2)
        return w

    def _pick_offer(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir une offre", str(Path.home()), "Offre (*.txt *.pdf *.docx *.md)")
        if path:
            try:
                self.offer_text.setPlainText(read_document(path).text)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, "Lecture impossible", str(e))

    def _analyze(self):
        cv = self.cv_text.toPlainText().strip()
        offer_txt = self.offer_text.toPlainText().strip()
        if len(cv) < 50:
            QMessageBox.information(self, "CV manquant", "Charge d'abord ton CV dans l'onglet 1.")
            self.tabs.setCurrentIndex(0)
            return
        if len(offer_txt) < 80:
            QMessageBox.information(self, "Offre manquante", "Colle le texte complet de l'offre.")
            return
        use_ai = self.use_ai_offer.isChecked()
        self.settings.use_ai_for_offer = use_ai
        self.settings.save()
        warnings = self.cv_doc.warnings if self.cv_doc else []
        settings = self.settings
        self.analyze_btn.setEnabled(False)

        def job(progress):
            progress("Lecture de l'offre…")
            info = analyze_offer(offer_txt)
            ai_note = ""
            if use_ai:
                try:
                    progress("L'IA lit l'offre…")
                    info = merge_ai_requirements(info, extract_offer(settings, offer_txt))
                except Exception as e:  # noqa: BLE001 — l'analyse locale suffit
                    ai_note = f"Lecture IA de l'offre impossible ({str(e).splitlines()[0]}). Analyse locale seulement."
            progress("Calcul du score…")
            return info, score_cv(cv, info, warnings), analyze_slop(cv, info.language), ai_note

        self.runner.run(job, self._analysis_done, self._error, self.statusBar().showMessage)

    def _analysis_done(self, res):
        self.analyze_btn.setEnabled(True)
        self.offer, self.ats, slop, ai_note = res
        self.result = None
        self._show_analysis(slop)
        self.history_id = history.add(self.offer.title, self.offer.company, self.settings.last_cv_path, self.ats.score,
                                      self.offer.text, [r.label for r in self.ats.missing])
        self.tabs.setCurrentIndex(2)
        self.statusBar().showMessage(ai_note or f"Score ATS : {self.ats.score}/100.")
        self._reset_tailor_tab()

    # ================================================================ onglet 3 : analyse
    def _build_analysis_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.gauge = ScoreGauge("score ATS")
        self.slop_gauge = ScoreGauge("naturel")
        top.addWidget(self.gauge)
        top.addWidget(self.slop_gauge)
        self.offer_title_lbl = QLabel("Lance une analyse depuis l'onglet « L'offre ».")
        self.offer_title_lbl.setWordWrap(True)
        self.offer_title_lbl.setStyleSheet("font-size:13pt;font-weight:600")
        col = QVBoxLayout()
        col.addWidget(self.offer_title_lbl)
        col.addWidget(hint("Le score ATS est calculé sur ton ordinateur, de la même façon à chaque fois. Aucun ATS ne publie sa formule : "
                           "prends-le comme un repère, pas comme une note officielle. Le score « naturel » mesure les clichés et les tics d'écriture."))
        self.breakdown = QTableWidget(0, 3)
        self.breakdown.setHorizontalHeaderLabels(["Critère", "Points", "Détail"])
        self.breakdown.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.breakdown.verticalHeader().setVisible(False)
        self.breakdown.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.breakdown.setMinimumHeight(150)
        self.breakdown.setMaximumHeight(210)
        col.addWidget(self.breakdown)
        top.addLayout(col, 1)
        lay.addLayout(top)

        split = QSplitter(Qt.Horizontal)
        gb1 = QGroupBox("Absents du CV : coche ce que tu maîtrises vraiment")
        l1 = QVBoxLayout(gb1)
        self.missing_list = QListWidget()
        l1.addWidget(self.missing_list)
        l1.addWidget(hint("Seuls les éléments cochés pourront être ajoutés au CV. Le reste ne sera jamais inventé."))
        gb2 = QGroupBox("Trouvés dans le CV")
        l2 = QVBoxLayout(gb2)
        self.matched_list = QListWidget()
        l2.addWidget(self.matched_list)
        gb3 = QGroupBox("Recommandations et tournures à revoir")
        l3 = QVBoxLayout(gb3)
        self.recos = QTextBrowser()
        l3.addWidget(self.recos)
        split.addWidget(gb1)
        split.addWidget(gb2)
        split.addWidget(gb3)
        split.setSizes([330, 260, 520])
        lay.addWidget(split, 1)

        self.to_tailor_btn = primary("Ajuster mon CV pour cette offre →")
        self.to_tailor_btn.setEnabled(False)
        self.to_tailor_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(3))
        lay.addWidget(self.to_tailor_btn, 0, Qt.AlignRight)
        return w

    def _show_analysis(self, slop):
        a, o = self.ats, self.offer
        self.gauge.set_score(a.score)
        self.slop_gauge.set_score(slop.score)
        years = f" · {o.years_required} an(s) d'expérience demandé(s)" if o.years_required else ""
        self.offer_title_lbl.setText(f"{o.title or 'Offre sans titre'}{(' · ' + o.company) if o.company else ''}{years}")

        self.breakdown.setRowCount(len(a.lines))
        for i, l in enumerate(a.lines):
            self.breakdown.setItem(i, 0, QTableWidgetItem(l.label))
            it = QTableWidgetItem(f"{l.points:.0f} / {l.maximum:.0f}")
            it.setForeground(_qcolor(score_color(100 * l.points / l.maximum if l.maximum else 100)))
            self.breakdown.setItem(i, 1, it)
            self.breakdown.setItem(i, 2, QTableWidgetItem(l.detail))
        self.breakdown.resizeColumnsToContents()
        self.breakdown.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)

        self.missing_list.clear()
        for r in a.missing:
            it = QListWidgetItem(f"{r.label}  ({IMPORTANCE_FR[r.importance]})")
            it.setData(Qt.UserRole, r.label)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.missing_list.addItem(it)
        self.matched_list.clear()
        for r in a.matched:
            self.matched_list.addItem(f"✓ {r.label}  ({WHERE_FR.get(r.where, '')})")

        parts = []
        if a.recommendations:
            parts.append("<b>À corriger pour l'ATS</b><ul>" + "".join(f"<li>{_e(x)}</li>" for x in a.recommendations) + "</ul>")
        if slop.findings or slop.style_notes:
            parts.append("<b>Tournures qui sonnent creux</b><ul>")
            for f in slop.findings[:25]:
                parts.append(f"<li><span style='color:{BAD}'>« {_e(f.match)} »</span> : {_e(f.reason)}. <i>{_e(f.suggestion)}</i></li>")
            parts += [f"<li>{_e(n)}</li>" for n in slop.style_notes]
            parts.append("</ul>")
        else:
            parts.append(f"<p style='color:{GOOD}'>Aucun cliché repéré dans ton CV.</p>")
        self.recos.setHtml("".join(parts))
        self.to_tailor_btn.setEnabled(True)

    def _confirmed(self) -> list[str]:
        out = []
        for i in range(self.missing_list.count()):
            it = self.missing_list.item(i)
            if it.checkState() == Qt.Checked:
                out.append(it.data(Qt.UserRole))
        return out

    # ================================================================ onglet 4 : CV ajusté
    def _build_tailor_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.before_gauge = ScoreGauge("avant")
        self.after_gauge = ScoreGauge("après")
        self.nat_gauge = ScoreGauge("naturel")
        for g in (self.before_gauge, self.after_gauge, self.nat_gauge):
            top.addWidget(g)
        ctrl = QVBoxLayout()
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Intensité :"))
        self.strength = QComboBox()
        self.strength.addItem("Légère : je garde presque tout", "legere")
        self.strength.addItem("Modérée : je reformule le vague", "moderee")
        self.strength.addItem("Forte : je réécris tout, mêmes faits", "forte")
        self.strength.setCurrentIndex(max(0, self.strength.findData(self.settings.rewrite_strength)))
        r1.addWidget(self.strength, 1)
        self.gen_btn = primary("Générer le CV ajusté")
        self.gen_btn.clicked.connect(self._generate)
        r1.addWidget(self.gen_btn)
        ctrl.addLayout(r1)
        ctrl.addWidget(QLabel("Faits vrais à pouvoir utiliser (réponses aux questions, chiffres oubliés, projets…) :"))
        self.notes = QPlainTextEdit(self.settings.candidate_notes)
        self.notes.setPlaceholderText("Ex. : 40 rapports par mois automatisés. Formation dbt suivie en 2025, utilisé sur un projet interne.")
        self.notes.setFixedHeight(80)
        ctrl.addWidget(self.notes)
        self.tailor_status = hint("")
        ctrl.addWidget(self.tailor_status)
        top.addLayout(ctrl, 1)
        lay.addLayout(top)

        self.result_tabs = QTabWidget()
        self.preview = QTextBrowser()
        self.diff_view = QTextBrowser()
        self.changes_view = QTextBrowser()
        self.questions_view = QTextBrowser()
        self.alerts_view = QTextBrowser()
        self.result_tabs.addTab(self.preview, "Aperçu")
        self.result_tabs.addTab(self.diff_view, "Ce qui a changé")
        self.result_tabs.addTab(self.changes_view, "Pourquoi")
        self.result_tabs.addTab(self.questions_view, "Questions pour toi")
        self.result_tabs.addTab(self.alerts_view, "À vérifier")
        lay.addWidget(self.result_tabs, 1)

        r2 = QHBoxLayout()
        self.copy_btn = QPushButton("Copier le texte")
        self.copy_btn.clicked.connect(lambda: self.result and QGuiApplication.clipboard().setText(self.result.text))
        self.docx_btn = QPushButton("Exporter en Word (.docx)")
        self.docx_btn.clicked.connect(lambda: self._export("docx"))
        self.pdf_btn = primary("Exporter en PDF")
        self.pdf_btn.clicked.connect(lambda: self._export("pdf"))
        r2.addStretch(1)
        for b in (self.copy_btn, self.docx_btn, self.pdf_btn):
            b.setEnabled(False)
            r2.addWidget(b)
        lay.addLayout(r2)
        self._reset_tailor_tab()
        return w

    def _reset_tailor_tab(self):
        self.result = None
        self.before_gauge.set_score(self.ats.score if self.ats else None)
        self.after_gauge.set_score(None)
        self.nat_gauge.set_score(None)
        for v in (self.preview, self.diff_view, self.changes_view, self.questions_view, self.alerts_view):
            v.clear()
        self.preview.setHtml(f"<p style='color:{MUTED}'>Coche dans l'onglet Analyse les compétences que tu as vraiment, "
                             "choisis l'intensité, puis clique sur « Générer le CV ajusté ».</p>")
        for b in (getattr(self, n, None) for n in ("copy_btn", "docx_btn", "pdf_btn")):
            if b:
                b.setEnabled(False)

    def _generate(self):
        if not (self.offer and self.ats):
            QMessageBox.information(self, "Analyse d'abord", "Lance d'abord l'analyse ATS (onglet « L'offre »).")
            return
        self.settings.rewrite_strength = self.strength.currentData()
        self.settings.candidate_notes = self.notes.toPlainText()
        self.settings.save()
        settings = Settings(**{**self.settings.__dict__})
        cv = self.cv_text.toPlainText()
        offer, ats, confirmed = self.offer, self.ats, self._confirmed()
        self.gen_btn.setEnabled(False)
        self.tailor_status.setText("Démarrage…")

        def job(progress):
            return tailor_cv(settings, cv, offer, ats, confirmed, progress)

        def prog(msg):
            self.tailor_status.setText(msg)
            self.statusBar().showMessage(msg)

        self.runner.run(job, self._tailor_done, self._error, prog)

    def _tailor_done(self, r: TailorResult):
        self.gen_btn.setEnabled(True)
        self.result = r
        lang = self.offer.language
        self.after_gauge.set_score(r.ats_after.score)
        self.nat_gauge.set_score(r.slop.score)
        self.preview.setHtml(cv_html(r.cv, lang))
        self.diff_view.setHtml(diff_html(self.cv_text.toPlainText(), r.text))

        ch = ["<ul>"]
        for c in r.changes:
            ch.append(f"<li><b>{_e(c.get('section', ''))}</b> : {_e(c.get('why', ''))}"
                      + (f"<br><span style='color:{BAD}'>avant :</span> {_e(c.get('before', ''))}" if c.get("before") else "")
                      + (f"<br><span style='color:{GOOD}'>après :</span> {_e(c.get('after', ''))}" if c.get("after") else "") + "</li>")
        ch.append("</ul>")
        ch.append(f"<p style='color:{MUTED}'>" + "<br>".join(_e(x) for x in r.log) + "</p>")
        self.changes_view.setHtml("".join(ch))

        q = ["<p>Si la réponse est oui, écris le fait dans « Faits vrais à pouvoir utiliser » puis régénère. Sinon, ignore la question.</p><ol>"]
        q += [f"<li>{_e(x)}</li>" for x in r.questions]
        q.append("</ol>")
        self.questions_view.setHtml("".join(q))

        al = []
        if r.fact_alerts:
            al.append(f"<p><b style='color:{BAD}'>Éléments absents de ton CV d'origine.</b> Vérifie chacun avant d'envoyer : "
                      "un recruteur peut te poser la question en entretien.</p><ul>")
            al += [f"<li>{_e(x)}</li>" for x in r.fact_alerts]
            al.append("</ul>")
        else:
            al.append(f"<p style='color:{GOOD}'>Aucun chiffre, nom ou compétence nouveau par rapport à ton CV et à tes notes.</p>")
        if r.slop.findings or r.slop.style_notes:
            al.append("<p><b>Tournures restantes à reprendre à la main :</b></p><ul>")
            al += [f"<li>« {_e(f.match)} » : {_e(f.reason)}</li>" for f in r.slop.findings]
            al += [f"<li>{_e(n)}</li>" for n in r.slop.style_notes]
            al.append("</ul>")
        self.alerts_view.setHtml("".join(al))
        if r.fact_alerts:
            self.result_tabs.setTabText(4, f"À vérifier ({len(r.fact_alerts)})")
            self.result_tabs.setCurrentIndex(4)
        else:
            self.result_tabs.setTabText(4, "À vérifier")
            self.result_tabs.setCurrentIndex(0)

        for b in (self.copy_btn, self.docx_btn, self.pdf_btn):
            b.setEnabled(True)
        delta = r.ats_after.score - r.ats_before.score
        msg = f"Score ATS {r.ats_before.score} → {r.ats_after.score} ({'+' if delta >= 0 else ''}{delta}). Naturel : {r.slop.score}/100."
        self.tailor_status.setText(msg)
        self.statusBar().showMessage(msg)
        if self.history_id:
            history.set_tailored(self.history_id, r.ats_after.score, r.cv)

    def _export(self, kind: str):
        if not self.result:
            return
        name = (self.result.cv.get("name") or "CV").replace(" ", "_")
        target = (self.offer.title or "offre").split("(")[0].strip().replace(" ", "_").replace("/", "-")[:40]
        default = str(Path.home() / f"CV_{name}_{target}.{kind}")
        filt = "Word (*.docx)" if kind == "docx" else "PDF (*.pdf)"
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", default, filt)
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        try:
            (export_docx if kind == "docx" else export_pdf)(self.result.cv, path, self.offer.language)
            # Relecture du fichier produit : on vérifie qu'un ATS en extrait bien le texte
            check = read_document(path)
            sc = score_cv(check.text, self.offer, check.warnings).score
            self.statusBar().showMessage(f"Exporté : {path} · relu comme un ATS : {sc}/100")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Export impossible", str(e))

    # ================================================================ historique
    def _build_history_tab(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        self.hist = QTableWidget(0, 5)
        self.hist.setHorizontalHeaderLabels(["Date", "Poste", "Entreprise", "Avant", "Après"])
        self.hist.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.hist.verticalHeader().setVisible(False)
        self.hist.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.hist.setEditTriggers(QAbstractItemView.NoEditTriggers)
        left.addWidget(self.hist, 1)
        row = QHBoxLayout()
        reload_btn = QPushButton("Rouvrir cette offre")
        reload_btn.clicked.connect(self._reopen_offer)
        del_btn = QPushButton("Supprimer")
        del_btn.clicked.connect(self._delete_history)
        row.addStretch(1)
        row.addWidget(reload_btn)
        row.addWidget(del_btn)
        left.addLayout(row)
        lay.addLayout(left, 3)
        gb = QGroupBox("Ce qui te manque le plus souvent")
        gl = QVBoxLayout(gb)
        gl.addWidget(hint("Compétences absentes de ton CV, comptées sur toutes les offres analysées. Si l'une revient souvent, "
                          "c'est peut-être la prochaine chose à apprendre, ou une expérience que ton CV ne met pas en avant."))
        self.gaps = QListWidget()
        gl.addWidget(self.gaps)
        lay.addWidget(gb, 2)
        return w

    def _load_history(self):
        rows = history.all_rows()
        self.hist.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["created"], r["title"] or "", r["company"] or "", str(r["score_before"] or ""), str(r["score_after"] or "–")]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 0:
                    it.setData(Qt.UserRole, r["id"])
                if j in (3, 4) and v.isdigit():
                    it.setForeground(_qcolor(score_color(int(v))))
                self.hist.setItem(i, j, it)
        self.gaps.clear()
        for label, n in history.missing_skills_stats():
            self.gaps.addItem(f"{label}  ·  {n} offre(s)")

    def _selected_history_id(self) -> int | None:
        rows = self.hist.selectionModel().selectedRows()
        return self.hist.item(rows[0].row(), 0).data(Qt.UserRole) if rows else None

    def _reopen_offer(self):
        rid = self._selected_history_id()
        r = history.get(rid) if rid else None
        if not r:
            return
        self.offer_text.setPlainText(r["offer_text"] or "")
        self.tabs.setCurrentIndex(1)
        if r.get("tailored_cv"):
            try:
                cv = json.loads(r["tailored_cv"])
                self.statusBar().showMessage(f"Offre rouverte. Le CV ajusté de l'époque pour {cv.get('name', '')} est conservé dans l'historique ; relance l'analyse pour le régénérer.")
            except Exception:
                pass

    def _delete_history(self):
        rid = self._selected_history_id()
        if rid and QMessageBox.question(self, "Supprimer", "Supprimer cette analyse de l'historique ?") == QMessageBox.Yes:
            history.delete(rid)
            self._load_history()

    # ================================================================ divers
    def _open_settings(self):
        if SettingsDialog(self.settings, self.runner, self).exec():
            self._update_engine_label()

    def _update_engine_label(self):
        s = self.settings
        self.engine_lbl.setText(f"Moteur : Claude ({s.claude_model})" if s.provider == "claude" else f"Moteur : Ollama ({s.ollama_model})")

    def _error(self, msg: str):
        self.analyze_btn.setEnabled(True)
        self.gen_btn.setEnabled(True)
        self.tailor_status.setText("")
        self.statusBar().showMessage("Erreur.")
        QMessageBox.warning(self, "Oups", msg)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            p = url.toLocalFile()
            if p.lower().endswith((".pdf", ".docx")) and self.tabs.currentIndex() != 1:
                self._load_cv(p)
                self.tabs.setCurrentIndex(0)
            elif p.lower().endswith((".txt", ".md", ".pdf", ".docx")):
                try:
                    self.offer_text.setPlainText(read_document(p).text)
                    self.tabs.setCurrentIndex(1)
                except Exception as ex:  # noqa: BLE001
                    QMessageBox.warning(self, "Lecture impossible", str(ex))
            break


def _e(s) -> str:
    import html

    return html.escape(str(s))


def _qcolor(hex_: str):
    from PySide6.QtGui import QColor

    return QColor(hex_)
