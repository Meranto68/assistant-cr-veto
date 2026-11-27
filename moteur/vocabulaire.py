"""Vocabulaire vétérinaire : amorce de la transcription et mots peut-être mal entendus.

La transcription n'accepte qu'une courte amorce ; la liste complète sert à repérer les
mots proches d'un terme connu. Un mot n'est jamais remplacé, seulement signalé.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from pathlib import Path

FICHIER_BASE = Path(__file__).parent / "donnees" / "vocabulaire.txt"
FICHIER_PERSO = "vocabulaire_perso.txt"
LIMITE_AMORCE = 600
SEUIL_PROCHE = 0.84
LETTRES_MIN = 6

_MONTANT = re.compile(r"\s*\d+(?:[.,]\d+)?\s*(?:€|EUR\b|euros?\b)?\s*$", re.IGNORECASE)


def _lire_liste(chemin: Path) -> tuple[str, ...]:
    try:
        lignes = chemin.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ()
    return tuple(l.strip() for l in lignes if l.strip() and not l.lstrip().startswith("#"))


def termes_de_base() -> tuple[str, ...]:
    return _lire_liste(FICHIER_BASE)


def termes_perso(dossier: Path) -> tuple[str, ...]:
    """Liste du vétérinaire (produits du cabinet, corrections), un terme par ligne."""
    return _lire_liste(Path(dossier) / FICHIER_PERSO)


def amorce(lignes_facture: tuple[str, ...], perso: tuple[str, ...], base: tuple[str, ...],
           limite: int = LIMITE_AMORCE) -> str:
    """Courte amorce : lignes de facture, puis termes du véto, puis termes de base."""
    texte = "Consultation vétérinaire."
    vus: set[str] = set()
    for terme in [_MONTANT.sub("", l).strip() for l in lignes_facture] + list(perso) + list(base):
        if not terme or terme.casefold() in vus:
            continue
        suite = f"{texte} {terme},"
        if len(suite) > limite:
            break
        texte = suite
        vus.add(terme.casefold())
    return texte.rstrip(",")


def _plier(mot: str) -> str:
    decompose = unicodedata.normalize("NFD", mot)
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


def _singulier(mot: str) -> str:
    return mot[:-1] if mot.endswith(("s", "x")) else mot


def mots_douteux(texte: str, termes: tuple[str, ...]) -> list[tuple[str, str]]:
    """(mot entendu, terme connu très proche mais différent)."""
    connus: dict[str, str] = {}
    for terme in termes:
        for mot in re.findall(r"[^\W\d_][^\W\d_'-]*", terme):
            if len(mot) >= LETTRES_MIN:
                connus.setdefault(_plier(mot), mot)
    plies = list(connus)
    resultat: list[tuple[str, str]] = []
    for mot in re.findall(r"[^\W\d_][^\W\d_-]*", texte):
        plie = _plier(mot)
        if len(plie) < LETTRES_MIN or plie in connus or _singulier(plie) in connus:
            continue
        proches = difflib.get_close_matches(plie, plies, n=1, cutoff=SEUIL_PROCHE)
        if proches and abs(len(proches[0]) - len(plie)) <= 2:
            paire = (mot, connus[proches[0]])
            if paire not in resultat:
                resultat.append(paire)
    return resultat
