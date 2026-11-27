"""Fenêtre principale : CV → offre → analyse ATS → CV ajusté → historique."""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core import history
from ..core.antislop import analyze_slop
from ..core.ats import ATSResult, OfferInfo, analyze_offer, merge_ai_requirements, score_cv
from ..core.config import APP_NAME, Settings
from ..core.export import export_docx, export_pdf
from ..core.parsing import ParsedDocument, read_document
from ..core.rewrite import TailorResult, extract_offer, tailor_cv
from .settings_dialog import SettingsDialog
from .widgets import (
    AMBER, GRAPHITE, GREEN, INK, MARKER, MARKER_SOFT, PEN, RED, Banner, BarRow, FlowLayout, NavItem, Runner,
    ScoreMeter, Segmented, chip, cv_html, diff_html, hint, label, link_button, primary, score_color, sheet,
)

IMPORTANCE_FR = {"must": "exigé", "normal": "cité dans l'offre", "nice": "présenté comme un plus"}
WHERE_FR = {"experience": "montré dans une expérience", "skills": "seulement listé dans les compétences", "ailleurs": "présent dans le CV"}
STRENGTH_HINT = {
    "legere": "Garde presque tout mot pour mot. Change le titre, le profil, l'ordre et quelques termes.",
    "moderee": "Garde les lignes déjà concrètes, reformule seulement ce qui est vague.",
    "forte": "Réécrit toutes les lignes, avec exactement les mêmes faits.",
}


