"""Rédaction du compte rendu : appel à ChatGPT, lecture de la réponse, longueur."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Callable

from .anonymat import anonymiser
from .consignes import entree, instructions
from .consultation import Consultation
from .erreurs import ReponseInvalide

CHAMPS_DOUTE = ("anamnese", "clinique", "general")
RAPPEL_JSON = "Réponds uniquement avec l'objet JSON demandé."

Demande = Callable[[str, list[dict[str, str]]], str]   # (consignes, messages) -> réponse


@dataclass(frozen=True)
class Doute:
    champ: str        # "anamnese", "clinique" ou "general"
    extrait: str
    raison: str


@dataclass(frozen=True)
class CompteRendu:
    anamnese: str
    clinique: str
    doutes: tuple[Doute, ...] = ()


def longueur(texte: str) -> int:
    """Longueur comptée comme dans VetoPartner : un saut de ligne compte 2."""
    texte = texte.replace("\r\n", "\n")
    return len(texte) + texte.count("\n")


_BLOC_DE_CODE = re.compile(r"^```[a-zA-Z]*\s*\n?(.*?)\n?\s*```$", re.DOTALL)


def _champ(valeur: object) -> str:
    texte = unicodedata.normalize("NFD", str(valeur or "")).casefold()
    texte = "".join(c for c in texte if not unicodedata.combining(c)).strip()
    return texte if texte in CHAMPS_DOUTE else "general"


def _texte_champ(valeur: str) -> str:
    return "\n".join(l.rstrip() for l in valeur.replace("\r\n", "\n").strip().split("\n"))


def analyser(reponse: str) -> CompteRendu:
    """Lit l'objet JSON de ChatGPT. ReponseInvalide si anamnese ou clinique manque."""
    texte = reponse.strip()
    bloc = _BLOC_DE_CODE.match(texte)
    if bloc:
        texte = bloc.group(1).strip()
    try:
        donnees = json.loads(texte)
    except ValueError:
        raise ReponseInvalide(details="réponse qui n'est pas un objet JSON") from None
    if not isinstance(donnees, dict):
        raise ReponseInvalide(details="réponse qui n'est pas un objet JSON")
    anamnese, clinique = donnees.get("anamnese"), donnees.get("clinique")
    if not isinstance(anamnese, str) or not isinstance(clinique, str):
        raise ReponseInvalide(details="champ anamnese ou clinique absent")
    doutes = []
    liste = donnees.get("doutes")
    for d in liste if isinstance(liste, list) else []:
        if not isinstance(d, dict) or not d.get("raison"):
            continue
        doutes.append(Doute(_champ(d.get("champ")), str(d.get("extrait") or ""),
                            str(d["raison"])))
    return CompteRendu(_texte_champ(anamnese), _texte_champ(clinique), tuple(doutes))


def _trop_long(cr: CompteRendu, c: Consultation) -> bool:
    return longueur(cr.anamnese) > c.place_anamnese or longueur(cr.clinique) > c.place_clinique


def _demande_de_condenser(cr: CompteRendu, c: Consultation) -> str:
    return (f"Le texte est trop long : ANAMNÈSE {longueur(cr.anamnese)} caractères pour "
            f"{c.place_anamnese}, CLINIQUE {longueur(cr.clinique)} caractères pour "
            f"{c.place_clinique}. Raccourcis-le : condense les explications, jamais les chiffres "
            f"ni le traitement. {RAPPEL_JSON}")


def rediger(c: Consultation, demande: Demande) -> CompteRendu:
    """Compte rendu complet ou ReponseInvalide : jamais un champ à moitié rempli."""
    propre, avertissements = anonymiser(c)
    consignes = instructions(propre.place_anamnese, propre.place_clinique)
    messages = [{"role": "user", "content": entree(propre)}]

    reponse = demande(consignes, messages)
    try:
        cr = analyser(reponse)
    except ReponseInvalide:
        messages = messages + [{"role": "assistant", "content": reponse},
                               {"role": "user", "content": RAPPEL_JSON}]
        reponse = demande(consignes, messages)
        cr = analyser(reponse)

    if _trop_long(cr, propre):
        suite = messages + [{"role": "assistant", "content": reponse},
                            {"role": "user", "content": _demande_de_condenser(cr, propre)}]
        try:
            cr = analyser(demande(consignes, suite))
        except ReponseInvalide:
            pass                        # le premier texte reste, signalé trop long ensuite

    doutes = tuple(Doute("general", "", a) for a in avertissements)
    return replace(cr, doutes=doutes + cr.doutes)
