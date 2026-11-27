"""Analyse d'offre et score ATS.

Le score est calculé localement, de façon déterministe : le même CV et la même offre
donnent toujours le même résultat. L'IA peut enrichir la liste des exigences de l'offre,
mais elle ne note jamais le CV elle-même (un LLM qui note varie d'un essai à l'autre).

Aucun ATS du marché n'utilise une formule publique : ce score reproduit ce que la plupart
vérifient (mots-clés, intitulé, sections lisibles, coordonnées, format exploitable).
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from .skills_data import AMBIGUOUS, SKILLS, SOFT
from .textutils import STOPWORDS, contains_term, detect_language, norm, strip_accents, tokens

MUST_MARKERS = ("indispensable", "obligatoire", "exige", "requis", "required", "must", "maitrise", "solide", "strong", "imperatif", "essential")
NICE_MARKERS = ("atout", "un plus", "apprecie", "souhaite", "bonus", "nice to have", "preferred", "is a plus", "would be a plus", "ideally", "idealement", "serait un")
REQ_HEADINGS = ("profil", "competences", "requirements", "qualifications", "what you bring", "ce que vous apportez", "vous avez", "you have", "must have", "prerequis", "skills")


@dataclass
class Requirement:
    label: str
    variants: list[str]
    importance: str = "normal"  # must | normal | nice
    soft: bool = False
    source: str = "dictionnaire"  # dictionnaire | offre | IA
    found: bool = False
    where: str = ""  # experience | skills | ailleurs

    @property
    def weight(self) -> float:
        w = {"must": 3.0, "normal": 2.0, "nice": 1.0}[self.importance]
        return w * (0.5 if self.soft else 1.0)


@dataclass
class OfferInfo:
    text: str
    language: str
    title: str
    company: str = ""
    years_required: int | None = None
    requirements: list[Requirement] = field(default_factory=list)
    responsibilities: list[str] = field(default_factory=list)


@dataclass
class ScoreLine:
    label: str
    points: float
    maximum: float
    detail: str


@dataclass
class ATSResult:
    score: int
    lines: list[ScoreLine]
    matched: list[Requirement]
    missing: list[Requirement]
    recommendations: list[str]
    cv_language: str
    offer_language: str
    cv_years: float
    sections: dict[str, bool]


# --------------------------------------------------------------------------- offre

def _offer_title(text: str) -> str:
    for line in text.splitlines():
        l = line.strip(" -•*#\t")
        if not l:
            continue
        if re.search(r"\b(h/f|f/h|m/f|f/m|\(h/f\))\b", l, re.I) or len(l.split()) <= 10:
            return re.sub(r"\s*[-–|]\s*(cdi|cdd|stage|freelance|full[- ]time).*$", "", l, flags=re.I)[:90]
    return ""


def _years_required(text: str) -> int | None:
    n = norm(text)
    vals = []
    for m in re.finditer(r"(\d{1,2})\s*(?:\+|ans?\s*\+|a\s*\d{1,2}|-\s*\d{1,2})?\s*(?:ans|annees|years?|yrs)", n):
        ctx = n[max(0, m.start() - 60): m.end() + 60]
        if any(k in ctx for k in ("experience", "exp.", "minimum", "au moins", "at least")):
            v = int(m.group(1))
            if 0 < v <= 25:
                vals.append(v)
    return min(vals) if vals else None


def _line_importance(line_norm: str, in_req_zone: bool) -> str:
    if any(k in line_norm for k in NICE_MARKERS):
        return "nice"
    if any(k in line_norm for k in MUST_MARKERS):
        return "must"
    return "must" if in_req_zone else "normal"


def _match_variant(text_norm: str, text_raw_noaccent: str, variant: str) -> bool:
    if variant in AMBIGUOUS:
        # exige une majuscule initiale dans le texte d'origine
        pat = r"(?<![A-Za-z0-9])" + re.escape(variant[0].upper() + variant[1:]) + r"(?![A-Za-z0-9])"
        pat_up = r"(?<![A-Za-z0-9])" + re.escape(variant.upper()) + r"(?![A-Za-z0-9])"
        return bool(re.search(pat, text_raw_noaccent) or re.search(pat_up, text_raw_noaccent))
    return contains_term(text_norm, variant)


def analyze_offer(text: str) -> OfferInfo:
    lang = detect_language(text)
    info = OfferInfo(text=text, language=lang, title=_offer_title(text), years_required=_years_required(text))

    # importance par ligne
    lines = text.splitlines()
    in_req = False
    line_info: list[tuple[str, str, str]] = []  # (raw, norm, importance)
    for raw in lines:
        ln = norm(raw)
        if len(ln.split()) <= 6 and any(h in ln for h in REQ_HEADINGS):
            in_req = True
        elif len(ln.split()) <= 6 and any(h in ln for h in ("missions", "responsabilites", "responsibilities", "what you will do", "vos missions", "avantages", "benefits", "a propos", "about us")):
            in_req = False
        line_info.append((raw, ln, _line_importance(ln, in_req)))

    order = {"must": 3, "normal": 2, "nice": 1}
    found: dict[str, Requirement] = {}
    for label, variants in SKILLS.items():
        for raw, ln, imp in line_info:
            raw_na = strip_accents(raw)
            if any(_match_variant(ln, raw_na, v) for v in variants):
                req = found.get(label)
                if req is None:
                    found[label] = Requirement(label, variants, imp, label in SOFT)
                elif order[imp] > order[req.importance]:
                    req.importance = imp
    info.requirements = list(found.values())

    # Mots-clés propres à l'offre, hors dictionnaire : n-grammes répétés
    known = {v for r in info.requirements for v in r.variants}
    toks = [t for t in tokens(text)]
    grams: Counter[str] = Counter()
    for n in (1, 2, 3):
        for i in range(len(toks) - n + 1):
            g = toks[i:i + n]
            if g[0] in STOPWORDS or g[-1] in STOPWORDS or any(t.isdigit() for t in g):
                continue
            if n == 1 and (len(g[0]) < 4 or g[0] in STOPWORDS):
                continue
            grams[" ".join(g)] += 1
    extra = []
    ranked = sorted(grams.items(), key=lambda kv: -kv[1] * (1 + 0.6 * kv[0].count(" ")))
    for g, c in ranked[:80]:
        if c < 2 or g in known or any(g in k or k in g for k in known):
            continue
        if any(g in e or e in g for e in extra):
            continue
        extra.append(g)
        if len(extra) >= 10:
            break
    for g in extra:
        info.requirements.append(Requirement(g, [g], "normal", False, "offre"))
    return info


def merge_ai_requirements(info: OfferInfo, ai: dict) -> OfferInfo:
    """Fusionne l'extraction faite par l'IA (must_have / nice_to_have) avec l'analyse locale."""
    if ai.get("title"):
        info.title = str(ai["title"])[:90]
    if ai.get("company"):
        info.company = str(ai["company"])[:60]
    if isinstance(ai.get("years_required"), int) and 0 < ai["years_required"] <= 25:
        info.years_required = ai["years_required"]
    info.responsibilities = [str(x) for x in ai.get("responsibilities", [])][:12]

    by_variant = {v: r for r in info.requirements for v in r.variants}
    # les n-grammes bruts sont remplacés par la liste de l'IA, plus fiable
    info.requirements = [r for r in info.requirements if r.source != "offre"]
    by_variant = {v: r for r in info.requirements for v in r.variants}

    for key, imp in (("must_have", "must"), ("nice_to_have", "nice")):
        for item in ai.get(key, []) or []:
            label = str(item).strip()
            if not label or len(label) > 60:
                continue
            n = norm(label)
            # rattache au dictionnaire si possible
            hit = by_variant.get(n)
            if hit is None:
                for lab, variants in SKILLS.items():
                    if n == norm(lab) or n in variants:
                        hit = next((r for r in info.requirements if r.label == lab), None)
                        if hit is None:
                            hit = Requirement(lab, variants, imp, lab in SOFT, "IA")
                            info.requirements.append(hit)
                        break
            if hit is not None:
                if imp == "must":
                    hit.importance = "must"
                continue
            req = Requirement(label, [n], imp, False, "IA")
            info.requirements.append(req)
            by_variant[n] = req
    return info


