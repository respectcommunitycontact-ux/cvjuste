"""Réécriture du CV pour une offre : prompts, boucle anti-slop, contrôle des faits."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

from .antislop import SlopReport, analyze_slop, fact_check
from .ats import ATSResult, OfferInfo, score_cv
from .config import Settings
from .llm import chat_json

Progress = Callable[[str], None]

# ----------------------------------------------------------------- analyse d'offre

OFFER_SYSTEM = """Tu lis des offres d'emploi et tu en extrais les exigences, sans rien inventer.
Réponds uniquement avec un objet JSON."""

OFFER_PROMPT = """Offre d'emploi :
<<<
{offer}
>>>

Renvoie ce JSON :
{{
  "title": "intitulé exact du poste",
  "company": "nom de l'entreprise si présent, sinon chaîne vide",
  "language": "fr" ou "en",
  "years_required": nombre entier d'années d'expérience demandées ou null,
  "must_have": ["compétences, outils, diplômes ou certifications exigés"],
  "nice_to_have": ["ce qui est présenté comme un plus"],
  "responsibilities": ["missions principales, 8 au maximum, en quelques mots"]
}}

Règles :
- Un élément = un terme court tel qu'un recruteur le taperait dans un ATS (« SQL », « Power BI », « gestion de projet »), pas une phrase.
- Reprends les mots de l'offre, ne les traduis pas et ne les reformule pas.
- N'ajoute pas de qualités génériques (« rigueur », « dynamisme ») sauf si l'offre insiste dessus.
"""


def extract_offer(settings: Settings, offer_text: str) -> dict:
    return chat_json(settings, OFFER_SYSTEM, OFFER_PROMPT.format(offer=offer_text[:12000]), temperature=0, max_tokens=2000)


# ----------------------------------------------------------------- réécriture

STRENGTH = {
    "legere": "Réécriture LÉGÈRE : garde au moins 80 % des phrases mot pour mot. Tu changes seulement le titre, le profil, l'ordre des puces et quelques termes pour reprendre le vocabulaire de l'offre là où c'est vrai.",
    "moderee": "Réécriture MODÉRÉE : garde telles quelles les puces déjà concrètes. Reformule seulement les puces vagues ou creuses, réordonne pour mettre en premier ce qui sert l'offre, réécris le profil.",
    "forte": "Réécriture FORTE : tu peux reformuler toutes les puces, mais avec exactement les mêmes faits. Conserve les tournures du candidat qui sonnent bien.",
}

REWRITE_SYSTEM = """Tu aides une personne à adapter SON CV à une offre. Tu écris comme elle écrirait dans un bon jour : simplement, précisément, sans effets. Le résultat doit passer un ATS et être lu par un humain qui a déjà vu mille CV générés par IA et les repère tout de suite.

VÉRITÉ (non négociable)
- N'invente rien : aucun chiffre, outil, employeur, diplôme, date, responsabilité ou résultat qui ne figure ni dans le CV, ni dans les notes du candidat, ni dans la liste des compétences qu'il a confirmées.
- Une compétence de l'offre que le CV ne montre pas : tu ne l'ajoutes pas. Tu poses une question dans "questions".
- Si un résultat chiffré manque, n'en fabrique pas : pose une question (« Combien de rapports par mois ? »).
- Ne gonfle pas le rôle : « participé à » ne devient pas « dirigé ».

MOTS-CLÉS
- Quand le CV décrit déjà une chose que l'offre nomme autrement, utilise le mot de l'offre (ex. le CV dit « tableaux de bord », l'offre dit « dashboards » → reprends le terme de l'offre).
- Chaque mot-clé important doit apparaître dans une expérience concrète, pas seulement dans la liste de compétences.
- Pas de bourrage : un mot-clé apparaît là où il a du sens, une à trois fois.