def _e(s) -> str:
    return html.escape(str(s))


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
        self.missing_chips: list[QPushButton] = []

        self.setWindowTitle(APP_NAME)
        scr = self.screen().availableGeometry() if self.screen() else None
        if scr is not None:
            self.resize(min(1240, int(scr.width() * 0.95)), min(820, int(scr.height() * 0.92)))
        else:
            self.resize(1240, 780)
        self.setAcceptDrops(True)

        desk = QWidget()
        desk.setObjectName("desk")
        root = QHBoxLayout(desk)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setTextVisible(False)
        self.busy.setFixedHeight(3)
        self.busy.setVisible(False)
        right.addWidget(self.busy)
        self.tabs = QStackedWidget()
        self.tabs.addWidget(self._build_cv_tab())
        self.tabs.addWidget(self._build_offer_tab())
        self.tabs.addWidget(self._build_analysis_tab())
        self.tabs.addWidget(self._build_tailor_tab())
        self.tabs.addWidget(self._build_history_tab())
        self.tabs.currentChanged.connect(self._on_page)
        right.addWidget(self.tabs, 1)
        root.addLayout(right, 1)
        self.setCentralWidget(desk)

        act = QAction("Réglages", self)
        act.setShortcut(QKeySequence(QKeySequence.StandardKey.Preferences))
        act.triggered.connect(self._open_settings)
        self.addAction(act)
        self._update_engine_label()
        self._on_page(0)
        self.statusBar().showMessage("Dépose ton CV pour commencer.")

        if self.settings.last_cv_path and Path(self.settings.last_cv_path).exists():
            self._load_cv(self.settings.last_cv_path, quiet=True)

    # ================================================================ structure
    def _build_sidebar(self) -> QWidget:
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(236)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 26, 0, 18)
        lay.setSpacing(2)
        brand = QVBoxLayout()
        brand.setContentsMargins(20, 0, 16, 22)
        brand.setSpacing(2)
        brand.addWidget(label("CV Juste", "wordmark"))
        brand.addWidget(label("Lisible par les logiciels de tri. Écrit comme toi.", "tagline"))
        lay.addLayout(brand)

        self.nav: list[NavItem] = []
        for i, (num, title, state) in enumerate([
            ("1", "Mon CV", "à déposer"), ("2", "L'offre", "à coller"), ("3", "Analyse", "en attente"),
            ("4", "CV ajusté", "en attente"), ("", "Historique", ""),
        ]):
            if i == 4:
                sep = QFrame()
                sep.setFixedHeight(1)
                sep.setStyleSheet("background:#D5DAE3; margin: 10px 18px;")
                lay.addSpacing(8)
                lay.addWidget(sep)
                lay.addSpacing(8)
            item = NavItem(num, title, state)
            item.clicked.connect(lambda i=i: self.tabs.setCurrentIndex(i))
            self.nav.append(item)
            lay.addWidget(item)
        lay.addStretch(1)

        foot = QVBoxLayout()
        foot.setContentsMargins(20, 0, 16, 0)
        foot.setSpacing(4)
        self.engine_lbl = label("", "navstate")
        foot.addWidget(self.engine_lbl)
        b = link_button("Réglages du moteur d'IA")
        b.setStyleSheet("text-align:left; padding-left:0;")
        b.clicked.connect(self._open_settings)
        foot.addWidget(b, 0, Qt.AlignLeft)
        lay.addLayout(foot)
        return side

    def _page(self, title: str, sub: str) -> tuple[QScrollArea, QVBoxLayout, QLabel]:
        area = QScrollArea()
        area.setWidgetResizable(True)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(30, 28, 30, 28)
        lay.setSpacing(16)
        head = QVBoxLayout()
        head.setSpacing(4)
        head.addWidget(label(title, "h1"))
        sub_lbl = label(sub, "sub")
        head.addWidget(sub_lbl)
        lay.addLayout(head)
        area.setWidget(body)
        return area, lay, sub_lbl

    def _on_page(self, i: int):
        for j, it in enumerate(self.nav):
            it.set_active(j == i)
        if i == 4:
            self._load_history()

    def _set_busy(self, on: bool, msg: str = ""):
        self.busy.setVisible(on)
        if msg:
            self.statusBar().showMessage(msg)

    # ================================================================ 1. CV
    def _build_cv_tab(self) -> QWidget:
        area, lay, _ = self._page("Mon CV", "Ton CV tel qu'un logiciel de recrutement le lit, avant toute analyse.")

        drop, dl = sheet()
        drop.setStyleSheet("#sheet { border: 1.5px dashed #AEB5C2; }")
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(4)
        self.cv_title = label("Dépose ton CV ici", "h2")
        self.cv_meta = hint("Fichier PDF ou Word (.docx). Tu peux aussi le glisser n'importe où dans la fenêtre.")
        col.addWidget(self.cv_title)
        col.addWidget(self.cv_meta)
        row.addLayout(col, 1)
        self.pick_btn = primary("Choisir un fichier")
        self.pick_btn.clicked.connect(self._pick_cv)
        row.addWidget(self.pick_btn, 0, Qt.AlignVCenter)
        dl.addLayout(row)
        lay.addWidget(drop)

        self.cv_banners = QVBoxLayout()
        self.cv_banners.setSpacing(6)
        lay.addLayout(self.cv_banners)

        s, sl = sheet()
        sl.addWidget(label("Texte extrait", "h2"))
        sl.addWidget(hint("Si l'ordre est mélangé ou si des lignes manquent, c'est ce que verra le recruteur. Corrige ici au besoin : la réécriture partira de ce texte."))
        self.cv_text = QPlainTextEdit()
        self.cv_text.setPlaceholderText("Le texte de ton CV apparaîtra ici.")
        self.cv_text.setMinimumHeight(340)
        sl.addWidget(self.cv_text)
        lay.addWidget(s, 1)

        nxt = primary("Continuer avec l'offre")
        nxt.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        lay.addWidget(nxt, 0, Qt.AlignRight)
        return area

    def _pick_cv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir un CV", str(Path.home()), "CV (*.pdf *.docx *.txt)")
        if path:
            self._load_cv(path)

    def _clear_layout(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _load_cv(self, path: str, quiet: bool = False):
        try:
            doc = read_document(path)
        except Exception as e:  # noqa: BLE001
            if not quiet:
                QMessageBox.warning(self, "Lecture impossible", str(e))
            return
        self.cv_doc = doc
        self.cv_text.setPlainText(doc.text)
        words = len(doc.text.split())
        self.cv_title.setText(Path(path).name)
        pages = f", {doc.page_count} page(s)" if doc.page_count else ""
        self.cv_meta.setText(f"{words} mots lus{pages}. Aucun souci de lecture repéré." if not doc.warnings else f"{words} mots lus{pages}.")
        self.pick_btn.setText("Changer de fichier")
        self.pick_btn.setProperty("primary", False)
        self.pick_btn.style().unpolish(self.pick_btn)
        self.pick_btn.style().polish(self.pick_btn)
        self._clear_layout(self.cv_banners)
        for w in doc.warnings:
            self.cv_banners.addWidget(Banner(w, "warn"))
        self.nav[0].set_state(Path(path).name)
        self.settings.last_cv_path = path
        self.settings.save()
        self.statusBar().showMessage(f"CV chargé : {words} mots. Étape suivante : l'offre.")

    # ================================================================ 2. offre
    def _build_offer_tab(self) -> QWidget:
        area, lay, _ = self._page("L'offre", "Colle l'annonce en entier, titre compris : c'est elle qui fixe les mots-clés.")
        s, sl = sheet()
        top = QHBoxLayout()
        top.addWidget(label("Texte de l'annonce", "h2"), 1)
        imp = QPushButton("Importer un fichier")
        imp.clicked.connect(self._pick_offer)
        top.addWidget(imp)
        sl.addLayout(top)
        self.offer_text = QPlainTextEdit()
        self.offer_text.setPlaceholderText("Data Analyst H/F – CDI\n\nVos missions\n…\n\nProfil recherché\n…")
        self.offer_text.setMinimumHeight(380)
        self.offer_text.textChanged.connect(self._offer_count)
        sl.addWidget(self.offer_text)
        self.offer_count = hint("")
        sl.addWidget(self.offer_count)
        lay.addWidget(s, 1)

        row = QHBoxLayout()
        self.use_ai_offer = QCheckBox("Faire aussi lire l'offre par l'IA, qui distingue mieux l'exigé du facultatif")
        self.use_ai_offer.setChecked(self.settings.use_ai_for_offer)
        row.addWidget(self.use_ai_offer, 1)
        self.analyze_btn = primary("Analyser mon CV")
        self.analyze_btn.clicked.connect(self._analyze)
        row.addWidget(self.analyze_btn)
        lay.addLayout(row)
        return area

    def _offer_count(self):
        n = len(self.offer_text.toPlainText().split())
        self.offer_count.setText(f"{n} mots" if n else "")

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
            QMessageBox.information(self, "CV manquant", "Dépose d'abord ton CV à l'étape 1.")
            self.tabs.setCurrentIndex(0)
            return
        if len(offer_txt) < 80:
            QMessageBox.information(self, "Offre trop courte", "Colle le texte complet de l'annonce, titre et profil recherché compris.")
            return
        use_ai = self.use_ai_offer.isChecked()
        self.settings.use_ai_for_offer = use_ai
        self.settings.save()
        warnings = self.cv_doc.warnings if self.cv_doc else []
        settings = self.settings
        self.analyze_btn.setEnabled(False)
        self._set_busy(True, "Analyse en cours…")

        def job(progress):
            progress("Lecture de l'offre…")
            info = analyze_offer(offer_txt)
            ai_note = ""
            if use_ai:
                try:
                    progress("L'IA lit l'offre…")
                    info = merge_ai_requirements(info, extract_offer(settings, offer_txt))
                except Exception as e:  # noqa: BLE001 — l'analyse locale suffit
                    ai_note = f"Lecture de l'offre par l'IA impossible ({str(e).splitlines()[0]}). Analyse locale seulement."
            progress("Calcul du score…")
            return info, score_cv(cv, info, warnings), analyze_slop(cv, info.language), ai_note

        self.runner.run(job, self._analysis_done, self._error, self.statusBar().showMessage)

    def _analysis_done(self, res):
        self.analyze_btn.setEnabled(True)
        self._set_busy(False)
        self.offer, self.ats, slop, ai_note = res
        self.result = None
        self._show_analysis(slop, ai_note)
        self.history_id = history.add(self.offer.title, self.offer.company, self.settings.last_cv_path, self.ats.score,
                                      self.offer.text, [r.label for r in self.ats.missing])
        self.nav[1].set_state(self.offer.title or "offre analysée")
        self.nav[2].set_state(f"{self.ats.score}/100")
        self.nav[3].set_state("prêt à générer")
        self.tabs.setCurrentIndex(2)
        self.statusBar().showMessage(f"Score ATS : {self.ats.score}/100.")
        self._reset_tailor_tab()

    # ================================================================ 3. analyse
    def _build_analysis_tab(self) -> QWidget:
        area, lay, self.offer_title_lbl = self._page("Analyse", "Lance l'analyse depuis l'étape 2 pour voir ton score.")
        self.analysis_empty = Banner("Rien à afficher pour l'instant. Dépose ton CV, colle une offre, puis clique sur « Analyser mon CV ».", "info")
        lay.addWidget(self.analysis_empty)

        self.analysis_body = QWidget()
        body = QVBoxLayout(self.analysis_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(16)

        self.ai_note = Banner("", "warn")
        self.ai_note.setVisible(False)
        body.addWidget(self.ai_note)

        top = QHBoxLayout()
        top.setSpacing(16)
        s1, l1 = sheet()
        self.gauge = ScoreMeter("Score ATS")
        self.slop_gauge = ScoreMeter("Écriture naturelle")
        l1.addWidget(self.gauge)
        l1.addSpacing(6)
        l1.addWidget(self.slop_gauge)
        l1.addStretch(1)
        s1.setFixedWidth(290)
        top.addWidget(s1)
        s2, l2 = sheet()
        l2.addWidget(label("Détail du score", "h2"))
        self.breakdown_box = QVBoxLayout()
        self.breakdown_box.setSpacing(8)
        l2.addLayout(self.breakdown_box)
        l2.addStretch(1)
        l2.addWidget(hint("Calculé sur ton ordinateur, toujours de la même façon. Aucun ATS ne publie sa formule : c'est un repère, pas une note officielle."))
        top.addWidget(s2, 1)
        body.addLayout(top)

        s3, l3 = sheet()
        l3.addWidget(label("Mots-clés de l'offre", "h2"))
        legend = QLabel(
            f"<span style='background:{MARKER_SOFT};border-bottom:2px solid {MARKER};padding:1px 4px'>surligné</span> présent dans ton CV &nbsp;&nbsp; "
            f"<span style='color:{AMBER}'>contour jaune</span> seulement listé, jamais montré &nbsp;&nbsp; "
            f"<span style='color:{RED}'>rouge</span> exigé mais absent &nbsp;&nbsp; "
            f"<span style='color:{GRAPHITE}'>pointillés</span> absent")
        legend.setProperty("hint", True)
        legend.setWordWrap(True)
        l3.addWidget(legend)
        l3.addSpacing(4)
        l3.addWidget(label("Absents de ton CV. Clique ceux que tu maîtrises vraiment : seuls ceux-là pourront être ajoutés.", ""))
        self.missing_host = QWidget()
        self.missing_flow = FlowLayout(self.missing_host)
        l3.addWidget(self.missing_host)
        l3.addSpacing(6)
        l3.addWidget(label("Déjà dans ton CV", ""))
        self.found_host = QWidget()
        self.found_flow = FlowLayout(self.found_host)
        l3.addWidget(self.found_host)
        body.addWidget(s3)

        s4, l4 = sheet()
        l4.addWidget(label("À corriger", "h2"))
        self.recos_box = QVBoxLayout()
        self.recos_box.setSpacing(10)
        l4.addLayout(self.recos_box)
        body.addWidget(s4)

        self.to_tailor_btn = primary("Ajuster mon CV pour cette offre")
        self.to_tailor_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(3))
        body.addWidget(self.to_tailor_btn, 0, Qt.AlignRight)

        self.analysis_body.setVisible(False)
        lay.addWidget(self.analysis_body)
        lay.addStretch(1)
        return area

    def _reco_row(self, html_text: str, color: str) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        mark = QFrame()
        mark.setFixedSize(4, 18)
        mark.setStyleSheet(f"background:{color}; border-radius:2px;")
        h.addWidget(mark, 0, Qt.AlignTop)
        t = QLabel(html_text)
        t.setWordWrap(True)
        t.setTextFormat(Qt.RichText)
        h.addWidget(t, 1)
        return w

    def _show_analysis(self, slop, ai_note: str = ""):
        a, o = self.ats, self.offer
        self.analysis_empty.setVisible(False)
        self.analysis_body.setVisible(True)
        self.ai_note.setText(ai_note)
        self.ai_note.setVisible(bool(ai_note))
        self.gauge.set_score(a.score)
        self.slop_gauge.set_score(slop.score)
        parts = [o.title or "Offre sans titre"]
        if o.company:
            parts.append(o.company)
        if o.years_required:
            parts.append(f"{o.years_required} an(s) d'expérience demandé(s)")
        self.offer_title_lbl.setText(", ".join(parts))

        self._clear_layout(self.breakdown_box)
        for l in a.lines:
            self.breakdown_box.addWidget(BarRow(l.label, l.points, l.maximum, l.detail))

        self.missing_flow.clear()
        self.missing_chips = []
        for r in a.missing:
            kind = "must" if r.importance == "must" else "missing"
            c = chip(r.label, kind, checkable=True, tooltip=f"{IMPORTANCE_FR[r.importance]}. Clique si tu le maîtrises vraiment.")
            c.setProperty("skill", r.label)
            self.missing_flow.addWidget(c)
            self.missing_chips.append(c)
        if not a.missing:
            self.missing_flow.addWidget(label("Aucun : ton CV couvre tous les mots-clés repérés.", ""))
        self.found_flow.clear()
        for r in a.matched:
            self.found_flow.addWidget(chip(r.label, "thin" if r.where == "skills" else "found", tooltip=WHERE_FR.get(r.where, "")))
        self.missing_host.updateGeometry()
        self.found_host.updateGeometry()

        self._clear_layout(self.recos_box)
        for x in a.recommendations:
            self.recos_box.addWidget(self._reco_row(_e(x), AMBER))
        for f in slop.findings[:20]:
            self.recos_box.addWidget(self._reco_row(
                f"<span style='color:{RED};text-decoration:line-through'>{_e(f.match)}</span>&nbsp; {_e(f.reason[0].upper() + f.reason[1:])}. "
                f"<span style='color:{GRAPHITE}'>{_e(f.suggestion[0].upper() + f.suggestion[1:])}.</span>", RED))
        for n in slop.style_notes:
            self.recos_box.addWidget(self._reco_row(_e(n), RED))
        if not a.recommendations and not slop.findings and not slop.style_notes:
            self.recos_box.addWidget(self._reco_row("Rien à signaler : ton CV est lisible et sans cliché repéré.", GREEN))

    def _confirmed(self) -> list[str]:
        return [c.property("skill") for c in self.missing_chips if c.isChecked()]

    # ================================================================ 4. CV ajusté
    def _build_tailor_tab(self) -> QWidget:
        area, lay, _ = self._page("CV ajusté", "L'IA adapte ton CV à l'offre sans rien inventer, puis chaque version est relue contre les clichés.")

        s, sl = sheet()
        r = QHBoxLayout()
        r.setSpacing(14)
        r.addWidget(label("Intensité", "h2"), 0)
        self.strength = Segmented([("legere", "Légère"), ("moderee", "Modérée"), ("forte", "Forte")], self.settings.rewrite_strength)
        self.strength.changed.connect(lambda k: self.strength_hint.setText(STRENGTH_HINT[k]))
        r.addWidget(self.strength)
        r.addStretch(1)
        sl.addLayout(r)
        self.strength_hint = hint(STRENGTH_HINT.get(self.strength.value(), ""))
        sl.addWidget(self.strength_hint)
        sl.addSpacing(4)
        sl.addWidget(label("Faits vrais que l'IA peut utiliser", "h2"))
        sl.addWidget(hint("Chiffres oubliés, projets, réponses aux questions de l'IA. Rien d'autre ne sera ajouté à ton CV."))
        self.notes = QPlainTextEdit(self.settings.candidate_notes)
        self.notes.setPlaceholderText("40 rapports par mois automatisés avec Python. Formation dbt suivie en 2025.")
        self.notes.setFixedHeight(76)
        sl.addWidget(self.notes)
        g = QHBoxLayout()
        self.tailor_status = hint("")
        g.addWidget(self.tailor_status, 1)
        self.gen_btn = primary("Générer le CV ajusté")
        self.gen_btn.clicked.connect(self._generate)
        g.addWidget(self.gen_btn)
        sl.addLayout(g)
        lay.addWidget(s)

        self.tailor_body = QWidget()
        tb = QVBoxLayout(self.tailor_body)
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(16)
        m, ml = sheet()
        row = QHBoxLayout()
        row.setSpacing(28)
        self.before_gauge = ScoreMeter("Score ATS avant")
        self.after_gauge = ScoreMeter("Score ATS après")
        self.nat_gauge = ScoreMeter("Écriture naturelle")
        for gw in (self.before_gauge, self.after_gauge, self.nat_gauge):
            row.addWidget(gw, 1)
        ml.addLayout(row)
        tb.addWidget(m)

        rs, rl = sheet()
        self.result_tabs = QTabWidget()
        self.result_tabs.setDocumentMode(True)
        self.preview, self.diff_view, self.changes_view, self.questions_view, self.alerts_view = (QTextBrowser() for _ in range(5))
        for v, name in ((self.preview, "Aperçu"), (self.diff_view, "Corrections"), (self.changes_view, "Pourquoi"),
                        (self.questions_view, "Questions pour toi"), (self.alerts_view, "À vérifier")):
            v.setObjectName("plain")
            v.setOpenExternalLinks(False)
            v.setMinimumHeight(430)
            self.result_tabs.addTab(v, name)
        rl.addWidget(self.result_tabs)
        tb.addWidget(rs)

        ex = QHBoxLayout()
        ex.addStretch(1)
        self.copy_btn = QPushButton("Copier le texte")
        self.copy_btn.clicked.connect(lambda: self.result and QGuiApplication.clipboard().setText(self.result.text))
        self.docx_btn = QPushButton("Exporter en Word")
        self.docx_btn.clicked.connect(lambda: self._export("docx"))
        self.pdf_btn = primary("Exporter en PDF")
        self.pdf_btn.clicked.connect(lambda: self._export("pdf"))
        for b in (self.copy_btn, self.docx_btn, self.pdf_btn):
            ex.addWidget(b)
        tb.addLayout(ex)
        lay.addWidget(self.tailor_body)
        lay.addStretch(1)
        self._reset_tailor_tab()
        return area

    def _reset_tailor_tab(self):
        self.result = None
        self.tailor_body.setVisible(False)
        if self.ats:
            self.tailor_status.setText(f"Score actuel : {self.ats.score}/100. {len(self._confirmed())} compétence(s) confirmée(s) à l'étape 3.")
        else:
            self.tailor_status.setText("Fais d'abord l'analyse de l'étape 3.")

    def _generate(self):
        if not (self.offer and self.ats):
            QMessageBox.information(self, "Analyse d'abord", "Lance d'abord l'analyse (étape 2).")
            return
        self.settings.rewrite_strength = self.strength.value()
        self.settings.candidate_notes = self.notes.toPlainText()
        self.settings.save()
        import copy
        settings = copy.deepcopy(self.settings)
        cv = self.cv_text.toPlainText()
        offer, ats, confirmed = self.offer, self.ats, self._confirmed()
        self.gen_btn.setEnabled(False)
        self._set_busy(True, "Réécriture en cours…")
        self.tailor_status.setText("Démarrage…")

        def job(progress):
            return tailor_cv(settings, cv, offer, ats, confirmed, progress)

        def prog(msg):
            self.tailor_status.setText(msg)
            self.statusBar().showMessage(msg)

        self.runner.run(job, self._tailor_done, self._error, prog)

    def _tailor_done(self, r: TailorResult):
        self.gen_btn.setEnabled(True)
        self._set_busy(False)
        self.result = r
        lang = self.offer.language
        self.tailor_body.setVisible(True)
        delta = r.ats_after.score - r.ats_before.score
        self.before_gauge.set_score(r.ats_before.score)
        self.after_gauge.set_score(r.ats_after.score, delta=delta)
        self.nat_gauge.set_score(r.slop.score)
        self.preview.setHtml(cv_html(r.cv, lang))
        self.diff_view.setHtml(
            f"<p style='color:{GRAPHITE}'>Barré au rouge : retiré. Surligné : ajouté ou reformulé. En gris : inchangé.</p>"
            + diff_html(self.cv_text.toPlainText(), r.text))

        ch = [f"<div style='color:{INK};font-size:10pt'>"]
        for c in r.changes:
            ch.append(f"<p style='margin:0 0 12px 0'><b>{_e(c.get('section', ''))}</b><br>{_e(c.get('why', ''))}")
            if c.get("before"):
                ch.append(f"<br><span style='color:{RED};text-decoration:line-through'>{_e(c['before'])}</span>")
            if c.get("after"):
                ch.append(f"<br><span style='background:{MARKER_SOFT}'>{_e(c['after'])}</span>")
            ch.append("</p>")
        ch.append(f"<p style='color:{GRAPHITE}'>" + "<br>".join(_e(x) for x in r.log) + "</p></div>")
        self.changes_view.setHtml("".join(ch))

        q = [f"<p style='color:{GRAPHITE}'>Si la réponse est oui, écris le fait dans « Faits vrais que l'IA peut utiliser », puis régénère. Sinon, ignore la question.</p><ol>"]
        q += [f"<li style='margin-bottom:8px'>{_e(x)}</li>" for x in r.questions]
        q.append("</ol>")
        self.questions_view.setHtml("".join(q))

        al = []
        if r.fact_alerts:
            al.append(f"<p><b style='color:{RED}'>{len(r.fact_alerts)} élément(s) absent(s) de ton CV d'origine.</b> "
                      "Vérifie chacun avant d'envoyer : le recruteur peut te poser la question en entretien.</p><ul>")
            al += [f"<li style='margin-bottom:6px'>{_e(x)}</li>" for x in r.fact_alerts]
            al.append("</ul>")
        else:
            al.append(f"<p style='color:{GREEN}'><b>Aucun ajout non vérifié.</b> Pas de chiffre, de nom ou de compétence absent de ton CV et de tes notes.</p>")
        if r.slop.findings or r.slop.style_notes:
            al.append("<p><b>Tournures restantes à reprendre à la main</b></p><ul>")
            al += [f"<li><span style='color:{RED};text-decoration:line-through'>{_e(f.match)}</span> : {_e(f.reason)}</li>" for f in r.slop.findings]
            al += [f"<li>{_e(n)}</li>" for n in r.slop.style_notes]
            al.append("</ul>")
        self.alerts_view.setHtml("".join(al))
        self.result_tabs.setTabText(4, f"À vérifier ({len(r.fact_alerts)})" if r.fact_alerts else "À vérifier")
        self.result_tabs.setCurrentIndex(4 if r.fact_alerts else 0)

        msg = f"Score ATS {r.ats_before.score} → {r.ats_after.score}. Écriture naturelle {r.slop.score}/100."
        self.tailor_status.setText(msg)
        self.statusBar().showMessage(msg)
        self.nav[3].set_state(f"{r.ats_before.score} → {r.ats_after.score}")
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
            check = read_document(path)
            sc = score_cv(check.text, self.offer, check.warnings).score
            self.statusBar().showMessage(f"Exporté : {path}. Relu comme un ATS : {sc}/100.")
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Export impossible", str(e))

    # ================================================================ historique
    def _build_history_tab(self) -> QWidget:
        area, lay, _ = self._page("Historique", "Tes candidatures analysées, et ce qui revient d'une offre à l'autre.")
        row = QHBoxLayout()
        row.setSpacing(16)
        s, sl = sheet()
        self.hist = QTableWidget(0, 5)
        self.hist.setHorizontalHeaderLabels(["Date", "Poste", "Entreprise", "Avant", "Après"])
        self.hist.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.hist.horizontalHeader().setDefaultAlignment(Qt.AlignLeft)
        self.hist.verticalHeader().setVisible(False)
        self.hist.setShowGrid(False)
        self.hist.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.hist.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.hist.setMinimumHeight(360)
        sl.addWidget(self.hist, 1)
        br = QHBoxLayout()
        br.addStretch(1)
        reopen = QPushButton("Rouvrir l'offre")
        reopen.clicked.connect(self._reopen_offer)
        delete = QPushButton("Supprimer")
        delete.clicked.connect(self._delete_history)
        br.addWidget(reopen)
        br.addWidget(delete)
        sl.addLayout(br)
        row.addWidget(s, 3)
        g, gl = sheet()
        gl.addWidget(label("Ce qui te manque le plus souvent", "h2"))
        gl.addWidget(hint("Compté sur toutes les offres analysées. Ce qui revient souvent est à apprendre, ou à mieux montrer dans ton CV."))
        self.gaps_host = QWidget()
        self.gaps_flow = FlowLayout(self.gaps_host)
        gl.addWidget(self.gaps_host)
        gl.addStretch(1)
        row.addWidget(g, 2)
        lay.addLayout(row, 1)
        return area

    def _load_history(self):
        rows = history.all_rows()
        self.hist.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["created"], r["title"] or "", r["company"] or "", str(r["score_before"] or ""), str(r["score_after"] or "—")]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j == 0:
                    it.setData(Qt.UserRole, r["id"])
                if j in (3, 4) and v.isdigit():
                    it.setForeground(QColor(score_color(int(v))))
                self.hist.setItem(i, j, it)
        self.hist.resizeColumnToContents(0)
        self.nav[4].set_state(f"{len(rows)} analyse(s)" if rows else "")
        self.gaps_flow.clear()
        stats = history.missing_skills_stats()
        for lab, n in stats:
            self.gaps_flow.addWidget(chip(f"{lab}  {n}", "gap", tooltip=f"Absent de ton CV pour {n} offre(s)"))
        if not stats:
            self.gaps_flow.addWidget(hint("Apparaîtra après ta première analyse."))

    def _selected_history_id(self) -> int | None:
        rows = self.hist.selectionModel().selectedRows()
        return self.hist.item(rows[0].row(), 0).data(Qt.UserRole) if rows else None

    def _reopen_offer(self):
        rid = self._selected_history_id()
        r = history.get(rid) if rid else None
        if not r:
            self.statusBar().showMessage("Sélectionne d'abord une ligne.")
            return
        self.offer_text.setPlainText(r["offer_text"] or "")
        self.tabs.setCurrentIndex(1)
        self.statusBar().showMessage("Offre rouverte. Clique sur « Analyser mon CV » pour la reprendre.")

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
        self.engine_lbl.setText(f"Moteur : {self.settings.label}")

    def _error(self, msg: str):
        self.analyze_btn.setEnabled(True)
        self.gen_btn.setEnabled(True)
        self._set_busy(False)
        self.tailor_status.setText("")
        self.statusBar().showMessage("L'opération n'a pas abouti.")
        QMessageBox.warning(self, "L'opération n'a pas abouti", msg)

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


_unused = (MARKER, PEN, Banner)
