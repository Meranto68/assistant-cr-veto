"""Réglages du poste : micro choisi, micro porté ou posé, niveau de référence, modèle.

Rien de sensible ici : fichier JSON en clair dans le dossier de données.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

FICHIER = "reglages.json"
MODELES = ("turbo", "small")


@dataclass(frozen=True)
class Reglages:
    micro: str = ""                         # nom du micro, tel que Windows le donne
    micro_porte: bool = True                # porté par le véto (cravate, casque) ou posé
    niveau_reference_db: float | None = None  # voix du véto mesurée à l'essai du micro
    modele: str = "turbo"                   # modèle de transcription


def _valide(r: Reglages) -> bool:
    return (isinstance(r.micro, str) and isinstance(r.micro_porte, bool)
            and (r.niveau_reference_db is None
                 or isinstance(r.niveau_reference_db, (int, float))
                 and not isinstance(r.niveau_reference_db, bool))
            and r.modele in MODELES)


def lire_reglages(dossier: Path) -> Reglages:
    try:
        donnees = json.loads((Path(dossier) / FICHIER).read_text(encoding="utf-8"))
        r = Reglages(**{f.name: donnees[f.name] for f in fields(Reglages) if f.name in donnees})
    except (OSError, ValueError, TypeError):
        return Reglages()
    return r if _valide(r) else Reglages()


def ecrire_reglages(dossier: Path, r: Reglages) -> None:
    if not _valide(r):
        raise ValueError(f"Réglages invalides (modèle attendu : {', '.join(MODELES)}).")
    chemin = Path(dossier) / FICHIER
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(".tmp")
    temporaire.write_text(json.dumps(asdict(r), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporaire, chemin)