# --------------------------------------------------------------------------- CV

SECTION_PATTERNS = {
    "experience": r"(experiences?( professionnelles?)?|parcours( professionnel)?|work experience|professional experience|employment( history)?|experience)",
    "education": r"(formations?|education|etudes|diplomes?|academic( background)?|cursus)",
    "skills": r"(competences( techniques| cles)?|skills|technical skills|savoir[- ]faire|outils|expertise|core competencies)",
    "summary": r"(profil( professionnel)?|resume|a propos|summary|profile|about me|objectif|professional summary)",
    "languages": r"(langues|languages)",
}


def split_sections(cv_text: str) -> dict[str, str]:
    """Découpe le CV selon ses titres de section. Clé 'top' = ce qui précède le premier titre."""
    out: dict[str, list[str]] = {"top": []}
    current = "top"
    for raw in cv_text.splitlines():
        ln = norm(raw).strip(" :-")
        matched = None
        if 0 < len(ln.split()) <= 4:
            for key, pat in SECTION_PATTERNS.items():
                if re.fullmatch(pat, ln):
                    matched = key
                    break
        if matched:
            current = matched
            out.setdefault(current, [])
        else:
            out.setdefault(current, []).append(raw)
    return {k: "\n".join(v) for k, v in out.items()}


MONTHS = r"(?:jan|janv|fev|feb|mar|mars|avr|apr|mai|may|juin|jun|juil|jul|aou|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
PRESENT = r"(?:present|aujourd'hui|aujourdhui|ce jour|actuel|current|now|en cours|today)"


