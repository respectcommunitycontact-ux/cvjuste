"""Historique local des analyses (SQLite, dans le dossier de l'application)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from .config import app_dir


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(app_dir() / "historique.sqlite3")
    con.execute(
        """CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created TEXT, title TEXT, company TEXT, cv_path TEXT,
            score_before INTEGER, score_after INTEGER,
            offer_text TEXT, tailored_cv TEXT, missing TEXT
        )"""
    )
    return con


def add(title: str, company: str, cv_path: str, score_before: int, offer_text: str, missing: list[str]) -> int:
    with _db() as con:
        cur = con.execute(
            "INSERT INTO analyses (created, title, company, cv_path, score_before, offer_text, missing) VALUES (?,?,?,?,?,?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M"), title, company, cv_path, score_before, offer_text, json.dumps(missing, ensure_ascii=False)),
        )
        return int(cur.lastrowid)


def set_tailored(row_id: int, score_after: int, cv: dict) -> None:
    with _db() as con:
        con.execute("UPDATE analyses SET score_after=?, tailored_cv=? WHERE id=?", (score_after, json.dumps(cv, ensure_ascii=False), row_id))


def all_rows() -> list[dict]:
    with _db() as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute("SELECT * FROM analyses ORDER BY id DESC")]


def get(row_id: int) -> dict | None:
    with _db() as con:
        con.row_factory = sqlite3.Row
        r = con.execute("SELECT * FROM analyses WHERE id=?", (row_id,)).fetchone()
        return dict(r) if r else None


def delete(row_id: int) -> None:
    with _db() as con:
        con.execute("DELETE FROM analyses WHERE id=?", (row_id,))


def missing_skills_stats(limit: int = 15) -> list[tuple[str, int]]:
    """Compétences qui manquent le plus souvent sur l'ensemble des offres analysées : utile pour savoir quoi apprendre."""
    from collections import Counter

    c: Counter[str] = Counter()
    for r in all_rows():
        try:
            c.update(json.loads(r.get("missing") or "[]"))
        except Exception:
            pass
    return c.most_common(limit)
