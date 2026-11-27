"""Retrait des noms et numéros avant tout envoi à ChatGPT.

Le retrait n'est pas garanti : un nom absent de la fiche peut passer.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import fields, replace

from .consultation import Consultation, Fiche, NomsPrives

ETIQUETTES = {"animal": "[animal]", "proprietaire": "[propriétaire]",
              "veterinaire": "[vétérinaire]"}
NUMERO = "[numéro]"
MOTS_COURANTS = frozenset({"rose", "noir", "noire", "blanc", "blanche", "roux", "rousse", "puce",
                           "tic", "fauve", "caramel", "noisette", "gris", "grise", "brun", "brune",
                           "marron", "chocolat", "petit", "petite", "berger", "sable", "cannelle",
                           "reglisse", "bijou"})
PARTICULES = frozenset({"de", "du", "des", "la", "le", "les", "van", "von", "der", "den", "del",
                        "da", "di", "dos", "das", "el", "al"})
LONGUEUR_MIN_PARTIE = 3

_IDENTIFICATION = re.compile(r"(?<!\d)(?:\d[  .]?){14}\d(?!\d)")
_TELEPHONE = re.compile(r"(?<![\d+])(?:\+33[  ]?|0)[1-9](?:[  .-]?\d{2}){4}(?!\d)")
_MONTANT_EUROS = re.compile(
    r"\s*(?:€\s*\d+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?\s*(?:€|EUR\b|euros?\b))", re.IGNORECASE)
_MONTANT_EN_FIN = re.compile(r"\s+\d+[.,]\d{2}\s*$")


def _plier(texte: str) -> tuple[str, list[int]]:
    """Texte sans accents ni majuscules, avec la position d'origine de chaque caractère."""
    sortie: list[str] = []
    positions: list[int] = []
    for i, caractere in enumerate(texte):
        decompose = unicodedata.normalize("NFD", caractere)
        base = "".join(c for c in decompose if not unicodedata.combining(c)).casefold()
        for c in base:
            sortie.append(c)
            positions.append(i)
    return "".join(sortie), positions


def _termes(noms: NomsPrives) -> list[tuple[str, str]]:
    """(terme plié, étiquette), du plus long au plus court : nom complet puis ses parties."""
    termes: dict[str, str] = {}
    for categorie, etiquette in ETIQUETTES.items():
        for nom in getattr(noms, categorie):
            nom = nom.strip()
            if not nom:
                continue
            candidats = [nom] + [p for p in re.split(r"[\s\-'’]+", nom)
                                 if len(p) >= LONGUEUR_MIN_PARTIE
                                 and _plier(p)[0] not in PARTICULES]
            for candidat in candidats:
                plie = _plier(candidat)[0]
                if plie:
                    termes.setdefault(plie, etiquette)
    return sorted(termes.items(), key=lambda t: -len(t[0]))


def _remplacer_noms(texte: str, termes: list[tuple[str, str]], avertir: list[str]) -> str:
    if not texte or not termes:
        return texte
    plie, positions = _plier(texte)
    pris: list[tuple[int, int, str]] = []
    for terme, etiquette in termes:
        motif = r"(?<!\w)" + r"\s+".join(re.escape(m) for m in terme.split()) + r"(?!\w)"
        courant = terme in MOTS_COURANTS
        for m in re.finditer(motif, plie):
            debut, fin = positions[m.start()], positions[m.end() - 1] + 1
            if courant and not texte[debut].isupper():
                continue
            if any(debut < f and d < fin for d, f, _ in pris):
                continue
            if not texte[debut].isupper():
                message = f"« {texte[debut:fin]} » retiré comme nom : vérifier le texte"
                if message not in avertir:
                    avertir.append(message)
            pris.append((debut, fin, etiquette))
    for debut, fin, etiquette in sorted(pris, reverse=True):
        texte = texte[:debut] + etiquette + texte[fin:]
    return texte


def _nettoyer(texte: str, termes: list[tuple[str, str]], avertir: list[str]) -> str:
    texte = _remplacer_noms(texte, termes, avertir)
    texte = _IDENTIFICATION.sub(NUMERO, texte)
    return _TELEPHONE.sub(NUMERO, texte)


def _sans_montant(ligne: str) -> str:
    ligne = _MONTANT_EUROS.sub("", ligne)
    return _MONTANT_EN_FIN.sub("", ligne).strip()


def _avertissements(noms: NomsPrives) -> tuple[str, ...]:
    vus: list[str] = []
    for categorie in ETIQUETTES:
        for nom in getattr(noms, categorie):
            for partie in [nom.strip()] + re.split(r"[\s\-'’]+", nom.strip()):
                if partie and _plier(partie)[0] in MOTS_COURANTS:
                    message = f"« {partie} » est aussi un mot courant : vérifier le texte"
                    if message not in vus:
                        vus.append(message)
    return tuple(vus)


def anonymiser(c: Consultation) -> tuple[Consultation, tuple[str, ...]]:
    """Copie sans noms connus, numéros d'identification, téléphones ni prix ; et avertissements."""
    termes = _termes(c.noms)
    avertir: list[str] = list(_avertissements(c.noms))
    valeurs = {}
    for champ in fields(Fiche):
        valeur = getattr(c.fiche, champ.name)
        if champ.name == "lignes_facture":
            valeurs[champ.name] = tuple(_nettoyer(_sans_montant(l), termes, avertir)
                                        for l in valeur)
        else:
            valeurs[champ.name] = _nettoyer(valeur, termes, avertir)
    segments = tuple(replace(s, texte=_nettoyer(s.texte, termes, avertir)) for s in c.segments)
    copie = replace(c, fiche=Fiche(**valeurs), segments=segments, noms=NomsPrives())
    return copie, tuple(avertir)
