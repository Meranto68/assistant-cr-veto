"""Forme d'une consultation : la fiche, les paroles et les noms à ne jamais envoyer.

Fichier JSON (les clés portent les mêmes noms que les champs) :

    {"fiche": {"espece": "chien", "race": "...", "lignes_facture": ["..."]},
     "segments": [{"locuteur": "VETO", "texte": "..."}],
     "noms": {"animal": ["..."], "proprietaire": ["..."], "veterinaire": ["..."]},
     "place_anamnese": 3000, "place_clinique": 3000}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from enum import Enum
from pathlib import Path

PLACE_MAX = 3000


class Locuteur(str, Enum):
    VETO = "VETO"
    AUTRE = "AUTRE"
    INCERTAIN = "INCERTAIN"


@dataclass(frozen=True)
class Segment:
    locuteur: Locuteur
    texte: str


@dataclass(frozen=True)
class Fiche:
    espece: str
    race: str = ""
    sexe: str = ""
    sterilisation: str = ""
    age: str = ""
    dernier_poids: str = ""        # avec sa date
    antecedents: str = ""          # pathologies et allergies connues
    informations_visite: str = ""  # résumé, catégorie, motif, service, mot-clé
    lignes_facture: tuple[str, ...] = ()


@dataclass(frozen=True)
class NomsPrives:
    animal: tuple[str, ...] = ()
    proprietaire: tuple[str, ...] = ()
    veterinaire: tuple[str, ...] = ()


@dataclass(frozen=True)
class Consultation:
    fiche: Fiche
    segments: tuple[Segment, ...]
    noms: NomsPrives = NomsPrives()
    place_anamnese: int = PLACE_MAX
    place_clinique: int = PLACE_MAX


def _texte(valeur: object, ou: str) -> str:
    if not isinstance(valeur, str):
        raise ValueError(f"« {ou} » doit être un texte.")
    return valeur


def _liste_de_textes(valeur: object, ou: str) -> tuple[str, ...]:
    if not isinstance(valeur, list):
        raise ValueError(f"« {ou} » doit être une liste de textes.")
    return tuple(_texte(v, f"{ou}[{i}]") for i, v in enumerate(valeur))


def _verifier_cles(donnees: dict, permises: set[str], ou: str) -> None:
    inconnues = sorted(set(donnees) - permises)
    if inconnues:
        raise ValueError(f"Clé inconnue dans {ou} : {', '.join(inconnues)}.")


def _fiche(donnees: object) -> Fiche:
    if not isinstance(donnees, dict):
        raise ValueError("Il manque la « fiche » (objet avec au moins « espece »).")
    noms = {f.name for f in fields(Fiche)}
    _verifier_cles(donnees, noms, "la fiche")
    if "espece" not in donnees:
        raise ValueError("Il manque « espece » dans la fiche.")
    valeurs = {}
    for nom in noms & set(donnees):
        if nom == "lignes_facture":
            valeurs[nom] = _liste_de_textes(donnees[nom], "fiche.lignes_facture")
        else:
            valeurs[nom] = _texte(donnees[nom], f"fiche.{nom}")
    return Fiche(**valeurs)


def _segments(donnees: object) -> tuple[Segment, ...]:
    if not isinstance(donnees, list):
        raise ValueError("« segments » doit être une liste de paroles.")
    resultat = []
    permis = ", ".join(l.value for l in Locuteur)
    for i, s in enumerate(donnees, start=1):
        if not isinstance(s, dict) or "texte" not in s or "locuteur" not in s:
            raise ValueError(f"La parole {i} doit avoir « locuteur » et « texte ».")
        _verifier_cles(s, {"locuteur", "texte"}, f"la parole {i}")
        try:
            locuteur = Locuteur(s["locuteur"])
        except ValueError:
            raise ValueError(f"Locuteur inconnu « {s['locuteur']} » à la parole {i} : "
                             f"attendu {permis}.") from None
        resultat.append(Segment(locuteur, _texte(s["texte"], f"segments[{i}].texte")))
    return tuple(resultat)


def _noms(donnees: object) -> NomsPrives:
    if donnees is None:
        return NomsPrives()
    if not isinstance(donnees, dict):
        raise ValueError("« noms » doit être un objet (animal, proprietaire, veterinaire).")
    permis = {f.name for f in fields(NomsPrives)}
    _verifier_cles(donnees, permis, "« noms »")
    return NomsPrives(**{k: _liste_de_textes(v, f"noms.{k}") for k, v in donnees.items()})


def _place(donnees: dict, nom: str) -> int:
    valeur = donnees.get(nom, PLACE_MAX)
    if isinstance(valeur, bool) or not isinstance(valeur, int) or not 0 <= valeur <= PLACE_MAX:
        raise ValueError(f"« {nom} » doit être un nombre entier de 0 à {PLACE_MAX}.")
    return valeur


def depuis_dict(donnees: object) -> Consultation:
    if not isinstance(donnees, dict):
        raise ValueError("Le fichier doit contenir un objet JSON.")
    _verifier_cles(donnees, {"fiche", "segments", "noms", "place_anamnese", "place_clinique"},
                   "le fichier")
    return Consultation(
        fiche=_fiche(donnees.get("fiche")),
        segments=_segments(donnees.get("segments", [])),
        noms=_noms(donnees.get("noms")),
        place_anamnese=_place(donnees, "place_anamnese"),
        place_clinique=_place(donnees, "place_clinique"),
    )


def vers_dict(c: Consultation) -> dict:
    """Forme JSON d'une consultation (celle que lit depuis_dict)."""
    fiche = {f.name: getattr(c.fiche, f.name) for f in fields(Fiche)}
    fiche["lignes_facture"] = list(c.fiche.lignes_facture)
    return {"fiche": fiche,
            "segments": [{"locuteur": s.locuteur.value, "texte": s.texte} for s in c.segments],
            "noms": {f.name: list(getattr(c.noms, f.name)) for f in fields(NomsPrives)},
            "place_anamnese": c.place_anamnese, "place_clinique": c.place_clinique}


def charger(chemin: Path) -> Consultation:
    """Lit un fichier de consultation. ValueError avec un message en français sinon."""
    try:
        contenu = Path(chemin).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"Fichier de consultation introuvable : {chemin}") from None
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"Fichier de consultation illisible : {chemin} ({e})") from None
    try:
        donnees = json.loads(contenu)
    except ValueError as e:
        raise ValueError(f"Le fichier n'est pas un JSON valide : {e}") from None
    return depuis_dict(donnees)
