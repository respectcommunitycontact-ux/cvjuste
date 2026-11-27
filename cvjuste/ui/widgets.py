"""Composants d'interface réutilisables : jauge de score, exécution en arrière-plan, rendus HTML."""
from __future__ import annotations

import difflib
import html
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRectF, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..core.rewrite import HEADINGS

# ------------------------------------------------------------------ couleurs

INK = "#1f2328"
MUTED = "#5b636e"
GOOD = "#1a7f37"
MID = "#b26a00"
BAD = "#c4312b"
ACCENT = "#2f5aa8"


def score_color(score: float) -> str:
    return GOOD if score >= 75 else MID if score >= 55 else BAD


# ------------------------------------------------------------------ jauge

class ScoreGauge(QWidget):
    def __init__(self, caption: str = "", parent=None):
        super().__init__(parent)
        self._score: float | None = None
        self._caption = caption
        self.setMinimumSize(150, 150)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def set_score(self, score: float | None, caption: str | None = None):
        self._score = score
        if caption is not None:
            self._caption = caption
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 16
        rect = QRectF((self.width() - side) / 2, 8, side, side)
        pen = QPen(QColor("#e4e7eb"), 12)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 225 * 16, -270 * 16)
        if self._score is not None:
            pen.setColor(QColor(score_color(self._score)))
            p.setPen(pen)
            p.drawArc(rect, 225 * 16, int(-270 * 16 * max(0, min(100, self._score)) / 100))
        p.setPen(QColor(INK))
        f = QFont(self.font())
        f.setPointSize(26)
        f.setBold(True)
        p.setFont(f)
        p.drawText(rect, Qt.AlignCenter, "–" if self._score is None else str(round(self._score)))
        f.setPointSize(9)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(rect.adjusted(0, side * 0.55, 0, 0), Qt.AlignHCenter | Qt.AlignTop, self._caption)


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
            if not getattr(e, "user_facing", False) and e.__class__.__name__ not in ("LLMError", "ValueError"):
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

        # Connexions en file d'attente : les rappels s'exécutent toujours dans le fil de l'interface.
        q = Qt.ConnectionType.QueuedConnection
        job.signals.done.connect(finish(on_done), q)
        job.signals.error.connect(finish(on_error), q)
        if on_progress:
            job.signals.progress.connect(on_progress, q)
        self.pool.start(job)


# ------------------------------------------------------------------ rendus HTML

def cv_html(cv: dict, lang: str = "fr") -> str:
    h = HEADINGS.get(lang, HEADINGS["fr"])
    e = html.escape
    out = [f"<div style='font-family:Calibri,Arial,sans-serif;color:{INK};font-size:10.5pt'>"]
    out.append(f"<div style='font-size:18pt;font-weight:700'>{e(cv.get('name', ''))}</div>")
    if cv.get("title"):
        out.append(f"<div style='font-size:12pt;color:#333'>{e(cv['title'])}</div>")
    if cv.get("contact"):
        out.append(f"<div style='color:{MUTED}'>{e(' | '.join(c for c in cv['contact'] if c))}</div>")

    def head(t):
        out.append(f"<h3 style='margin:14px 0 4px 0;font-size:11pt;border-bottom:1px solid #bbb'>{e(t.upper())}</h3>")

    if cv.get("summary"):
        head(h["summary"])
        out.append(f"<p style='margin:2px 0'>{e(cv['summary'])}</p>")
    if cv.get("experience"):
        head(h["experience"])
        for x in cv["experience"]:
            line = " – ".join(v for v in (x.get("role"), x.get("company"), x.get("location")) if v)
            out.append(f"<table width='100%' style='margin-top:6px'><tr><td><b>{e(line)}</b></td><td align='right' style='color:{MUTED}'>{e(x.get('dates', ''))}</td></tr></table>")
            out.append("<ul style='margin:2px 0 2px -20px'>" + "".join(f"<li>{e(b)}</li>" for b in x.get("bullets", []) if b) + "</ul>")
    if cv.get("education"):
        head(h["education"])
        for x in cv["education"]:
            line = " – ".join(v for v in (x.get("degree"), x.get("school")) if v)
            out.append(f"<table width='100%'><tr><td><b>{e(line)}</b></td><td align='right' style='color:{MUTED}'>{e(x.get('dates', ''))}</td></tr></table>")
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


