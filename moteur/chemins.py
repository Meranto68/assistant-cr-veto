"""Dossier de données du moteur et identifiant stable du poste."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

NOM_DOSSIER_WINDOWS = "AssistantCRVeto"
NOM_DOSSIER_UNIX = "assistant-cr-veto"
FICHIER_POSTE = "poste.json"


def dossier_donnees() -> Path:
    """Rend le dossier de données (créé s'il manque, privé hors Windows)."""
    variable = os.environ.get("MOTEUR_DONNEES")
    if variable:
        dossier = Path(variable)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        dossier = Path(base) / NOM_DOSSIER_WINDOWS
    else:
        dossier = Path.home() / ".local" / "share" / NOM_DOSSIER_UNIX
    dossier.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        os.chmod(dossier, 0o700)
    return dossier


def identifiant_poste(dossier: Path) -> str:
    """Identifiant opaque du poste (urn:uuid:<UUIDv4>), créé une fois puis relu."""
    chemin = Path(dossier) / FICHIER_POSTE
    if chemin.exists():
        try:
            valeur = json.loads(chemin.read_text(encoding="utf-8"))["identifiant"]
            if isinstance(valeur, str) and valeur.startswith("urn:uuid:"):
                uuid.UUID(valeur.removeprefix("urn:uuid:"))
                return valeur
        except (ValueError, KeyError, TypeError):
            pass
    valeur = f"urn:uuid:{uuid.uuid4()}"
    temporaire = chemin.with_suffix(".tmp")
    temporaire.write_text(json.dumps({"identifiant": valeur}), encoding="utf-8")
    os.replace(temporaire, chemin)
    return valeur