ÉCRITURE HUMAINE (anti-slop)
- Verbes simples et précis : « mis en place », « réduit », « écrit », « suivi », « formé ». Pas de « spearheaded », « leveraged », « piloté avec brio ».
- Zéro adjectif sur soi : pas de passionné, dynamique, rigoureux, autonome, proactif, motivé, force de proposition, team player, results-driven, detail-oriented.
- Mots interdits : synergie, robuste, innovant, au cœur de, véritable, levier, valeur ajoutée, impactant, seamless, cutting-edge, landscape, foster, delve, pivotal, testament.
- Pas de tiret cadratin (—). Pas d'énumérations en trois adjectifs. Pas de formule « …, permettant de… » ou « …, ce qui a permis… » en série.
- Varie la longueur des puces : certaines tiennent en 5 mots, d'autres en 20. Varie le premier mot.
- Une puce = un fait : ce qui a été fait, sur quoi, avec quoi, et le résultat s'il est connu.
- Le profil : 2 à 3 phrases factuelles (métier, années, domaine, deux ou trois choses que la personne sait faire et que l'offre demande). Pas de « je suis convaincu », pas de déclaration d'intention.
- Garde la voix du candidat : s'il écrit sobrement, reste sobre.

FORMAT ATS
- Une seule colonne, titres de section standards, dates au format « MM/AAAA – MM/AAAA » ou « MM/AAAA – aujourd'hui » (en anglais : « MM/YYYY – Present »).
- Le titre en haut du CV reprend l'intitulé de l'offre s'il correspond réellement au parcours.

Réponds uniquement avec un objet JSON valide."""

REWRITE_PROMPT = """{strength}

Langue du CV à produire : {lang_name}.{translate_note}

OFFRE (titre : {title}{company})
<<<
{offer}
>>>

Exigences relevées dans l'offre :
- Présentes dans le CV : {matched}
- Absentes du CV : {missing}

Compétences absentes du CV que le candidat CONFIRME maîtriser (tu peux les intégrer, sans inventer de contexte précis) : {confirmed}

Notes du candidat (faits vrais utilisables) :
<<<
{notes}
>>>
{sample_block}
CV D'ORIGINE
<<<
{cv}
>>>

Renvoie ce JSON :
{{
  "cv": {{
    "name": "",
    "title": "",
    "contact": ["e-mail", "téléphone", "ville", "LinkedIn"...],
    "summary": "",
    "experience": [{{"role": "", "company": "", "location": "", "dates": "", "bullets": [""]}}],
    "education": [{{"degree": "", "school": "", "dates": "", "details": ""}}],
    "skills": [{{"category": "", "items": [""]}}],
    "languages": [""],
    "extra_sections": [{{"heading": "", "items": [""]}}]
  }},
  "changes": [{{"section": "", "before": "texte d'origine (court)", "after": "nouveau texte (court)", "why": "raison liée à l'offre, en une phrase"}}],
  "questions": ["question précise au candidat sur un fait qui renforcerait le CV s'il est vrai"]
}}
Les 6 changements les plus importants suffisent dans "changes". 3 à 6 questions."""

FIX_PROMPT = """Voici un CV au format JSON. Un contrôle a relevé des tournures creuses ou mécaniques :

{feedback}

Corrige uniquement ces passages. Écris plus simplement, avec des faits du CV. Ne change rien d'autre, n'ajoute aucun fait.
Renvoie le JSON complet du CV (même structure), sans "changes" ni "questions".

{cv_json}"""


@dataclass
class TailorResult:
    cv: dict
    text: str
    changes: list[dict]
    questions: list[str]
    slop: SlopReport
    fact_alerts: list[str]
    ats_before: ATSResult
    ats_after: ATSResult
    rounds: int = 1
    log: list[str] = field(default_factory=list)


HEADINGS = {
    "fr": {"summary": "Profil", "experience": "Expérience professionnelle", "education": "Formation", "skills": "Compétences", "languages": "Langues"},
    "en": {"summary": "Summary", "experience": "Professional Experience", "education": "Education", "skills": "Skills", "languages": "Languages"},
}


def cv_to_text(cv: dict, lang: str = "fr") -> str:
    h = HEADINGS.get(lang, HEADINGS["fr"])
    out: list[str] = []
    if cv.get("name"):
        out.append(cv["name"])
    if cv.get("title"):
        out.append(cv["title"])
    if cv.get("contact"):
        out.append(" | ".join(c for c in cv["contact"] if c))
    if cv.get("summary"):
        out += ["", h["summary"], cv["summary"]]
    if cv.get("experience"):
        out += ["", h["experience"]]
        for e in cv["experience"]:
            head = " – ".join(x for x in (e.get("role"), e.get("company"), e.get("location")) if x)
            out.append(f"{head} | {e.get('dates', '')}".strip(" |"))
            out += [f"- {b}" for b in e.get("bullets", []) if b]
    if cv.get("education"):
        out += ["", h["education"]]
        for e in cv["education"]:
            head = " – ".join(x for x in (e.get("degree"), e.get("school")) if x)
            out.append(f"{head} | {e.get('dates', '')}".strip(" |"))
            if e.get("details"):
                out.append(e["details"])
    if cv.get("skills"):
        out += ["", h["skills"]]
        for s in cv["skills"]:
            items = ", ".join(i for i in s.get("items", []) if i)
            out.append(f"{s['category']} : {items}" if s.get("category") else items)
    if cv.get("languages"):
        out += ["", h["languages"], ", ".join(cv["languages"])]
    for sec in cv.get("extra_sections", []) or []:
        if sec.get("items"):
            out += ["", sec.get("heading", "")]
            out += [f"- {i}" for i in sec["items"]]
    return "\n".join(out).strip()


def tailor_cv(
    settings: Settings,
    cv_text: str,
    offer: OfferInfo,
    ats_before: ATSResult,
    confirmed: list[str],
    progress: Progress = lambda s: None,
    max_fix_rounds: int = 2,
) -> TailorResult:
    lang = offer.language
    lang_name = "français" if lang == "fr" else "anglais"
    translate_note = ""
    if ats_before.cv_language != lang:
        translate_note = f" Le CV d'origine est dans une autre langue : traduis-le en {lang_name} naturel, comme l'écrirait un natif, sans calque."
    sample_block = ""
    if settings.writing_sample.strip():
        sample_block = f"\nExemple de texte écrit par le candidat (pour caler le ton, pas le contenu) :\n<<<\n{settings.writing_sample.strip()[:2500]}\n>>>\n"

    prompt = REWRITE_PROMPT.format(
        strength=STRENGTH.get(settings.rewrite_strength, STRENGTH["moderee"]),
        lang_name=lang_name,
        translate_note=translate_note,
        title=offer.title or "?",
        company=f", entreprise : {offer.company}" if offer.company else "",
        offer=offer.text[:10000],
        matched=", ".join(r.label for r in ats_before.matched) or "aucune",
        missing=", ".join(r.label for r in ats_before.missing) or "aucune",
        confirmed=", ".join(confirmed) or "aucune",
        notes=settings.candidate_notes.strip() or "(aucune)",
        sample_block=sample_block,
        cv=cv_text[:15000],
    )
    progress("Réécriture du CV en cours…")
    data = chat_json(settings, REWRITE_SYSTEM, prompt, temperature=0.7, max_tokens=8000)
    cv = data.get("cv") or data
    changes = data.get("changes", []) or []
    questions = [str(q) for q in (data.get("questions", []) or [])]
    log = ["Première version rédigée."]

    text = cv_to_text(cv, lang)
    slop = analyze_slop(text, lang)
    rounds = 1
    best = (len(slop.findings) + len(slop.style_notes), cv, text, slop)
    while (slop.findings or slop.style_notes) and rounds <= max_fix_rounds:
        progress(f"Contrôle anti-slop : {len(slop.findings) + len(slop.style_notes)} point(s) à corriger (passe {rounds})…")
        log.append(f"Passe anti-slop {rounds} : " + "; ".join(f.match for f in slop.findings[:6]) + ("; " if slop.findings and slop.style_notes else "") + "; ".join(n.split(":")[0] for n in slop.style_notes))
        fixed = chat_json(
            settings,
            REWRITE_SYSTEM,
            FIX_PROMPT.format(feedback=slop.as_feedback(), cv_json=json.dumps(cv, ensure_ascii=False, indent=1)),
            temperature=0.5,
            max_tokens=8000,
        )
        cv = fixed.get("cv") or fixed
        text = cv_to_text(cv, lang)
        slop = analyze_slop(text, lang)
        rounds += 1
        n = len(slop.findings) + len(slop.style_notes)
        if n < best[0]:
            best = (n, cv, text, slop)
    _, cv, text, slop = best

    progress("Vérification des faits et nouveau score…")
    reference = cv_text + "\n" + settings.candidate_notes
    alerts = fact_check(reference, text, [r.label for r in ats_before.missing if r.source != "offre"], confirmed)
    ats_after = score_cv(text, offer)
    return TailorResult(cv, text, changes, questions, slop, alerts, ats_before, ats_after, rounds, log)