def diff_html(before: str, after: str) -> str:
    """Différences mot à mot, ligne par ligne : supprimé en rouge barré, ajouté en vert."""
    e = html.escape
    a_lines = [l for l in before.splitlines() if l.strip()]
    b_lines = [l for l in after.splitlines() if l.strip()]
    sm = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
    rows = []
    del_style = f"background:#fde8e7;color:{BAD};text-decoration:line-through"
    add_style = f"background:#e6f4ea;color:{GOOD}"
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            rows += [f"<div style='color:{MUTED}'>{e(l)}</div>" for l in b_lines[j1:j2]]
        elif op == "replace" and (i2 - i1) == (j2 - j1):
            for a, b in zip(a_lines[i1:i2], b_lines[j1:j2]):
                rows.append("<div>" + _word_diff(a, b, del_style, add_style) + "</div>")
        else:
            rows += [f"<div style='{del_style}'>{e(l)}</div>" for l in a_lines[i1:i2]]
            rows += [f"<div style='{add_style}'>{e(l)}</div>" for l in b_lines[j1:j2]]
    return "<div style='font-family:Calibri,Arial,sans-serif;font-size:10.5pt;line-height:140%'>" + "".join(rows) + "</div>"


def _word_diff(a: str, b: str, del_style: str, add_style: str) -> str:
    e = html.escape
    aw, bw = a.split(), b.split()
    sm = difflib.SequenceMatcher(None, aw, bw, autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out.append(e(" ".join(bw[j1:j2])))
        else:
            if i2 > i1:
                out.append(f"<span style='{del_style}'>{e(' '.join(aw[i1:i2]))}</span>")
            if j2 > j1:
                out.append(f"<span style='{add_style}'>{e(' '.join(bw[j1:j2]))}</span>")
    return " ".join(out)


STYLESHEET = f"""
QWidget {{ font-size: 10pt; color: {INK}; }}
QMainWindow, QDialog {{ background: #f6f7f9; }}
QTabWidget::pane {{ border: 1px solid #d8dce1; background: white; border-radius: 6px; top: -1px; }}
QTabBar::tab {{ padding: 8px 16px; margin-right: 2px; background: #eceef1; border: 1px solid #d8dce1; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; color: {MUTED}; }}
QTabBar::tab:selected {{ background: white; color: {INK}; font-weight: 600; }}
QPushButton {{ padding: 6px 14px; border: 1px solid #c9ced4; border-radius: 6px; background: white; }}
QPushButton:hover {{ background: #f0f2f5; }}
QPushButton:disabled {{ color: #9aa1a9; }}
QPushButton[primary="true"] {{ background: {ACCENT}; color: white; border-color: {ACCENT}; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: #264b8d; }}
QPushButton[primary="true"]:disabled {{ background: #9bb0d6; border-color: #9bb0d6; }}
QPlainTextEdit, QTextBrowser, QLineEdit, QListWidget, QTableWidget, QComboBox {{ border: 1px solid #d8dce1; border-radius: 6px; background: white; padding: 4px; }}
QGroupBox {{ border: 1px solid #d8dce1; border-radius: 6px; margin-top: 14px; padding: 10px 8px 8px 8px; background: white; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {MUTED}; font-weight: 600; }}
QLabel[hint="true"] {{ color: {MUTED}; }}
QHeaderView::section {{ background: #f0f2f5; border: none; border-bottom: 1px solid #d8dce1; padding: 4px; font-weight: 600; }}
"""
