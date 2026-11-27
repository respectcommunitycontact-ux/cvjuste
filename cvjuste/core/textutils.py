"""Outils texte partagés : normalisation, détection de langue, mots vides."""
from __future__ import annotations

import re
import unicodedata

STOP_FR = set("""
a au aux avec ce ces cet cette dans de des du elle en et eux il ils je la le les leur leurs lui ma mais me même mes moi mon ne nos notre nous on ou où par pas pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre vous y à été être avoir ayant est sont sera seront fait faire plus moins très tout tous toute toutes afin ainsi alors aussi autre autres avant après chez comme dont donc entre lors mon nos peu peut sans selon sous si tant tel telle vers via cela ceci celui celle ceux celles chaque plusieurs ici là non oui d l j s n c qu' d' l' j' s' n' c'
poste profil mission missions entreprise équipe équipes candidat candidate rejoindre recherchons recherche h/f f/h cdi cdd stage alternance an ans année années expérience expériences bonne bonnes bon bons capacité capacités maîtrise connaissance connaissances niveau idéalement souhaité souhaitée apprécié appréciée serait atout plus nous vous notre votre sein cadre travail
""".split())

STOP_EN = set("""
a an the and or but if of to in on at by for with from as is are was were be been being have has had do does did will would should can could may might must this that these those it its we you they he she i me my our your their them us not no yes so than then there here what which who whom whose when where why how all any both each few more most other some such only own same too very just also about above after again against before below between into through during out over under up down further once
role position job company team teams candidate join looking seeking work working years year experience strong good great ability able plus nice preferred required requirements responsibilities including include etc within across ideal ideally
""".split())

STOPWORDS = STOP_FR | STOP_EN


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s: str) -> str:
    """Minuscules, sans accents, espaces compactés. Sert à comparer, pas à afficher."""
    s = strip_accents(s.lower())
    s = s.replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"[^\w\s+#./'-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9+#./-]*[a-z0-9+#]|[a-z0-9]", norm(s))


def detect_language(text: str) -> str:
    """Retourne 'fr' ou 'en' selon les mots outils les plus fréquents."""
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿœ']+", text.lower())
    fr_markers = {"le", "la", "les", "des", "et", "est", "pour", "avec", "une", "dans", "du", "nous", "vous", "sur", "au"}
    en_markers = {"the", "and", "is", "for", "with", "you", "we", "our", "to", "of", "in", "on", "are", "will", "your"}
    fr = sum(w in fr_markers for w in words)
    en = sum(w in en_markers for w in words)
    return "en" if en > fr else "fr"


def contains_term(haystack_norm: str, term_norm: str) -> bool:
    """Recherche d'un terme entier (pas 'java' dans 'javascript')."""
    if not term_norm:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(term_norm) + r"(?![a-z0-9])"
    return re.search(pattern, haystack_norm) is not None
