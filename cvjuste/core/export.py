"""Export du CV ajusté en DOCX et PDF, mise en page simple et lisible par les ATS."""
from __future__ import annotations

from pathlib import Path

from .rewrite import HEADINGS


def _sections(cv: dict, lang: str):
    """Itère sur (titre, liste de blocs) ; un bloc = (ligne principale, date, puces, texte)."""
    h = HEADINGS.get(lang, HEADINGS["fr"])
    if cv.get("summary"):
        yield h["summary"], [("", "", [], cv["summary"])]
    if cv.get("experience"):
        blocks = []
        for e in cv["experience"]:
            head = " – ".join(x for x in (e.get("role"), e.get("company"), e.get("location")) if x)
            blocks.append((head, e.get("dates", ""), [b for b in e.get("bullets", []) if b], ""))
        yield h["experience"], blocks
    if cv.get("education"):
        blocks = []
        for e in cv["education"]:
            head = " – ".join(x for x in (e.get("degree"), e.get("school")) if x)
            blocks.append((head, e.get("dates", ""), [], e.get("details", "")))
        yield h["education"], blocks
    if cv.get("skills"):
        lines = []
        for s in cv["skills"]:
            items = ", ".join(i for i in s.get("items", []) if i)
            lines.append(f"{s['category']} : {items}" if s.get("category") else items)
        yield h["skills"], [("", "", [], "\n".join(lines))]
    if cv.get("languages"):
        yield h["languages"], [("", "", [], ", ".join(cv["languages"]))]
    for sec in cv.get("extra_sections", []) or []:
        if sec.get("items"):
            yield sec.get("heading", ""), [("", "", list(sec["items"]), "")]


def export_docx(cv: dict, path: str | Path, lang: str = "fr") -> None:
    import docx
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    d = docx.Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Cm(1.8)
        s.left_margin = s.right_margin = Cm(2)
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)
    st.paragraph_format.space_after = Pt(2)
    # police aussi pour les caractères est-asiatiques / accentués sous Word
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    text_width = d.sections[0].page_width - d.sections[0].left_margin - d.sections[0].right_margin

    p = d.add_paragraph()
    r = p.add_run(cv.get("name", ""))
    r.bold = True
    r.font.size = Pt(18)
    if cv.get("title"):
        p = d.add_paragraph()
        r = p.add_run(cv["title"])
        r.font.size = Pt(12)
        r.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
    if cv.get("contact"):
        d.add_paragraph(" | ".join(c for c in cv["contact"] if c))

    def heading(text: str):
        p = d.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text.upper())
        r.bold = True
        r.font.size = Pt(11)
        # filet sous le titre (bordure de paragraphe : lisible par les ATS, contrairement à une image)
        pPr = p._p.get_or_add_pPr()
        bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "999999")):
            bottom.set(qn(k), v)
        bdr.append(bottom)
        pPr.append(bdr)

    for title, blocks in _sections(cv, lang):
        heading(title)
        for head, dates, bullets, text in blocks:
            if head:
                p = d.add_paragraph()
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.tab_stops.add_tab_stop(text_width, WD_TAB_ALIGNMENT.RIGHT)
                p.add_run(head).bold = True
                if dates:
                    p.add_run("\t" + dates)
            for b in bullets:
                bp = d.add_paragraph(b, style="List Bullet")
                bp.paragraph_format.space_after = Pt(1)
            if text:
                for line in text.split("\n"):
                    d.add_paragraph(line)
    d.core_properties.title = f"CV {cv.get('name', '')}".strip()
    d.core_properties.author = cv.get("name", "")
    d.save(str(path))


def export_pdf(cv: dict, path: str | Path, lang: str = "fr") -> None:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import HRFlowable, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    font, bold = _register_fonts()
    base = ParagraphStyle("base", fontName=font, fontSize=10, leading=13.5, alignment=TA_LEFT)
    s_name = ParagraphStyle("name", parent=base, fontName=bold, fontSize=18, leading=22)
    s_title = ParagraphStyle("title", parent=base, fontSize=12, leading=15, textColor=colors.HexColor("#333333"))
    s_head = ParagraphStyle("head", parent=base, fontName=bold, fontSize=11, spaceBefore=10, spaceAfter=2)
    s_bold = ParagraphStyle("bold", parent=base, fontName=bold)
    s_date = ParagraphStyle("date", parent=base, alignment=2)

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title=f"CV {cv.get('name', '')}", author=cv.get("name", ""))
    width = A4[0] - 4 * cm
    flow = [Paragraph(escape(cv.get("name", "")), s_name)]
    if cv.get("title"):
        flow.append(Paragraph(escape(cv["title"]), s_title))
    if cv.get("contact"):
        flow.append(Paragraph(escape(" | ".join(c for c in cv["contact"] if c)), base))

    for title, blocks in _sections(cv, lang):
        flow.append(Paragraph(escape(title.upper()), s_head))
        flow.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#999999"), spaceAfter=4))
        for head, dates, bullets, text in blocks:
            if head:
                t = Table([[Paragraph(escape(head), s_bold), Paragraph(escape(dates), s_date)]], colWidths=[width * 0.72, width * 0.28])
                t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 3), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                flow.append(t)
            if bullets:
                flow.append(ListFlowable([ListItem(Paragraph(escape(b), base), leftIndent=12) for b in bullets], bulletType="bullet", start="•", leftIndent=12, bulletFontName=font))
            if text:
                for line in text.split("\n"):
                    flow.append(Paragraph(escape(line), base))
        flow.append(Spacer(1, 2))
    doc.build(flow)


def _register_fonts() -> tuple[str, str]:
    """Utilise une police système avec accents si disponible, sinon Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        ("C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg, bld in candidates:
        if Path(reg).exists() and Path(bld).exists():
            try:
                pdfmetrics.registerFont(TTFont("CVSans", reg))
                pdfmetrics.registerFont(TTFont("CVSans-Bold", bld))
                return "CVSans", "CVSans-Bold"
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold"
