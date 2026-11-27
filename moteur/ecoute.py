"""Écoute d'une consultation : enregistre, transcrit au fil de l'eau, oublie l'audio transcrit."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np

from .audio import FREQUENCE
from .locuteurs import niveau_db
from .transcription import Transcripteur

DUREE_MORCEAU_S = 30.0       # on transcrit par morceaux d'environ 30 s
RECHERCHE_SILENCE_S = 3.0    # coupure au moment le plus calme des 3 dernières secondes
FENETRE_SILENCE_S = 0.3
MORCEAU_MIN_S = 0.3


@dataclass(frozen=True)
class Phrase:
    debut: float
    fin: float
    texte: str
    niveau_db: float
    niveau_haut: float | None = None     # partie la plus forte de la phrase
    niveau_bas: float | None = None      # partie parlée la plus faible


FENETRE_NIVEAU_S = 0.25
PLANCHER_VOIX_DB = -55.0


def _niveaux_extremes(extrait: np.ndarray, frequence: int) -> tuple[float, float]:
    pas = max(1, int(FENETRE_NIVEAU_S * frequence))
    niveaux = [niveau_db(extrait[i:i + pas]) for i in range(0, max(len(extrait) - pas + 1, 1), pas)]
    parles = [n for n in niveaux if n > PLANCHER_VOIX_DB] or niveaux
    return max(niveaux), min(parles)


class Ecoute:
    def __init__(self, enregistreur, transcripteur: Transcripteur, amorce: str,
                 frequence: int = FREQUENCE) -> None:
        self.enregistreur, self.transcripteur, self.amorce = enregistreur, transcripteur, amorce
        self.frequence = frequence
        self._tampon = np.zeros(0, dtype=np.float32)
        self._decalage_s = 0.0
        self._phrases: list[Phrase] = []
        self._verrou = threading.Lock()

    @property
    def retard_s(self) -> float:
        """Audio enregistré mais pas encore transcrit."""
        return len(self._tampon) / self.frequence

    @property
    def alerte(self) -> str | None:
        return self.enregistreur.alerte

    def demarrer(self) -> None:
        self.enregistreur.demarrer()

    def _coupure(self) -> int:
        f = self.frequence
        fin = int(DUREE_MORCEAU_S * f)
        debut = max(0, fin - int(RECHERCHE_SILENCE_S * f))
        fenetre, pas = int(FENETRE_SILENCE_S * f), int(0.05 * f)
        meilleur, niveau_min = fin, float("inf")
        for i in range(debut, fin - fenetre + 1, pas):
            niveau = float(np.mean(np.square(self._tampon[i:i + fenetre])))
            if niveau < niveau_min:
                meilleur, niveau_min = i + fenetre // 2, niveau
        return meilleur

    def _transcrire(self, coupe: int) -> None:
        morceau = self._tampon[:coupe]
        resultats = self.transcripteur.transcrire(morceau, self.amorce)   # en cas d'échec,
        self._tampon = self._tampon[coupe:]                                # l'audio reste
        f = self.frequence
        for m in resultats:
            extrait = morceau[int(m.debut * f):max(int(m.fin * f), int(m.debut * f) + 1)]
            haut, bas = _niveaux_extremes(extrait, f)
            self._phrases.append(Phrase(self._decalage_s + m.debut, self._decalage_s + m.fin,
                                        m.texte, niveau_db(extrait), haut, bas))
        self._decalage_s += coupe / f

    def avancer(self, final: bool = False) -> None:
        with self._verrou:
            nouveau = self.enregistreur.lire()
            if nouveau.size:
                self._tampon = np.concatenate([self._tampon, nouveau])
            while len(self._tampon) >= DUREE_MORCEAU_S * self.frequence:
                self._transcrire(self._coupure())
            if final and len(self._tampon) >= MORCEAU_MIN_S * self.frequence:
                self._transcrire(len(self._tampon))
            if final:
                self._tampon = np.zeros(0, dtype=np.float32)

    def terminer(self) -> list[Phrase]:
        self.enregistreur.arreter()
        self.avancer(final=True)
        with self._verrou:
            return list(self._phrases)

    def annuler(self) -> None:
        self.enregistreur.arreter()
        with self._verrou:
            self._tampon = np.zeros(0, dtype=np.float32)
            self._phrases = []
