"""Thème « bureau de relecture » et composants d'interface.

Le CV est une feuille posée sur une table : les mots-clés trouvés sont surlignés,
les clichés barrés au stylo rouge, les actions au stylo bleu.
"""
from __future__ import annotations

import difflib
import html
import sys
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..core.rewrite import HEADINGS

# ------------------------------------------------------------------ palette

DESK = "#E9ECF1"       # la table
DESK_DEEP = "#DDE2EA"
PAPER = "#FFFFFF"      # la feuille
INK = "#1A1F2B"        # texte
GRAPHITE = "#5D6472"   # texte secondaire
RULE = "#D5DAE3"       # filets
PEN = "#2F45B5"        # stylo bleu : actions, sélection
PEN_DARK = "#24378F"
PEN_SOFT = "#E7EBFA"
MARKER = "#F7E36A"     # surligneur
MARKER_SOFT = "#FBF3BD"
RED = "#C2362B"        # stylo rouge
RED_SOFT = "#F8E4E1"
GREEN = "#2D7A4F"
GREEN_SOFT = "#E2F1E8"
AMBER = "#9A6412"
AMBER_SOFT = "#FBEFD8"

# compatibilité avec l'ancien code
GOOD, MID, BAD, MUTED, ACCENT = GREEN, AMBER, RED, GRAPHITE, PEN

FONTS = {"ui": "", "display": ""}


def init_fonts() -> None:
    """Choisit la police d'affichage disponible sur le système (après création de QApplication)."""
    families = set(QFontDatabase.families())
    for f in ("Bahnschrift", "DIN Alternate", "Avenir Next Condensed", "Avenir Next", "Segoe UI Variable Display", "Segoe UI"):
        if f in families:
            FONTS["display"] = f
            break
    for f in ("Segoe UI Variable Text", "Segoe UI", ".AppleSystemUIFont", "Helvetica Neue", "Arial"):
        if f in families:
            FONTS["ui"] = f
            break


def display_font(pt: float, weight: QFont.Weight = QFont.DemiBold) -> QFont:
    f = QFont(FONTS["display"] or "Sans Serif")
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


def score_color(score: float) -> str:
    return GREEN if score >= 75 else AMBER if score >= 55 else RED


def verdict(score: float) -> str:
    return "Solide" if score >= 75 else "À renforcer" if score >= 55 else "Insuffisant"


# ------------------------------------------------------------------ feuille de style

