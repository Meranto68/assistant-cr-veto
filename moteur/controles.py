"""Contrôles automatiques du compte rendu : ce qui doit être relu par le vétérinaire.

Les contrôles comparent le compte rendu à ce qui a été dit. Les informations de la
fiche ne comptent jamais comme une parole du jour.
"""

from __future__ import annotations

import re
import unicodedata

from text_to_num import alpha2digit

from .compte_rendu import CompteRendu, Doute, longueur
from .consultation import Consultation, Locuteur

AUCUN_VETO = "Aucune parole identifiée comme venant du vétérinaire"
VOIX_INCERTAINE = "Chiffre dit par une voix incertaine"
AUTRE_PERSONNE = "Chiffre dit par une autre personne"
INTROUVABLE = "Chiffre introuvable dans l'enregistrement"
POIDS_OU_DOSE = "Poids ou dose : à vérifier"
NORMAL_NON_DIT = "« Normal » non dit par le vétérinaire"
SEMBLE_AUTRE = "Semble venir d'une autre personne"

DENOMINATEURS = frozenset({"4", "5", "6", "9", "10"})
PART_AUTRE_MIN = 0.6
MOTS_MIN = 3
ENTENDUS_MIN = 2
LETTRES_MIN = 4
MOTS_VIDES = frozenset({"dans", "avec", "pour", "depuis", "plus", "sans", "mais", "tres", "elle",
                        "elles", "nous", "vous", "leur", "leurs", "cette", "tout", "tous",
                        "fait", "etre", "avoir", "sont", "etait", "donc", "alors", "aussi",
                        "comme", "quand"})

_NOMBRE = re.compile(r"\d+(?:[.,]\d+)?")
_PAIRE = re.compile(r"(?<![\d])(?<![\d][.,])(\d+) (\d)(?!\d)(?![.,]\d)")
_UNITE = re.compile(
    r"(?:\d+(?:[.,]\d+)?|(?<![^\W\d_])(?:une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|"
    r"demi|quart))\s*(?:kilogrammes?|kilos?|kg|milligrammes?|mg|microgrammes?|µg|mcg|"
    r"grammes?|g|millilitres?|ml|UI|comprimés?|cp|gouttes?|pipettes?|sachets?)(?![^\W\d_])",
    re.IGNORECASE)
_NORMAL = re.compile(r"(?<![^\W\d_])(?:normal|normale|normaux|normales|rien a signaler)"
                     r"(?![^\W\d_])")
_RAS = re.compile(r"(?<![^\W\d_])RAS(?![^\W\d_])")


def _chiffres(texte: str) -> str:
    """Paroles : tous les nombres dits deviennent des chiffres (« une fois » → 1 fois)."""
    return alpha2digit(texte, "fr", threshold=0)


def _chiffres_rapport(texte: str) -> str:
    """Compte rendu : seuil par défaut, pour ne pas prendre l'article « un » pour un chiffre."""
    return alpha2digit(texte, "fr")


def _normaliser_nombre(brut: str) -> str:
    entier, _, decimales = brut.replace(",", ".").partition(".")
    entier = entier.lstrip("0") or "0"
    decimales = decimales.rstrip("0")
    return f"{entier}.{decimales}" if decimales else entier


def nombres(texte: str) -> set[str]:
    """Nombres dits ou écrits, normalisés (point décimal, sans zéro inutile)."""
    converti = _chiffres(texte)
    resultat = {_normaliser_nombre(m) for m in _NOMBRE.findall(converti)}
    for m in _PAIRE.finditer(converti):         # « trente-huit six » → 38.6
        resultat.add(_normaliser_nombre(f"{m.group(1)}.{m.group(2)}"))
    return resultat


def _nombres_controles(ligne: str) -> list[str]:
    """Nombres d'une ligne du compte rendu, sans le dénominateur d'une échelle (5/9)."""
    converti = _chiffres_rapport(ligne)
    resultat = []
    for m in _NOMBRE.finditer(converti):
        valeur = _normaliser_nombre(m.group())
        if converti[:m.start()].rstrip().endswith("/") and valeur in DENOMINATEURS:
            continue
        resultat.append(valeur)
    return resultat


def _plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


def _mots(texte: str) -> set[str]:
    return {m for m in re.findall(r"[^\W\d_]+", _plier(texte)) if len(m) >= LETTRES_MIN}


def _dit_normal(texte: str) -> bool:
    return bool(_NORMAL.search(_plier(texte)) or _RAS.search(texte))


class _Paroles:
    def __init__(self, c: Consultation) -> None:
        def reunir(locuteur: Locuteur) -> str:
            return "\n".join(s.texte for s in c.segments if s.locuteur is locuteur)

        self.veto = reunir(Locuteur.VETO)
        self.autre = reunir(Locuteur.AUTRE)
        self.incertain = reunir(Locuteur.INCERTAIN)
        self.n_veto, self.n_autre, self.n_incertain = (
            nombres(self.veto), nombres(self.autre), nombres(self.incertain))
        self.m_veto, self.m_autre = _mots(self.veto), _mots(self.autre)
        self.veto_dit_normal = _dit_normal(self.veto)


def _raisons_ligne(ligne: str, champ: str, p: _Paroles) -> list[str]:
    raisons: list[str] = []

    def ajouter(raison: str) -> None:
        if raison not in raisons:
            raisons.append(raison)

    for n in _nombres_controles(ligne):
        if champ == "clinique":
            if n in p.n_veto:
                continue
            if n in p.n_incertain:
                ajouter(VOIX_INCERTAINE)
            elif n in p.n_autre:
                ajouter(AUTRE_PERSONNE)
            else:
                ajouter(INTROUVABLE)
        elif n not in p.n_veto | p.n_autre | p.n_incertain:
            ajouter(INTROUVABLE)

    if _UNITE.search(_chiffres_rapport(ligne)):
        ajouter(POIDS_OU_DOSE)

    if champ == "clinique":
        if _dit_normal(ligne) and not p.veto_dit_normal:
            ajouter(NORMAL_NON_DIT)
        if "non mentionne" not in _plier(ligne):
            mots = _mots(ligne) - MOTS_VIDES
            # On ne compte que les mots entendus : ceux que ChatGPT ajoute ne diluent rien.
            entendus = [m for m in mots if m in p.m_autre or m in p.m_veto]
            if len(mots) >= MOTS_MIN and len(entendus) >= ENTENDUS_MIN:
                venus_d_autre = [m for m in entendus if m not in p.m_veto]
                if len(venus_d_autre) / len(entendus) >= PART_AUTRE_MIN:
                    ajouter(SEMBLE_AUTRE)
    return raisons


def controler(cr: CompteRendu, c: Consultation) -> tuple[Doute, ...]:
    """Un doute par ligne et par raison, avec la ligne comme extrait."""
    p = _Paroles(c)
    doutes: list[Doute] = []
    if not p.veto.strip():
        doutes.append(Doute("general", "", AUCUN_VETO))
    for champ, texte, place in (("anamnese", cr.anamnese, c.place_anamnese),
                                ("clinique", cr.clinique, c.place_clinique)):
        taille = longueur(texte)
        if taille > place:
            doutes.append(Doute(champ, "", f"Trop long : {taille} caractères pour {place} "
                                           "disponibles"))
        for ligne in texte.splitlines():
            if ligne.strip():
                doutes += [Doute(champ, ligne.strip(), r) for r in _raisons_ligne(ligne, champ, p)]
    return tuple(doutes)
