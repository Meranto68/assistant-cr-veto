"""Micros du PC et enregistrement. Le micro choisi n'est jamais remplacé en silence."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Protocol

import numpy as np

from .erreurs import MicroIndisponible
from .locuteurs import niveau_db

FREQUENCE = 16000
SEUIL_MUET_DB = -60.0
DELAI_MUET_S = 20.0
DELAI_COUPURE_S = 3.0
NOMS_VIRTUELS = ("mappeur de sons microsoft", "microsoft sound mapper",
                 "pilote de capture audio principal", "primary sound capture driver")


@dataclass(frozen=True)
class Micro:
    nom: str


class Flux(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...


class Backend(Protocol):
    def peripheriques(self) -> list[dict]: ...   # {"index", "nom", "entrees", "api"}
    def api_par_defaut(self) -> int: ...
    def ouvrir(self, index: int, frequence: int, rappel: Callable) -> Flux: ...


class BackendSoundDevice:
    """Accès réel aux micros (PortAudio), chargé seulement quand on s'en sert."""

    def __init__(self) -> None:
        import sounddevice
        self.sd = sounddevice

    def peripheriques(self) -> list[dict]:
        return [{"index": i, "nom": d["name"], "entrees": d["max_input_channels"],
                 "api": d["hostapi"]} for i, d in enumerate(self.sd.query_devices())]

    def api_par_defaut(self) -> int:
        return int(self.sd.default.hostapi)

    def ouvrir(self, index: int, frequence: int, rappel: Callable) -> Flux:
        return self.sd.InputStream(device=index, channels=1, samplerate=frequence,
                                   dtype="float32",
                                   callback=lambda donnees, n, t, etat: rappel(donnees, etat))


def _micros(backend: Backend) -> list[dict]:
    api = backend.api_par_defaut()
    vus: set[str] = set()
    resultat = []
    for p in backend.peripheriques():
        nom = str(p["nom"]).strip()
        if (p["api"] != api or p["entrees"] <= 0 or nom in vus
                or nom.casefold().startswith(NOMS_VIRTUELS)):
            continue
        vus.add(nom)
        resultat.append(p)
    return resultat


def lister_micros(backend: Backend) -> list[Micro]:
    return [Micro(p["nom"]) for p in _micros(backend)]


class Enregistreur:
    def __init__(self, nom: str, backend: Backend, frequence: int = FREQUENCE,
                 horloge: Callable[[], float] = time.monotonic) -> None:
        self.nom, self.backend, self.frequence, self.horloge = nom, backend, frequence, horloge
        self._verrou = threading.Lock()
        self._morceaux: list[np.ndarray] = []
        self._flux: Flux | None = None
        self._dernier_appel = self._dernier_son = 0.0

    def demarrer(self) -> None:
        trouve = [p for p in _micros(self.backend) if p["nom"] == self.nom]
        if not self.nom or not trouve:
            raise MicroIndisponible(f"Le micro « {self.nom or 'aucun'} » n'est pas branché. "
                                    "Branchez-le ou choisissez-en un autre dans les réglages.")
        self._dernier_appel = self._dernier_son = self.horloge()
        try:
            self._flux = self.backend.ouvrir(trouve[0]["index"], self.frequence, self._rappel)
            self._flux.start()
        except MicroIndisponible:
            raise
        except Exception as e:  # PortAudio : périphérique occupé ou refusé
            raise MicroIndisponible(f"Le micro « {self.nom} » ne peut pas être ouvert.",
                                    details=str(e)) from None

    def _rappel(self, donnees: np.ndarray, etat: object) -> None:
        echantillons = np.asarray(donnees, dtype=np.float32).reshape(-1).copy()
        maintenant = self.horloge()
        with self._verrou:
            self._morceaux.append(echantillons)
            self._dernier_appel = maintenant
            if niveau_db(echantillons) > SEUIL_MUET_DB:
                self._dernier_son = maintenant

    def lire(self) -> np.ndarray:
        with self._verrou:
            morceaux, self._morceaux = self._morceaux, []
        return np.concatenate(morceaux) if morceaux else np.zeros(0, dtype=np.float32)

    @property
    def alerte(self) -> str | None:
        if self._flux is None:
            return None
        maintenant = self.horloge()
        with self._verrou:
            appel, son = self._dernier_appel, self._dernier_son
        if maintenant - appel > DELAI_COUPURE_S:
            return "Le micro ne donne plus de son : est-il débranché ?"
        if maintenant - son > DELAI_MUET_S:
            return "Le micro semble muet : vérifiez qu'il n'est pas coupé."
        return None

    def arreter(self) -> None:
        flux, self._flux = self._flux, None
        if flux is not None:
            try:
                flux.stop()
                flux.close()
            except Exception:
                pass