def experience_years(text: str) -> float:
    """Additionne les périodes 'AAAA - AAAA' / 'MM/AAAA - présent' en fusionnant les chevauchements."""
    n = norm(text)
    this_year = date.today().year + (date.today().month - 1) / 12
    periods = []
    pat = re.compile(
        rf"(?:(\d{{1,2}})[/.-]|{MONTHS}\s*)?((?:19|20)\d{{2}})\s*(?:-|a|au|to|until|jusqu'a)\s*(?:(?:(\d{{1,2}})[/.-]|{MONTHS}\s*)?((?:19|20)\d{{2}})|{PRESENT})"
    )
    for m in pat.finditer(n):
        m1 = int(m.group(1)) if m.group(1) else 1
        start = int(m.group(2)) + (min(max(m1, 1), 12) - 1) / 12
        if m.group(4):
            m2 = int(m.group(3)) if m.group(3) else 12
            end = int(m.group(4)) + (min(max(m2, 1), 12) - 1) / 12
        else:
            end = this_year
        if start <= end <= this_year + 1 and end - start < 45:
            periods.append((start, end))
    for m in re.finditer(r"depuis\s+(?:\d{1,2}[/.-])?((?:19|20)\d{2})|since\s+((?:19|20)\d{2})", n):
        y = int(m.group(1) or m.group(2))
        periods.append((y, this_year))
    if not periods:
        return 0.0
    periods.sort()
    total, (cs, ce) = 0.0, periods[0]
    for s, e in periods[1:]:
        if s <= ce:
            ce = max(ce, e)
        else:
            total += ce - cs
            cs, ce = s, e
    total += ce - cs
    return round(total, 1)


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{1,4}\)?[\s.-]?){3,6}\d{2,4}")
LINKEDIN_RE = re.compile(r"linkedin\.com/in/|linkedin", re.I)