def stylesheet() -> str:
    ui = FONTS["ui"] or "Segoe UI"
    disp = FONTS["display"] or ui
    return f"""
* {{ font-family: '{ui}'; font-size: 10pt; color: {INK}; }}
QMainWindow, QDialog, #desk {{ background: {DESK}; }}
#sidebar {{ background: {DESK}; }}
#sheet {{ background: {PAPER}; border: 1px solid {RULE}; border-radius: 10px; }}
#panel {{ background: {PAPER}; border: 1px solid {RULE}; border-radius: 8px; }}
#wordmark {{ font-family: '{disp}'; font-size: 19pt; font-weight: 600; color: {INK}; }}
#tagline {{ color: {GRAPHITE}; font-size: 9pt; }}
#h1 {{ font-family: '{disp}'; font-size: 20pt; font-weight: 600; }}
#h2 {{ font-family: '{disp}'; font-size: 12.5pt; font-weight: 600; }}
#sub, QLabel[hint="true"] {{ color: {GRAPHITE}; }}
#big {{ font-family: '{disp}'; font-size: 30pt; font-weight: 600; }}

QPushButton {{ padding: 7px 14px; border: 1px solid {RULE}; border-radius: 6px; background: {PAPER}; }}
QPushButton:hover {{ border-color: #B9C0CD; background: #F7F8FA; }}
QPushButton:pressed {{ background: {DESK}; }}
QPushButton:disabled {{ color: #A3A9B4; }}
QPushButton:focus {{ outline: none; border-color: {PEN}; }}
QPushButton[primary="true"] {{ background: {PEN}; color: white; border: 1px solid {PEN}; font-weight: 600; padding: 8px 18px; }}
QPushButton[primary="true"]:hover {{ background: {PEN_DARK}; }}
QPushButton[primary="true"]:disabled {{ background: #A8B2DD; border-color: #A8B2DD; color: white; }}
QPushButton[flat="true"] {{ border: none; background: transparent; color: {PEN}; padding: 4px 6px; }}
QPushButton[flat="true"]:hover {{ text-decoration: underline; }}

QPushButton[chip="found"] {{ background: {MARKER_SOFT}; border: none; border-bottom: 3px solid {MARKER}; border-radius: 3px; padding: 4px 9px; }}
QPushButton[chip="thin"] {{ background: {PAPER}; border: 1px solid {MARKER}; border-radius: 3px; padding: 4px 9px; color: {AMBER}; }}
QPushButton[chip="missing"] {{ background: {PAPER}; border: 1px dashed #AEB5C2; border-radius: 3px; padding: 4px 9px; color: {GRAPHITE}; }}
QPushButton[chip="missing"]:hover {{ border-color: {PEN}; color: {PEN}; }}
QPushButton[chip="missing"]:checked {{ background: {PEN_SOFT}; border: 1px solid {PEN}; color: {PEN}; font-weight: 600; }}
QPushButton[chip="must"] {{ background: {PAPER}; border: 1px dashed {RED}; border-radius: 3px; padding: 4px 9px; color: {RED}; }}
QPushButton[chip="must"]:hover {{ border-style: solid; }}
QPushButton[chip="must"]:checked {{ background: {PEN_SOFT}; border: 1px solid {PEN}; color: {PEN}; font-weight: 600; }}
QPushButton[chip="gap"] {{ background: {PAPER}; border: 1px solid {RULE}; border-radius: 3px; padding: 4px 9px; }}

QPushButton[seg="true"] {{ border-radius: 0; margin: 0; padding: 7px 14px; background: {PAPER}; }}
QPushButton[seg="true"]:checked {{ background: {INK}; color: white; border-color: {INK}; }}

#navitem {{ border-radius: 0; background: transparent; border-left: 3px solid transparent; }}
#navitem[active="true"] {{ background: {PAPER}; border-left: 3px solid {PEN}; }}
#navitem:hover {{ background: {DESK_DEEP}; }}
#navitem[active="true"]:hover {{ background: {PAPER}; }}
#navnum {{ font-family: '{disp}'; font-size: 13pt; color: #9AA1AE; }}
#navitem[active="true"] #navnum {{ color: {PEN}; }}
#navtitle {{ font-weight: 600; }}
#navstate {{ color: {GRAPHITE}; font-size: 8.5pt; }}

QPlainTextEdit, QTextBrowser, QLineEdit, QComboBox {{ border: 1px solid {RULE}; border-radius: 6px; background: {PAPER}; padding: 6px; selection-background-color: {MARKER}; selection-color: {INK}; }}
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus {{ border-color: {PEN}; }}
QTextBrowser#plain {{ border: none; padding: 0; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ border: 1px solid {RULE}; selection-background-color: {PEN_SOFT}; selection-color: {INK}; }}

QGroupBox {{ border: 1px solid {RULE}; border-radius: 8px; margin-top: 16px; padding: 12px 10px 10px 10px; background: {PAPER}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; font-weight: 600; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #AEB5C2; border-radius: 4px; background: {PAPER}; }}
QCheckBox::indicator:checked {{ background: {PEN}; border-color: {PEN}; }}

QTableWidget {{ border: none; gridline-color: {RULE}; background: {PAPER}; selection-background-color: {PEN_SOFT}; selection-color: {INK}; }}
QHeaderView::section {{ background: {PAPER}; border: none; border-bottom: 1px solid {RULE}; padding: 6px; font-weight: 600; color: {GRAPHITE}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ padding: 7px 14px; margin-right: 6px; border: none; border-bottom: 2px solid transparent; color: {GRAPHITE}; background: transparent; }}
QTabBar::tab:selected {{ color: {INK}; border-bottom: 2px solid {PEN}; font-weight: 600; }}
QTabBar::tab:hover {{ color: {INK}; }}
QProgressBar {{ border: none; background: {DESK_DEEP}; max-height: 3px; border-radius: 1px; }}
QProgressBar::chunk {{ background: {PEN}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C3C9D4; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QStatusBar {{ background: {DESK}; color: {GRAPHITE}; }}
QToolTip {{ background: {INK}; color: white; border: none; padding: 5px; }}
"""


