"""Fenêtre des réglages : moteur IA, clé API, modèle Ollama, échantillon d'écriture."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..core import llm
from ..core.config import Settings, get_api_key, set_api_key
from .widgets import Runner

CLAUDE_MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, runner: Runner, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Réglages")
        self.setMinimumWidth(560)
        self.settings = settings
        self.runner = runner
        # Contenu défilant + boutons toujours visibles, même sur un petit écran
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 6, 0)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        # Moteur
        box = QGroupBox("Moteur d'IA")
        bl = QVBoxLayout(box)
        self.rb_claude = QRadioButton("API Claude (Anthropic) : meilleure qualité d'écriture, payant à l'usage")
        self.rb_ollama = QRadioButton("Ollama en local : gratuit, tes données ne quittent pas ton ordinateur")
        grp = QButtonGroup(self)
        grp.addButton(self.rb_claude)
        grp.addButton(self.rb_ollama)
        bl.addWidget(self.rb_claude)
        bl.addWidget(self.rb_ollama)
        (self.rb_claude if settings.provider == "claude" else self.rb_ollama).setChecked(True)
        lay.addWidget(box)

        # Claude
        self.claude_box = QGroupBox("API Claude")
        f = QFormLayout(self.claude_box)
        self.claude_model = QComboBox()
        self.claude_model.setEditable(True)
        self.claude_model.addItems(CLAUDE_MODELS)
        self.claude_model.setCurrentText(settings.claude_model)
        self.api_key = QLineEdit(get_api_key())
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("sk-ant-…")
        f.addRow("Modèle", self.claude_model)
        f.addRow("Clé API", self.api_key)
        hint = QLabel("La clé se crée sur console.anthropic.com. Elle est rangée dans le trousseau de ton système (Windows ou macOS).")
        hint.setWordWrap(True)
        hint.setProperty("hint", True)
        f.addRow(hint)
        lay.addWidget(self.claude_box)

        # Ollama
        self.ollama_box = QGroupBox("Ollama")
        f2 = QFormLayout(self.ollama_box)
        self.ollama_url = QLineEdit(settings.ollama_url)
        self.ollama_model = QComboBox()
        self.ollama_model.setEditable(True)
        self.ollama_model.setCurrentText(settings.ollama_model)
        refresh = QPushButton("Lister mes modèles")
        refresh.clicked.connect(self._refresh_models)
        row = QHBoxLayout()
        row.addWidget(self.ollama_model, 1)
        row.addWidget(refresh)
        w = QWidget()
        w.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        f2.addRow("Adresse", self.ollama_url)
        f2.addRow("Modèle", w)
        hint2 = QLabel("Prends un modèle d'au moins 12 à 14 milliards de paramètres pour une réécriture correcte "
                       "(par ex. qwen3:14b, gemma3:12b, mistral-small). Les petits modèles respectent mal les consignes anti-slop.")
        hint2.setWordWrap(True)
        hint2.setProperty("hint", True)
        f2.addRow(hint2)
        lay.addWidget(self.ollama_box)

        # Voix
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

        self.rb_claude.toggled.connect(self._sync)
        self._sync()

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
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            self.resize(600, min(760, int(screen.height() * 0.85)))

    def _sync(self):
        claude = self.rb_claude.isChecked()
        self.claude_box.setEnabled(claude)
        self.ollama_box.setEnabled(not claude)

    def _refresh_models(self):
        models = llm.list_ollama_models(self.ollama_url.text())
        current = self.ollama_model.currentText()
        self.ollama_model.clear()
        if not models:
            QMessageBox.information(self, "Ollama", "Aucun modèle trouvé. Ollama est-il lancé ? Installe un modèle avec par exemple : ollama pull qwen3:14b")
        self.ollama_model.addItems(models)
        self.ollama_model.setCurrentText(current if current in models or not models else models[0])

    def _collect(self) -> Settings:
        s = Settings(**{**self.settings.__dict__})
        s.provider = "claude" if self.rb_claude.isChecked() else "ollama"
        s.claude_model = self.claude_model.currentText().strip() or CLAUDE_MODELS[0]
        s.ollama_url = self.ollama_url.text().strip() or "http://localhost:11434"
        s.ollama_model = self.ollama_model.currentText().strip()
        s.writing_sample = self.sample.toPlainText()
        return s

    def _test(self):
        if self.rb_claude.isChecked():
            set_api_key(self.api_key.text())
        s = self._collect()
        self.test_btn.setEnabled(False)
        self.test_lbl.setText("Test en cours…")

        def ok(ans):
            self.test_btn.setEnabled(True)
            self.test_lbl.setText(f"Connexion réussie (réponse : {ans})")

        def err(msg):
            self.test_btn.setEnabled(True)
            self.test_lbl.setText("Échec : " + msg.split("\n")[0])

        self.runner.run(lambda _p: llm.test_connection(s), ok, err)

    def _save(self):
        new = self._collect()
        if new.provider == "claude":
            where = set_api_key(self.api_key.text())
            if not self.api_key.text().strip():
                QMessageBox.warning(self, "Clé manquante", "Aucune clé API : l'analyse ATS fonctionnera, mais pas la réécriture avec Claude.")
            elif where != "trousseau du système":
                QMessageBox.information(self, "Clé enregistrée", f"Trousseau indisponible : la clé est enregistrée dans {where}.")
        self.settings.__dict__.update(new.__dict__)
        self.settings.save()
        self.accept()