def score_cv(cv_text: str, offer: OfferInfo, parse_warnings: list[str] | None = None) -> ATSResult:
    parse_warnings = parse_warnings or []
    cv_norm = norm(cv_text)
    cv_raw_na = strip_accents(cv_text)
    sections = split_sections(cv_text)
    exp_norm = norm(sections.get("experience", "") + "\n" + sections.get("top", ""))
    skills_norm = norm(sections.get("skills", ""))
    lines: list[ScoreLine] = []
    recos: list[str] = []

    # 1. Mots-clés (50 pts)
    reqs = [Requirement(r.label, r.variants, r.importance, r.soft, r.source) for r in offer.requirements]
    total_w = sum(r.weight for r in reqs) or 1.0
    got_w = 0.0
    for r in reqs:
        if any(_match_variant(cv_norm, cv_raw_na, v) for v in r.variants):
            r.found = True
            if any(contains_term(exp_norm, v) for v in r.variants):
                r.where = "experience"
                got_w += r.weight
            elif any(contains_term(skills_norm, v) for v in r.variants):
                r.where = "skills"
                got_w += r.weight * 0.85  # cité, mais pas illustré par une expérience
            else:
                r.where = "ailleurs"
                got_w += r.weight * 0.9
    kw_pts = 50 * got_w / total_w
    matched = [r for r in reqs if r.found]
    missing = sorted([r for r in reqs if not r.found], key=lambda r: -r.weight)
    lines.append(ScoreLine("Mots-clés de l'offre", kw_pts, 50, f"{len(matched)} trouvés sur {len(reqs)}"))
    must_missing = [r.label for r in missing if r.importance == "must"]
    if must_missing:
        recos.append("Exigences importantes absentes du CV : " + ", ".join(must_missing[:8]) + ". Ajoute seulement celles que tu maîtrises vraiment, avec un exemple concret.")
    only_skills = [r.label for r in matched if r.where == "skills" and not r.soft]
    if only_skills:
        recos.append("Ces compétences sont listées mais jamais illustrées dans tes expériences : " + ", ".join(only_skills[:6]) + ". Une ligne d'expérience qui les montre en action pèse plus lourd.")

    # 2. Intitulé du poste (10 pts)
    title_toks = [t for t in tokens(offer.title) if t not in STOPWORDS and len(t) > 2 and t not in ("h/f", "f/h")]
    if title_toks:
        top_norm = norm("\n".join(cv_text.splitlines()[:15]))
        in_top = sum(contains_term(top_norm, t) for t in title_toks) / len(title_toks)
        anywhere = sum(contains_term(cv_norm, t) for t in title_toks) / len(title_toks)
        t_pts = 10 * max(in_top, anywhere * 0.6)
        lines.append(ScoreLine("Intitulé du poste", t_pts, 10, f"« {offer.title} »"))
        if in_top < 0.6:
            recos.append(f"L'intitulé visé (« {offer.title} ») n'apparaît pas en haut du CV. Si c'est cohérent avec ton parcours, reprends-le dans ton titre.")
    else:
        lines.append(ScoreLine("Intitulé du poste", 10, 10, "intitulé non détecté dans l'offre"))

    # 3. Expérience (10 pts)
    years = experience_years(sections.get("experience") or cv_text)
    if offer.years_required:
        ratio = min(1.0, years / offer.years_required) if years else 0.0
        e_pts = 10 * ratio
        lines.append(ScoreLine("Années d'expérience", e_pts, 10, f"≈ {years:g} an(s) détecté(s) pour {offer.years_required} demandé(s)"))
        if years == 0:
            recos.append("Aucune période datée lisible dans tes expériences. Écris les dates au format « 03/2021 – 06/2024 » ou « 2021 – aujourd'hui ».")
    else:
        lines.append(ScoreLine("Années d'expérience", 10, 10, f"pas d'exigence chiffrée (≈ {years:g} an(s) détecté(s))"))

    # 4. Sections standard (12 pts)
    sec = {k: k in sections and bool(sections[k].strip()) for k in ("experience", "education", "skills", "summary", "languages")}
    s_pts = 4 * sec["experience"] + 3 * sec["education"] + 3 * sec["skills"] + 2 * sec["summary"]
    names = {"experience": "Expérience", "education": "Formation", "skills": "Compétences", "summary": "Profil"}
    absent = [names[k] for k in names if not sec[k]]
    lines.append(ScoreLine("Sections reconnues", s_pts, 12, "toutes présentes" if not absent else "manquantes : " + ", ".join(absent)))
    if absent:
        recos.append("Titres de section non reconnus : " + ", ".join(absent) + ". Utilise des intitulés classiques (« Expérience professionnelle », « Formation », « Compétences »).")

    # 5. Coordonnées (6 pts)
    head = cv_text[:1500]
    has_mail = bool(EMAIL_RE.search(head))
    has_phone = bool(PHONE_RE.search(head))
    has_li = bool(LINKEDIN_RE.search(cv_text))
    c_pts = 3 * has_mail + 2 * has_phone + 1 * has_li
    missing_c = [n for n, ok in (("e-mail", has_mail), ("téléphone", has_phone), ("LinkedIn", has_li)) if not ok]
    lines.append(ScoreLine("Coordonnées", c_pts, 6, "complètes" if not missing_c else "manquant : " + ", ".join(missing_c)))
    if missing_c:
        recos.append("Coordonnées introuvables en haut du CV : " + ", ".join(missing_c) + ".")

    # 6. Format lisible (12 pts)
    f_pts = 12.0
    notes = []
    wc = len(cv_text.split())
    if wc < 250:
        f_pts -= 4
        notes.append("CV très court")
        recos.append(f"Le CV ne fait que {wc} mots : un ATS a peu de matière à comparer.")
    elif wc > 1300:
        f_pts -= 3
        notes.append("CV très long")
        recos.append(f"Le CV fait {wc} mots : vise une à deux pages, en coupant ce qui ne sert pas l'offre.")
    for w in parse_warnings:
        f_pts -= 2.5
        notes.append(w.split(":")[0].lower())
    weird = len(re.findall(r"[^\w\s.,;:!?()'\"/@+#%&€$£-]", cv_text)) / max(1, len(cv_text))
    if weird > 0.02:
        f_pts -= 2
        notes.append("beaucoup de symboles")
    f_pts = max(0.0, f_pts)
    lines.append(ScoreLine("Format lisible par un ATS", f_pts, 12, "rien à signaler" if not notes else "; ".join(notes)))
    recos.extend(parse_warnings)

    cv_lang = detect_language(cv_text)
    if cv_lang != offer.language:
        recos.insert(0, f"Le CV est en {'anglais' if cv_lang == 'en' else 'français'} et l'offre en {'anglais' if offer.language == 'en' else 'français'}. Beaucoup d'ATS comparent les mots tels quels : envoie le CV dans la langue de l'offre.")

    total = round(sum(l.points for l in lines))
    return ATSResult(total, lines, matched, missing, recos, cv_lang, offer.language, years, sec)