# ------------------------------------------------------------------ petits constructeurs

def label(text: str = "", name: str = "", wrap: bool = True) -> QLabel:
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def hint(text: str) -> QLabel:
    l = label(text)
    l.setProperty("hint", True)
    return l


def primary(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("primary", True)
    b.setCursor(Qt.PointingHandCursor)
    return b


def link_button(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("flat", True)
    b.setCursor(Qt.PointingHandCursor)
    return b


def sheet(name: str = "sheet") -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName(name)
    lay = QVBoxLayout(f)
    lay.setContentsMargins(22, 20, 22, 20)
    lay.setSpacing(12)
    return f, lay


def refresh_style(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class Banner(QLabel):
    """Message en bandeau : info, alerte ou erreur."""

    COLORS = {"info": (PEN_SOFT, PEN), "warn": (AMBER_SOFT, AMBER), "error": (RED_SOFT, RED), "ok": (GREEN_SOFT, GREEN)}

    def __init__(self, text: str = "", kind: str = "warn"):
        super().__init__(text)
        self.setWordWrap(True)
        self.set_kind(kind)

    def set_kind(self, kind: str):
        bg, fg = self.COLORS[kind]
        self.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:6px; padding:9px 12px;")


# ------------------------------------------------------------------ mise en page fluide (étiquettes)

class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size + QSize(2, 2)

    def _do_layout(self, rect, test):
        x, y, line_h = rect.x(), rect.y(), 0
        for it in self._items:
            w = it.sizeHint()
            nx = x + w.width() + self._spacing
            if nx - self._spacing > rect.right() and line_h > 0:
                x = rect.x()
                y += line_h + self._spacing
                nx = x + w.width() + self._spacing
                line_h = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), w))
            x = nx
            line_h = max(line_h, w.height())
        return y + line_h - rect.y()

    def clear(self):
        while self._items:
            it = self._items.pop()
            if it.widget():
                it.widget().deleteLater()


