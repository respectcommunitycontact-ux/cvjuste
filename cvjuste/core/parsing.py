"""Lecture des CV et des offres (PDF, DOCX, TXT)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ParsedDocument:
    path: str
    text: str
    kind: str  # pdf | docx | txt
    warnings: list[str] = field(default_factory=list)
    has_tables: bool = False
    has_images: bool = False
    page_count: int = 0


def _clean(text: str) -> str:
    text = text.replace("\r", "\n").replace(" ", " ").replace("", "•")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def read_pdf(path: Path) -> ParsedDocument:
    warnings: list[str] = []
    text = ""
    pages = 0
    has_tables = False
    has_images = False
    try:
        import pdfplumber  # meilleure conservation de l'ordre de lecture

        with pdfplumber.open(str(path)) as pdf:
            pages = len(pdf.pages)
            parts = []
            for p in pdf.pages:
                parts.append(p.extract_text(x_tolerance=1.5, y_tolerance=3) or "")
                if p.find_tables():
                    has_tables = True
                if p.images:
                    has_images = True
                # Mise en page à plusieurs colonnes : beaucoup de mots côte à côte loin l'un de l'autre
                words = p.extract_words()
                if words:
                    mid = p.width / 2
                    left = sum(1 for w in words if w["x1"] < mid - 20)
                    right = sum(1 for w in words if w["x0"] > mid + 20)
                    if min(left, right) > 0.3 * len(words):
                        warnings.append("Mise en page à deux colonnes détectée : certains ATS mélangent l'ordre de lecture.")
            text = "\n".join(parts)
    except ImportError:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = len(reader.pages)
        text = "\n".join((pg.extract_text() or "") for pg in reader.pages)

    text = _clean(text)
    if len(text) < 200:
        warnings.append("Très peu de texte extrait : le PDF est peut-être une image scannée. Un ATS ne pourra pas le lire.")
    if has_tables:
        warnings.append("Tableaux détectés : certains ATS les lisent mal.")
    if has_images:
        warnings.append("Images détectées (photo, logos, icônes) : elles sont ignorées par les ATS.")
    return ParsedDocument(str(path), text, "pdf", sorted(set(warnings)), has_tables, has_images, pages)


def read_docx(path: Path) -> ParsedDocument:
    import docx

    d = docx.Document(str(path))
    parts: list[str] = []
    for para in d.paragraphs:
        parts.append(para.text)
    has_tables = bool(d.tables)
    for table in d.tables:
        for row in table.rows:
            seen = []
            for cell in row.cells:
                t = cell.text.strip()
                if t and t not in seen:
                    seen.append(t)
            parts.append(" | ".join(seen))
    # Zones de texte et en-têtes : souvent ignorés par les ATS
    warnings: list[str] = []
    for section in d.sections:
        header_text = " ".join(p.text for p in section.header.paragraphs).strip()
        if len(header_text) > 20:
            warnings.append("Du contenu est placé dans l'en-tête du document : plusieurs ATS l'ignorent (mets tes coordonnées dans le corps).")
            parts.insert(0, header_text)
    xml = d.element.xml
    if "w:txbxContent" in xml:
        warnings.append("Zones de texte détectées : leur contenu est souvent perdu par les ATS.")
    has_images = bool(d.inline_shapes) or "pic:pic" in xml
    if has_tables:
        warnings.append("Tableaux détectés : certains ATS les lisent mal.")
    if has_images:
        warnings.append("Images détectées (photo, logos, icônes) : elles sont ignorées par les ATS.")
    return ParsedDocument(str(path), _clean("\n".join(parts)), "docx", sorted(set(warnings)), has_tables, has_images)


def read_txt(path: Path) -> ParsedDocument:
    raw = path.read_bytes()
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return ParsedDocument(str(path), _clean(raw.decode(enc)), "txt")
        except UnicodeDecodeError:
            continue
    return ParsedDocument(str(path), _clean(raw.decode("utf-8", "ignore")), "txt")


def read_document(path: str | Path) -> ParsedDocument:
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return read_pdf(p)
    if ext == ".docx":
        return read_docx(p)
    if ext in (".txt", ".md"):
        return read_txt(p)
    if ext == ".doc":
        raise ValueError("Le format .doc (ancien Word) n'est pas lu. Enregistre le fichier en .docx ou en PDF.")
    raise ValueError(f"Format non pris en charge : {ext}")
