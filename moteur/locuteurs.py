"""Qui parle ? Le niveau sonore de chaque phrase, comparé à celui du vétérinaire.

Avec un micro porté par le vétérinaire, sa voix arrive plus fort que celle des autres.
Avec un micro posé, le niveau ne dit rien : tout est « voix incertaine ».
"""

from __future__ import annotations

import numpy as np

from .consultation import Locuteur

SEUIL_VETO_DB = 6.0      # jusqu'à 6 dB sous la référence : le vétérinaire
SEUIL_AUTRE_DB = 14.0    # à 14 dB ou plus sous la référence : une autre personne
SILENCE_DB = -120.0
PHRASES_MIN = 5


def niveau_db(echantillons: np.ndarray) -> float:
    """Niveau efficace (RMS) en dB par rapport à la pleine échelle."""
    if echantillons.size == 0:
        return SILENCE_DB
    rms = float(np.sqrt(np.mean(np.square(echantillons.astype(np.float64)))))
    return SILENCE_DB if rms <= 1e-6 else max(SILENCE_DB, 20.0 * np.log10(rms))


def reference(niveaux: list[float], calibre: float | None) -> float | None:
    """Niveau de la voix du vétérinaire pour cette consultation.

    Avec assez de phrases : le 90e centile (la voix la plus proche du micro porté).
    Sinon : le niveau mesuré à l'essai du micro, ou à défaut la phrase la plus forte.
    """
    if len(niveaux) >= PHRASES_MIN:
        return float(np.percentile(niveaux, 90))
    if calibre is not None:
        return calibre
    return max(niveaux) if niveaux else None


def classer_phrase(phrase, reference_db: float | None, porte: bool) -> Locuteur:
    """Comme classer, mais une phrase qui mêle voix proche et voix lointaine est incertaine."""
    haut, bas = getattr(phrase, "niveau_haut", None), getattr(phrase, "niveau_bas", None)
    if (porte and reference_db is not None and haut is not None and bas is not None
            and haut >= reference_db - SEUIL_VETO_DB and bas <= reference_db - SEUIL_AUTRE_DB):
        return Locuteur.INCERTAIN
    return classer(phrase.niveau_db, reference_db, porte)


def classer(niveau: float, reference_db: float | None, porte: bool) -> Locuteur:
    if not porte or reference_db is None:
        return Locuteur.INCERTAIN
    if niveau >= reference_db - SEUIL_VETO_DB:
        return Locuteur.VETO
    if niveau <= reference_db - SEUIL_AUTRE_DB:
        return Locuteur.AUTRE
    return Locuteur.INCERTAIN