def chip(text: str, kind: str, checkable: bool = False, tooltip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setProperty("chip", kind)
    b.setCheckable(checkable)
    if checkable:
        b.setCursor(Qt.PointingHandCursor)
    if tooltip:
        b.setToolTip(tooltip)
    return b


# ------------------------------------------------------------------ score : règle graduée

class ScoreMeter(QWidget):
    """Grand chiffre + règle graduée de 0 à 100 avec un repère."""

    def __init__(self, caption: str, parent=None):
        super().__init__(parent)
        self._score: float | None = None
        self._caption = caption
        self._delta: int | None = None
        self.setMinimumSize(210, 118)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def set_score(self, score: float | None, caption: str | None = None, delta: int | None = None):
        self._score = score
        self._delta = delta
        if caption is not None:
            self._caption = caption
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setPen(QColor(GRAPHITE))
        p.setFont(QFont(FONTS["ui"] or "Sans Serif", 9))
        p.drawText(QRect(0, 0, w, 18), Qt.AlignLeft | Qt.AlignVCenter, self._caption)

        score = self._score
        num = "—" if score is None else str(round(score))
        p.setPen(QColor(INK if score is None else score_color(score)))
        big = display_font(30)
        p.setFont(big)
        p.drawText(QRect(0, 16, w, 50), Qt.AlignLeft | Qt.AlignVCenter, num)
        adv = p.fontMetrics().horizontalAdvance(num)
        p.setPen(QColor(GRAPHITE))
        p.setFont(display_font(11, QFont.Normal))
        p.drawText(QRect(adv + 4, 34, 60, 26), Qt.AlignLeft | Qt.AlignVCenter, "/100")
        if score is not None:
            p.setFont(QFont(FONTS["ui"] or "Sans Serif", 9, QFont.DemiBold))
            extra = verdict(score)
            if self._delta is not None:
                extra = f"{'+' if self._delta >= 0 else ''}{self._delta} · " + extra
            p.setPen(QColor(score_color(score)))
            p.drawText(QRect(adv + 48, 34, w - adv - 48, 26), Qt.AlignLeft | Qt.AlignVCenter, extra)

        # règle
        y, x0, x1 = 84, 2, w - 2
        p.setPen(QPen(QColor(RULE), 1))
        p.drawLine(x0, y, x1, y)
        for i in range(0, 101, 5):
            x = x0 + (x1 - x0) * i / 100
            h = 9 if i % 25 == 0 else 4
            p.drawLine(int(x), y, int(x), y + h)
        p.setFont(QFont(FONTS["ui"] or "Sans Serif", 7))
        p.setPen(QColor("#9AA1AE"))
        for i in (0, 25, 50, 75, 100):
            x = x0 + (x1 - x0) * i / 100
            p.drawText(QRect(int(x) - 15, y + 10, 30, 14), Qt.AlignCenter, str(i))
        if score is not None:
            x = x0 + (x1 - x0) * max(0, min(100, score)) / 100
            p.setPen(QPen(QColor(score_color(score)), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(x0, y, int(x), y)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(score_color(score)))
            p.drawEllipse(QRectF(x - 5, y - 5, 10, 10))


class BarRow(QWidget):
    """Une ligne du détail du score : intitulé, barre fine, points."""

    def __init__(self, text: str, points: float, maximum: float, detail: str):
        super().__init__()
        self.text, self.points, self.maximum, self.detail = text, points, maximum, detail
        self.setMinimumHeight(40)
        self.setToolTip(detail)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        ratio = self.points / self.maximum if self.maximum else 1
        p.setFont(QFont(FONTS["ui"] or "Sans Serif", 9, QFont.DemiBold))
        p.setPen(QColor(INK))
        p.drawText(QRect(0, 0, w - 70, 18), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        p.setFont(display_font(10))
        p.setPen(QColor(score_color(ratio * 100)))
        p.drawText(QRect(w - 70, 0, 70, 18), Qt.AlignRight | Qt.AlignVCenter, f"{self.points:.0f}/{self.maximum:.0f}")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(DESK))
        p.drawRoundedRect(QRectF(0, 21, w, 4), 2, 2)
        p.setBrush(QColor(score_color(ratio * 100)))
        p.drawRoundedRect(QRectF(0, 21, w * max(0.0, min(1.0, ratio)), 4), 2, 2)
        p.setFont(QFont(FONTS["ui"] or "Sans Serif", 8))
        p.setPen(QColor(GRAPHITE))
        fm = p.fontMetrics()
        p.drawText(QRect(0, 26, w, 14), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(self.detail, Qt.ElideRight, w))


# ------------------------------------------------------------------ navigation latérale

class NavItem(QFrame):
    clicked = Signal()

    def __init__(self, number: str, title: str, state: str = ""):
        super().__init__()
        self.setObjectName("navitem")
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 9, 10, 9)
        lay.setSpacing(12)
        self.num = QLabel(number)
        self.num.setObjectName("navnum")
        self.num.setFixedWidth(18)
        lay.addWidget(self.num, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = QLabel(title)
        self.title.setObjectName("navtitle")
        self.state = QLabel(state)
        self.state.setObjectName("navstate")
        col.addWidget(self.title)
        col.addWidget(self.state)
        lay.addLayout(col, 1)

    def set_active(self, on: bool):
        self.setProperty("active", on)
        for w in (self, self.num, self.title, self.state):
            refresh_style(w)

    def set_state(self, text: str):
        self.state.setText(text)

    def mousePressEvent(self, e):
        self.clicked.emit()


class Segmented(QWidget):
    """Choix exclusif présenté en boutons accolés."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], current: str):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for i, (key, text) in enumerate(options):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setProperty("seg", True)
            b.setCursor(Qt.PointingHandCursor)
            r = "6px" if i in (0, len(options) - 1) else "0"
            if i == 0:
                b.setStyleSheet("border-top-left-radius:6px; border-bottom-left-radius:6px;")
            elif i == len(options) - 1:
                b.setStyleSheet("border-top-right-radius:6px; border-bottom-right-radius:6px; margin-left:-1px;")
            else:
                b.setStyleSheet("margin-left:-1px;")
            _ = r
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
        self.buttons.get(current, next(iter(self.buttons.values()))).setChecked(True)

    def value(self) -> str:
        for k, b in self.buttons.items():
            if b.isChecked():
                return k
        return next(iter(self.buttons))


# ------------------------------------------------------------------ tâches de fond

class _Signals(QObject):
    done = Signal(object)
    error = Signal(str)
    progress = Signal(str)


class _Job(QRunnable):
    def __init__(self, fn: Callable[[Callable[[str], None]], Any]):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn(self.signals.progress.emit)
        except Exception as e:  # noqa: BLE001 — on remonte tout à l'interface
            msg = str(e) or e.__class__.__name__
            if e.__class__.__name__ not in ("LLMError", "ValueError"):
                msg += "\n\n" + traceback.format_exc(limit=3)
            self.signals.error.emit(msg)
        else:
            self.signals.done.emit(result)


class Runner:
    """Lance une fonction hors du fil de l'interface et rappelle on_done / on_error dans le fil principal."""

    def __init__(self):
        self.pool = QThreadPool.globalInstance()
        self._alive: set[_Job] = set()

    def run(self, fn, on_done, on_error, on_progress=None):
        job = _Job(fn)
        job.setAutoDelete(False)
        self._alive.add(job)

        def finish(cb):
            def inner(arg):
                self._alive.discard(job)
                cb(arg)
            return inner

        q = Qt.ConnectionType.QueuedConnection
        job.signals.done.connect(finish(on_done), q)
        job.signals.error.connect(finish(on_error), q)
        if on_progress:
            job.signals.progress.connect(on_progress, q)
        self.pool.start(job)


# ------------------------------------------------------------------ rendus HTML

def cv_html(cv: dict, lang: str = "fr") -> str:
    """Aperçu du CV ajusté, mis en page comme le document exporté."""
    h = HEADINGS.get(lang, HEADINGS["fr"])
    e = html.escape
    disp = FONTS["display"] or "Arial"
    out = [f"<div style='font-family:Calibri,Arial,sans-serif;color:{INK};font-size:10.5pt;line-height:135%'>"]
    out.append(f"<div style='font-family:\"{disp}\";font-size:20pt;font-weight:600'>{e(cv.get('name', ''))}</div>")
    if cv.get("title"):
        out.append(f"<div style='font-size:12pt;color:{PEN}'>{e(cv['title'])}</div>")
    if cv.get("contact"):
        out.append(f"<div style='color:{GRAPHITE};margin-top:2px'>{e(' | '.join(c for c in cv['contact'] if c))}</div>")

    def head(t):
        out.append(f"<div style='margin:16px 0 4px 0;font-family:\"{disp}\";font-size:11.5pt;font-weight:600;border-bottom:1px solid {RULE};padding-bottom:2px'>{e(t)}</div>")

    if cv.get("summary"):
        head(h["summary"])
        out.append(f"<p style='margin:2px 0'>{e(cv['summary'])}</p>")
    if cv.get("experience"):
        head(h["experience"])
        for x in cv["experience"]:
            line = " – ".join(v for v in (x.get("role"), x.get("company"), x.get("location")) if v)
            out.append(f"<table width='100%' style='margin-top:6px'><tr><td><b>{e(line)}</b></td><td align='right' style='color:{GRAPHITE}'>{e(x.get('dates', ''))}</td></tr></table>")
            out.append("<ul style='margin:2px 0 2px -20px'>" + "".join(f"<li>{e(b)}</li>" for b in x.get("bullets", []) if b) + "</ul>")
    if cv.get("education"):
        head(h["education"])
        for x in cv["education"]:
            line = " – ".join(v for v in (x.get("degree"), x.get("school")) if v)
            out.append(f"<table width='100%'><tr><td><b>{e(line)}</b></td><td align='right' style='color:{GRAPHITE}'>{e(x.get('dates', ''))}</td></tr></table>")
            if x.get("details"):
                out.append(f"<div>{e(x['details'])}</div>")
    if cv.get("skills"):
        head(h["skills"])
        for s in cv["skills"]:
            items = e(", ".join(i for i in s.get("items", []) if i))
            out.append(f"<div><b>{e(s['category'])} :</b> {items}</div>" if s.get("category") else f"<div>{items}</div>")
    if cv.get("languages"):
        head(h["languages"])
        out.append(f"<div>{e(', '.join(cv['languages']))}</div>")
    for sec in cv.get("extra_sections", []) or []:
        if sec.get("items"):
            head(sec.get("heading", ""))
            out.append("<ul style='margin:2px 0 2px -20px'>" + "".join(f"<li>{e(i)}</li>" for i in sec["items"]) + "</ul>")
    out.append("</div>")
    return "".join(out)


DEL_STYLE = f"color:{RED};text-decoration:line-through"
ADD_STYLE = f"background:{MARKER_SOFT};border-bottom:2px solid {MARKER}"


def diff_html(before: str, after: str) -> str:
    """Corrections façon relecture : barré au stylo rouge, ajout surligné."""
    e = html.escape
    a_lines = [l for l in before.splitlines() if l.strip()]
    b_lines = [l for l in after.splitlines() if l.strip()]
    sm = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
    rows = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            rows += [f"<div style='color:{GRAPHITE}'>{e(l)}</div>" for l in b_lines[j1:j2]]
        elif op == "replace" and (i2 - i1) == (j2 - j1):
            for a, b in zip(a_lines[i1:i2], b_lines[j1:j2]):
                rows.append("<div>" + _word_diff(a, b) + "</div>")
        else:
            rows += [f"<div><span style='{DEL_STYLE}'>{e(l)}</span></div>" for l in a_lines[i1:i2]]
            rows += [f"<div><span style='{ADD_STYLE}'>{e(l)}</span></div>" for l in b_lines[j1:j2]]
    return f"<div style='font-family:Calibri,Arial,sans-serif;font-size:10.5pt;line-height:160%;color:{INK}'>" + "".join(rows) + "</div>"


def _word_diff(a: str, b: str) -> str:
    e = html.escape
    aw, bw = a.split(), b.split()
    sm = difflib.SequenceMatcher(None, aw, bw, autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out.append(e(" ".join(bw[j1:j2])))
        else:
            if i2 > i1:
                out.append(f"<span style='{DEL_STYLE}'>{e(' '.join(aw[i1:i2]))}</span>")
            if j2 > j1:
                out.append(f"<span style='{ADD_STYLE}'>{e(' '.join(bw[j1:j2]))}</span>")
    return " ".join(out)


# conservé pour compatibilité
STYLESHEET = ""
_ = sys
