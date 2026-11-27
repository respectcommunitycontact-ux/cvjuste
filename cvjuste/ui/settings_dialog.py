"""Fenêtre des réglages : fournisseur d'IA, modèle, clé API, échantillon d'écriture."""
from __future__ import annotations

import copy

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..core import llm
from ..core.config import PROVIDERS, Settings, get_api_key, set_api_key
from .widgets import Runner


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, runner: Runner, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Réglages")
        self.setMinimumWidth(580)
        self.settings = settings
        self.runner = runner
        # valeurs en cours d'édition, par fournisseur (on peut passer de l'un à l'autre sans rien perdre)
        self._models = dict(settings.models)
        self._urls = dict(settings.urls)
        self._keys = {p: get_api_key(p) for p in PROVIDERS}
        self._current = settings.provider

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 6, 0)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        box = QGroupBox("Moteur d'IA")
        f = QFormLayout(box)
        self.provider = QComboBox()
        for pid, meta in PROVIDERS.items():
            self.provider.addItem(meta["label"], pid)
        self.provider.setCurrentIndex(max(0, self.provider.findData(settings.provider)))
        f.addRow("Fournisseur", self.provider)

        self.model = QComboBox()
        self.model.setEditable(True)
        self.list_btn = QPushButton("Lister les modèles")
        self.list_btn.clicked.connect(self._list_models)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.model, 1)
        row.addWidget(self.list_btn)
        w = QWidget()
        w.setLayout(row)
        f.addRow("Modèle", w)

        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key_lbl = QLabel("Clé API")
        f.addRow(self.key_lbl, self.key)
        self.url = QLineEdit()
        self.url_lbl = QLabel("Adresse")
        f.addRow(self.url_lbl, self.url)

        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setOpenExternalLinks(True)
        self.hint.setProperty("hint", True)
        f.addRow(self.hint)
        lay.addWidget(box)

        vbox = QGroupBox("Ta façon d'écrire (facultatif)")
        vl = QVBoxLayout(vbox)
        lab = QLabel("Colle un texte que tu as écrit toi-même : un e-mail pro, une lettre, un post. L'IA s'en sert pour garder ton ton, pas ton contenu.")
        lab.setWordWrap(True)
        lab.setProperty("hint", True)
        self.sample = QPlainTextEdit(settings.writing_sample)
        self.sample.setFixedHeight(80)
        vl.addWidget(lab)
        vl.addWidget(self.sample)
        lay.addWidget(vbox)
        lay.addStretch(1)

        bottom = QHBoxLayout()
        self.test_btn = QPushButton("Tester la connexion")
        self.test_btn.clicked.connect(self._test)
        self.test_lbl = QLabel("")
        self.test_lbl.setWordWrap(True)
        self.test_lbl.setProperty("hint", True)
        bottom.addWidget(self.test_btn)
        bottom.addWidget(self.test_lbl, 1)
        outer.addLayout(bottom)

        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Enregistrer")
        bb.button(QDialogButtonBox.Cancel).setText("Annuler")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)

        self._fill(self._current)
        self.provider.currentIndexChanged.connect(self._switch)
        scr = self.screen().availableGeometry() if self.screen() else None
        if scr is not None:
            self.resize(620, min(640, int(scr.height() * 0.85)))

    # -------------------------------------------------------------- fournisseur
    def _stash(self):
        """Garde en mémoire ce qui est saisi pour le fournisseur affiché."""
        p = self._current
        self._models[p] = self.model.currentText().strip()
        self._keys[p] = self.key.text().strip()
        if PROVIDERS[p]["kind"] == "ollama" or p == "custom":
            self._urls[p] = self.url.text().strip()

    def _fill(self, p: str):
        meta = PROVIDERS[p]
        self.model.clear()
        current = self._models.get(p) or meta["model"]
        if meta["model"]:
            self.model.addItem(meta["model"])
        self.model.setCurrentText(current)
        self.model.lineEdit().setPlaceholderText("nom du modèle")
        needs_key = meta["kind"] != "ollama"
        self.key.setVisible(needs_key)
        self.key_lbl.setVisible(needs_key)
        self.key.setText(self._keys.get(p, ""))
        self.key.setPlaceholderText("facultative" if p == "custom" else "colle ta clé ici")
        shows_url = meta["kind"] == "ollama" or p == "custom"
        self.url.setVisible(shows_url)
        self.url_lbl.setVisible(shows_url)
        self.url.setText(self._urls.get(p) or meta["url"])
        site = meta["key_site"]
        link = f" Clé à créer sur <a href='https://{site}'>{site}</a>." if site and needs_key else ""
        if meta["kind"] == "ollama":
            link = " Installe un modèle avec par exemple : <code>ollama pull qwen3:14b</code>"
        self.hint.setText(meta["hint"] + link + "<br>Clique sur « Lister les modèles » pour voir ceux disponibles sur ton compte.")
        self.test_lbl.setText("")

    def _switch(self, _index: int):
        self._stash()
        self._current = self.provider.currentData()
        self._fill(self._current)

    def _list_models(self):
        self._stash()
        p = self._current
        key, url = self._keys.get(p, ""), self._urls.get(p) or PROVIDERS[p]["url"]
        self.list_btn.setEnabled(False)
        self.test_lbl.setText("Recherche des modèles…")

        def ok(models):
            self.list_btn.setEnabled(True)
            if p != self._current:
                return
            cur = self.model.currentText()
            self.model.clear()
            self.model.addItems(models)
            self.model.setCurrentText(cur if cur in models or not models else models[0])
            self.test_lbl.setText(f"{len(models)} modèle(s) trouvé(s). Choisis-en un dans la liste." if models else "Aucun modèle trouvé.")
            if models:
                self.model.showPopup()

        def err(msg):
            self.list_btn.setEnabled(True)
            self.test_lbl.setText("Échec : " + msg.split("\n")[0])

        self.runner.run(lambda _p: llm.list_models(self.settings, p, key, url), ok, err)

    # -------------------------------------------------------------- test / enregistrement
    def _collect(self) -> Settings:
        self._stash()
        s = copy.deepcopy(self.settings)
        s.provider = self._current
        s.models = {k: v for k, v in self._models.items() if v}
        s.urls = {k: v for k, v in self._urls.items() if v}
        s.claude_model = s.models.get("claude", s.claude_model)
        s.ollama_model = s.models.get("ollama", s.ollama_model)
        s.ollama_url = s.urls.get("ollama", s.ollama_url)
        s.writing_sample = self.sample.toPlainText()
        return s

    def _save_keys(self) -> str:
        where = ""
        for p, k in self._keys.items():
            if PROVIDERS[p]["kind"] == "ollama":
                continue
            if k != get_api_key(p):
                where = set_api_key(k, p)
        return where

    def _test(self):
        s = self._collect()
        self._save_keys()
        self.test_btn.setEnabled(False)
        self.test_lbl.setText(f"Test de {PROVIDERS[s.provider]['label']} en cours…")

        def ok(ans):
            self.test_btn.setEnabled(True)
            self.test_lbl.setText(f"Connexion réussie avec {s.model_for()} (réponse : {ans})")

        def err(msg):
            self.test_btn.setEnabled(True)
            self.test_lbl.setText("Échec : " + msg.split("\n")[0])

        self.runner.run(lambda _p: llm.test_connection(s), ok, err)

    def _save(self):
        new = self._collect()
        where = self._save_keys()
        meta = PROVIDERS[new.provider]
        if meta["kind"] != "ollama" and new.provider != "custom" and not self._keys.get(new.provider):
            QMessageBox.warning(self, "Clé manquante", f"Aucune clé API pour {meta['label']} : l'analyse ATS fonctionnera, mais pas la réécriture.")
        elif where and where != "trousseau du système":
            QMessageBox.information(self, "Clé enregistrée", f"Trousseau indisponible : la clé est enregistrée dans {where}.")
        self.settings.__dict__.update(new.__dict__)
        self.settings.save()
        self.accept()
