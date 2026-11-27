"""Transcription sur le PC avec faster-whisper (rien n'est envoyé pour transcrire)."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

import numpy as np

from .erreurs import ErreurMoteur


@dataclass(frozen=True)
class Morceau:
    debut: float          # secondes, depuis le début de l'audio transmis
    fin: float
    texte: str


class Transcripteur(Protocol):
    def transcrire(self, audio: np.ndarray, amorce: str) -> list[Morceau]: ...


def _fabrique_whisper(nom: str, dossier: Path):
    from faster_whisper import WhisperModel
    return WhisperModel(nom, device="cpu", compute_type="int8", download_root=str(dossier))


class TranscripteurWhisper:
    """Charge le modèle à la première utilisation (téléchargé une fois dans le dossier)."""

    def __init__(self, modele: str, dossier: Path,
                 fabrique: Callable[[str, Path], object] = _fabrique_whisper) -> None:
        self.modele, self.dossier, self.fabrique = modele, Path(dossier) / "modeles", fabrique
        self.etat = "absent"            # absent, chargement, pret, erreur
        self.message = ""
        self._moteur = None
        self._verrou = threading.Lock()

    def preparer(self) -> None:
        with self._verrou:
            if self._moteur is not None:
                return
            self.etat = "chargement"
            try:
                self._moteur = self.fabrique(self.modele, self.dossier)
            except Exception as e:
                self.etat, self.message = "erreur", str(e)
                raise ErreurMoteur(
                    "Le modèle de transcription n'a pas pu être chargé (premier lancement : "
                    "il faut Internet pour le télécharger).", details=type(e).__name__) from None
            self.etat, self.message = "pret", ""

    def transcrire(self, audio: np.ndarray, amorce: str) -> list[Morceau]:
        self.preparer()
        segments, _ = self._moteur.transcribe(
            audio, language="fr", initial_prompt=amorce or None, vad_filter=True,
            beam_size=5, condition_on_previous_text=False)
        return [Morceau(float(s.start), float(s.end), s.text.strip())
                for s in segments if s.text.strip()]
