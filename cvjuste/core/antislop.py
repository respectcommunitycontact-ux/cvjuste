"""Détecteur de « slop » : tournures creuses, clichés de CV et tics d'écriture de l'IA.

Deux usages :
1. signaler à l'utilisateur ce qui sonne faux dans son CV ;
2. vérifier chaque réécriture de l'IA et lui renvoyer les lignes fautives.

Plus un garde-fou factuel : tout chiffre, date, nom ou compétence qui apparaît dans
la version réécrite sans exister dans l'original est signalé (l'IA a pu l'inventer).
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass

from .textutils import contains_term, norm, strip_accents

# (motif normalisé, explication, suggestion)
SLOP_FR: list[tuple[str, str, str]] = [
    (r"passionne(e)? (par|de)", "« passionné » ne prouve rien", "montre ce que tu as fait de cette passion"),
    (r"\bdynamique\b", "adjectif vide", "remplace par un fait"),
    (r"force de proposition", "cliché de CV", "cite une proposition que tu as faite et ce qu'elle a donné"),
    (r"\bfort(e)? d'une (solide |longue |riche |premiere )?experience", "formule toute faite", "commence par l'expérience elle-même"),
    (r"\brigoureu(x|se)\b.*\b(autonome|motive)", "liste d'adjectifs sur soi", "garde-en un et prouve-le"),
    (r"\bautonome et (rigoureux|motive|dynamique)", "liste d'adjectifs sur soi", "garde-en un et prouve-le"),
    (r"(dans|au sein d')un (monde|environnement|contexte) en (constante|perpetuelle) evolution", "phrase d'introduction creuse", "supprime-la"),
    (r"\bau coeur de\b", "tic d'écriture de l'IA", "dis simplement où"),
    (r"\bveritable\b", "intensif inutile", "supprime"),
    (r"\bsynergie", "jargon", "dis qui travaillait avec qui"),
    (r"\bproactif|\bproactive", "mot creux", "décris l'initiative"),
    (r"\binnovant(e|es|s)?\b", "affirmation non prouvée", "dis ce qui était nouveau"),
    (r"\brobuste\b", "tic d'écriture de l'IA", "précise : rapide, fiable, testé ?"),
    (r"\bsolide(s)? (experience|competences|connaissances)", "affirmation vague", "chiffre la durée ou le périmètre"),
    (r"\bexcellent(e)?s? (capacite|qualite|sens)", "auto-évaluation", "laisse les faits parler"),
    (r"\bcapacite d'adaptation\b", "cliché de CV", "raconte une adaptation précise"),
    (r"\bsens (aigu|du detail aigu)", "cliché de CV", "donne un exemple"),
    (r"\bmettre a profit\b", "formule toute faite", "dis ce que tu feras"),
    (r"\bvaleur ajoutee\b", "jargon", "dis le résultat"),
    (r"\bleviers?\b", "jargon de conseil", "nomme l'action"),
    (r"\bpiloter? avec brio\b|\bavec brio\b", "emphase", "supprime"),
    (r"\bgrace a mon (expertise|savoir-faire)", "auto-promotion", "décris le geste technique"),
    (r"\bje suis convaincu(e)? que\b", "formule de lettre de motivation", "supprime dans un CV"),
    (r"\bsavoir-etre\b", "jargon RH", "montre-le par un fait"),
    (r"\bpersonne (de confiance|ressource)\b", "auto-évaluation", "dis qui te sollicitait et pour quoi"),
    (r"\bhautement\b", "intensif", "supprime"),
    (r"\bimpactant(e|s)?\b", "anglicisme creux", "dis l'effet mesuré"),
    (r"\bcontribuer activement\b|\bparticiper activement\b|\bparticipation active\b", "« activement » n'ajoute rien", "dis ce que tu as fait"),
    (r"\bresponsable de\b", "décrit un poste, pas une action", "commence par un verbe d'action"),
    (r"\bdivers(es)? (taches|missions|projets|reportings?|travaux|dossiers|outils|sujets)\b", "flou", "nomme-les"),
    (r"\bplusieurs (taches|missions|projets)\b", "flou", "donne le nombre ou nomme-les"),
]

SLOP_EN: list[tuple[str, str, str]] = [
    (r"\bpassionate( about)?\b", "proves nothing", "show what you did with it"),
    (r"\bresults[- ]driven\b|\bresults[- ]oriented\b", "CV cliché", "state a result"),
    (r"\bdetail[- ]oriented\b", "self-assessment", "give an example"),
    (r"\bproven track record\b", "CV cliché", "cite the record"),
    (r"\bteam player\b", "CV cliché", "describe the collaboration"),
    (r"\bself[- ]starter\b|\bgo[- ]getter\b", "CV cliché", "describe the initiative"),
    (r"\bdynamic\b", "empty adjective", "replace with a fact"),
    (r"\bsynerg", "jargon", "say who worked with whom"),
    (r"\bleverag(e|ed|ing)\b", "AI / corporate tic", "use 'used'"),
    (r"\butiliz(e|ed|ing)\b", "inflated word", "use 'used'"),
    (r"\bspearhead(ed|ing)?\b", "AI tic", "use 'led' or 'started'"),
    (r"\bspearheaded\b", "AI tic", "use 'led'"),
    (r"\bdelv(e|ed|ing)\b", "AI tic", "remove"),
    (r"\btapestry\b|\btestament to\b|\bpivotal\b", "AI tic", "remove"),
    (r"\bfoster(ed|ing)?\b", "AI tic", "use a plain verb"),
    (r"\bshowcas(e|ed|ing)\b", "AI tic", "use 'showed'"),
    (r"\bseamless(ly)?\b", "AI tic", "say what worked"),
    (r"\bcutting[- ]edge\b|\bstate[- ]of[- ]the[- ]art\b", "buzzword", "name the technology"),
    (r"\bin today'?s (fast[- ]paced|ever[- ]changing|dynamic)", "empty opener", "remove"),
    (r"\bfast[- ]paced environment\b", "CV cliché", "remove"),
    (r"\bthink(ing)? outside the box\b", "cliché", "describe the idea"),
    (r"\bgo(es)? above and beyond\b", "cliché", "say what you did"),
    (r"\brobust\b", "AI tic", "say: fast, tested, reliable?"),
    (r"\binnovative\b", "unproven claim", "say what was new"),
    (r"\bresponsible for\b", "describes a job, not an action", "start with an action verb"),
    (r"\bhelped to\b|\bassisted in\b", "weak framing", "say what you actually did"),
    (r"\bvarious (tasks|projects|duties)\b", "vague", "name them"),
    (r"\bstrong communication skills\b|\bexcellent communication skills\b", "self-assessment", "show it"),
    (r"\bhighly (motivated|skilled|organized)\b", "self-assessment", "prove it"),
    (r"\bnavigat(e|ed|ing) (complex|the)\b", "AI tic", "say what you dealt with"),
    (r"\b(landscape|realm|ecosystem)\b", "AI tic", "be concrete"),
    (r"\bempower(ed|ing)?\b", "jargon", "say what you enabled"),
    (r"\bstreamlin(e|ed|ing)\b", "overused verb", "say what got faster, by how much"),
]


@dataclass
class SlopFinding:
    line_no: int
    line: str
    match: str
    reason: str
    suggestion: str


@dataclass
class SlopReport:
    score: int  # 100 = naturel
    findings: list[SlopFinding]
    style_notes: list[str]

    def as_feedback(self) -> str:
        """Texte renvoyé à l'IA pour qu'elle corrige ses propres tics."""
        out = []
        for f in self.findings:
            out.append(f"- Ligne « {f.line.strip()[:160]} » : « {f.match} » ({f.reason}) → {f.suggestion}")
        out.extend(f"- {n}" for n in self.style_notes)
        return "\n".join(out)


def _is_bullet(line: str) -> bool:
    return bool(re.match(r"^\s*([-•*▪●◦–]|\d+[.)])\s+", line))


def analyze_slop(text: str, lang: str = "fr") -> SlopReport:
    rules = SLOP_FR + SLOP_EN if lang == "fr" else SLOP_EN + SLOP_FR
    findings: list[SlopFinding] = []
    lines = text.splitlines()
    for i, raw in enumerate(lines, 1):
        ln = norm(raw)
        if not ln:
            continue
        line_matches: list[str] = []
        for pat, reason, sugg in rules:
            m = re.search(pat, ln)
            if m and not any(m.group(0) in prev or prev in m.group(0) for prev in line_matches):
                line_matches.append(m.group(0))
                findings.append(SlopFinding(i, raw, m.group(0), reason, sugg))

    notes: list[str] = []
    # Tirets cadratins : signature fréquente de texte généré
    em = text.count("—")
    if em >= 3:
        notes.append(f"{em} tirets cadratins (—) : signature typique de texte généré. Utilise des virgules, des deux-points ou des phrases courtes.")
    # Puces trop uniformes
    bullets = [re.sub(r"^\s*\S+\s+", "", l) for l in lines if _is_bullet(l)]
    if len(bullets) >= 6:
        lens = [len(b.split()) for b in bullets]
        mean = statistics.mean(lens)
        if mean and statistics.pstdev(lens) / mean < 0.18:
            notes.append("Les puces ont presque toutes la même longueur : ça sonne mécanique. Alterne lignes courtes et lignes plus détaillées.")
        first = Counter_first([norm(b).split(" ")[0] for b in bullets if b.strip()])
        if first and first[1] >= max(3, len(bullets) // 3):
            notes.append(f"{first[1]} puces commencent par « {first[0]} » : varie les verbes.")
        # Structure « verbe, en faisant X, ce qui a permis Y » répétée
        pattern_count = sum(bool(re.search(r",\s*(ce qui a permis|permettant|resulting in|leading to|which (led|resulted))", norm(b))) for b in bullets)
        if pattern_count >= 3:
            notes.append(f"{pattern_count} puces suivent le même moule « …, permettant / ce qui a permis … » : casse le schéma.")
    # Triplets d'adjectifs « A, B et C »
    triplets = re.findall(r"\b\w+(?:e|if|ive|eux|euse|ed|ful|ous)\b, \w+ (?:et|and) \w+\b", text)
    if len(triplets) >= 2:
        notes.append("Plusieurs énumérations en trois adjectifs : réflexe typique de texte généré.")

    penalty = 6 * len(findings) + 5 * len(notes)
    return SlopReport(max(0, 100 - penalty), findings, notes)


def Counter_first(items: list[str]) -> tuple[str, int] | None:
    from collections import Counter

    c = Counter(i for i in items if i)
    return c.most_common(1)[0] if c else None


# --------------------------------------------------------------- garde-fou factuel

NUM_RE = re.compile(r"(?<![\w])(\d+(?:[.,]\d+)?\s?(?:%|k€|m€|k\$|m\$|€|\$|k|m|x|ans|years|mois|months|personnes|people)?)", re.I)


def _numbers(text: str) -> dict[str, str]:
    """{chiffres seuls: forme d'origine}"""
    out: dict[str, str] = {}
    for m in NUM_RE.finditer(text):
        digits = re.sub(r"[^\d.]", "", m.group(1).replace(",", "."))
        if digits:
            out.setdefault(digits, m.group(1).strip())
    return out


def _proper_nouns(text: str) -> set[str]:
    """Mots à majuscule hors début de phrase (les verbes en tête de puce ne comptent pas)."""
    out: set[str] = set()
    for line in strip_accents(text).splitlines():
        line = re.sub(r"^\s*([-•*▪●◦–]|\d+[.)])\s+", "", line)
        for sentence in re.split(r"(?<=[.!?:;|])\s+", line):
            words = sentence.split()
            for w in words[1:]:
                w = w.strip(",.;:()[]\"'«»")
                if re.fullmatch(r"[A-Z][A-Za-z0-9&+#.-]{2,}", w) and not w.isupper() or re.fullmatch(r"[A-Z]{2,}[0-9]*", w):
                    out.add(w)
    return out


def fact_check(original: str, rewritten: str, known_skills: list[str] | None = None, confirmed: list[str] | None = None) -> list[str]:
    """Liste ce qui apparaît dans la réécriture sans exister dans l'original."""
    alerts: list[str] = []
    orig_digits = set(_numbers(original))
    for digits, shown in _numbers(rewritten).items():
        if digits not in orig_digits:
            alerts.append(f"Chiffre absent de ton CV d'origine : « {shown} ». Vérifie qu'il est exact ou supprime-le.")
    orig_norm = norm(original)
    confirmed_norm = [norm(c) for c in (confirmed or [])]
    for noun in sorted(_proper_nouns(rewritten)):
        nn = norm(noun)
        if len(nn) < 3 or contains_term(orig_norm, nn):
            continue
        if any(contains_term(nn, c) or contains_term(c, nn) for c in confirmed_norm):
            continue
        # tolère les mots de section et les débuts de phrase courants
        if nn in {"experience", "formation", "competences", "profil", "langues", "education", "skills", "summary", "languages", "professional experience", "experience professionnelle", "centres d'interet", "interests", "certifications", "projets", "projects"}:
            continue
        if " " not in noun and noun.lower() in orig_norm:
            continue
        alerts.append(f"Nom propre ou outil absent de l'original : « {noun} ». L'as-tu vraiment utilisé ?")
    for skill in known_skills or []:
        sn = norm(skill)
        if contains_term(norm(rewritten), sn) and not contains_term(orig_norm, sn) and sn not in confirmed_norm:
            alerts.append(f"Compétence ajoutée sans confirmation : « {skill} ».")
    # dédoublonne en gardant l'ordre
    seen, out = set(), []
    for a in alerts:
        if a not in seen:
            seen.add(a)
            out.append(a)
    return out
