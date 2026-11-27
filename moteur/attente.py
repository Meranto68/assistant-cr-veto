"""File d'attente chiffrée : ce qui attend sur le PC, 24 heures au plus.

Utilisée quand ChatGPT ne répond pas (réseau, quota) et pour garder un compte rendu prêt
jusqu'à son enregistrement dans VetoPartner. Tout est effacé après 24 heures.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Callable

from .protection import deproteger, proteger

DUREE_MAX_S = 24 * 3600
_IDENTIFIANT = re.compile(r"^[0-9a-f]{32}$")


class Attente:
    def __init__(self, dossier: Path, duree_max_s: float = DUREE_MAX_S,
                 horloge: Callable[[], float] = time.time) -> None:
        self.dossier = Path(dossier) / "attente"
        self.duree_max_s, self.horloge = duree_max_s, horloge

    def _chemin(self, ident: str) -> Path:
        if not _IDENTIFIANT.match(ident):
            raise ValueError("Identifiant de consultation invalide.")
        return self.dossier / f"{ident}.bin"

    def _lire_brut(self, ident: str) -> dict | None:
        try:
            return json.loads(deproteger(self._chemin(ident).read_bytes()).decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            return None

    def deposer(self, ident: str, donnees: dict) -> None:
        chemin = self._chemin(ident)
        ancien = self._lire_brut(ident)
        donnees = dict(donnees, depose_le=(ancien or {}).get("depose_le", self.horloge()))
        self.dossier.mkdir(parents=True, exist_ok=True)
        temporaire = chemin.with_suffix(".tmp")
        drapeaux = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        descripteur = os.open(temporaire, drapeaux, 0o600)
        with os.fdopen(descripteur, "wb") as f:
            f.write(proteger(json.dumps(donnees, ensure_ascii=False).encode("utf-8")))
        if sys.platform != "win32":
            os.chmod(temporaire, 0o600)
        os.replace(temporaire, chemin)

    def _expire(self, donnees: dict) -> bool:
        return self.horloge() - float(donnees.get("depose_le", 0)) > self.duree_max_s

    def lire(self, ident: str) -> dict | None:
        donnees = self._lire_brut(ident)
        if donnees is not None and self._expire(donnees):
            self.retirer(ident)
            return None
        return donnees

    def lister(self) -> list[str]:
        if not self.dossier.is_dir():
            return []
        resultat = []
        for f in sorted(self.dossier.glob("*.bin")):
            if _IDENTIFIANT.match(f.stem) and self.lire(f.stem) is not None:
                resultat.append(f.stem)
        return resultat

    def retirer(self, ident: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._chemin(ident).unlink()

    def purger(self) -> None:
        if self.dossier.is_dir():
            for f in self.dossier.glob("*.tmp"):
                with contextlib.suppress(OSError):
                    f.unlink()
        self.lister()                       # lister efface ce qui a expiré
