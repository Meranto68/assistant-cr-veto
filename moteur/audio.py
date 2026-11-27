"""Micros du PC et enregistrement. Le micro choisi n'est jamais remplacé en silence.

Windows montre chaque micro plusieurs fois, une fois par « famille » de pilotes (MME,
DirectSound, WASAPI…), parfois sous des noms un peu différents (MME coupe les noms à
31 lettres). On propose chaque micro une seule fois, sous son nom complet, et on l'ouvre
par la première famille qui accepte.
"""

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
LONGUEUR_NOM_MME = 31
NOMS_VIRTUELS = ("mappeur de sons microsoft", "microsoft sound mapper",
                 "pilote de capture audio principal", "primary sound capture driver")
# Familles essayées dans cet ordre ; WDM-KS est écarté (noms différents, accès exclusif).
ORDRE_API = ("Windows WASAPI", "MME", "Windows DirectSound")
APIS_ECARTEES = ("Windows WDM-KS",)
CONSEIL_CONFIDENTIALITE = ("Windows peut aussi bloquer le micro : Paramètres > Confidentialité et "
                           "sécurité > Microphone > « Autoriser les applications de bureau ».")


@dataclass(frozen=True)
class Micro:
    nom: str
    defaut: bool = False
    alias: tuple[str, ...] = ()


class Flux(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...


class Backend(Protocol):
    def peripheriques(self) -> list[dict]: ...   # {"index", "nom", "entrees", "api", "frequence"}
    def defaut_entree(self) -> int | None: ...
    def rafraichir(self) -> None: ...
    def ouvrir(self, peripherique: dict, frequence: int, rappel: Callable) -> Flux: ...


class _FluxSuivi:
    """Flux qui prévient le backend quand il est fermé (pour savoir quand relire la liste)."""

    def __init__(self, flux, fermer: Callable[[], None]) -> None:
        self._flux, self._fermer, self._ferme = flux, fermer, False

    def start(self) -> None:
        self._flux.start()

    def stop(self) -> None:
        self._flux.stop()

    def close(self) -> None:
        try:
            self._flux.close()
        finally:
            if not self._ferme:
                self._ferme = True
                self._fermer()


class BackendSoundDevice:
    """Accès réel aux micros (PortAudio), chargé seulement quand on s'en sert."""

    def __init__(self, module=None) -> None:
        if module is None:
            import sounddevice as module
        self.sd = module
        self._verrou = threading.Lock()
        self._ouverts = 0

    def peripheriques(self) -> list[dict]:
        apis = [a["name"] for a in self.sd.query_hostapis()]
        return [{"index": i, "nom": d["name"], "entrees": d["max_input_channels"],
                 "api": apis[d["hostapi"]] if d["hostapi"] < len(apis) else "",
                 "frequence": float(d.get("default_samplerate") or FREQUENCE)}
                for i, d in enumerate(self.sd.query_devices())]

    def defaut_entree(self) -> int | None:
        try:
            index = int(self.sd.default.device[0])
        except Exception:
            return None
        return index if index >= 0 else None

    def rafraichir(self) -> None:
        # PortAudio garde la liste vue à son démarrage (souvent l'ouverture de session Windows,
        # parfois avant que le micro soit prêt) : on la relit, mais jamais pendant un enregistrement.
        with self._verrou:
            if self._ouverts:
                return
            try:
                self.sd._terminate()
                self.sd._initialize()
            except Exception:
                pass

    def ouvrir(self, peripherique: dict, frequence: int, rappel: Callable) -> Flux:
        reglages = {}
        if peripherique.get("api") == "Windows WASAPI" and hasattr(self.sd, "WasapiSettings"):
            reglages["extra_settings"] = self.sd.WasapiSettings(auto_convert=True)
        with self._verrou:
            flux = self.sd.InputStream(device=peripherique["index"], channels=1, samplerate=frequence,
                                       dtype="float32",
                                       callback=lambda donnees, n, t, etat: rappel(donnees, etat),
                                       **reglages)
            self._ouverts += 1
        return _FluxSuivi(flux, self._ferme)

    def _ferme(self) -> None:
        with self._verrou:
            self._ouverts = max(0, self._ouverts - 1)


def _cle(nom: str) -> str:
    return " ".join(nom.casefold().split())


def _meme_micro(court: str, long: str) -> bool:
    """« court » est le même micro que « long » : même nom, ou nom coupé par MME."""
    return court == long or (len(court) >= LONGUEUR_NOM_MME and long.startswith(court))


def _groupes(backend: Backend) -> list[dict]:
    """Un groupe par micro : nom affiché (le plus complet), autres noms, appareils à essayer."""
    entrees = []
    for p in backend.peripheriques():
        nom = str(p["nom"]).strip()
        if (not nom or p["entrees"] <= 0 or p.get("api") in APIS_ECARTEES
                or nom.casefold().startswith(NOMS_VIRTUELS)):
            continue
        entrees.append(dict(p, nom=nom))
    groupes: list[dict] = []
    # Les noms les plus longs d'abord : un nom coupé rejoint le nom complet.
    for p in sorted(entrees, key=lambda p: -len(p["nom"])):
        cle = _cle(p["nom"])
        groupe = next((g for g in groupes if _meme_micro(cle, g["cle"])), None)
        if groupe is None:
            groupe = {"cle": cle, "nom": p["nom"], "noms": [], "appareils": [], "rang": p["index"]}
            groupes.append(groupe)
        if p["nom"] not in groupe["noms"]:
            groupe["noms"].append(p["nom"])
        groupe["appareils"].append(p)
        groupe["rang"] = min(groupe["rang"], p["index"])
    rang_api = {api: i for i, api in enumerate(ORDRE_API)}
    for g in groupes:
        g["appareils"].sort(key=lambda p: (rang_api.get(p.get("api"), len(ORDRE_API)), p["index"]))
    return sorted(groupes, key=lambda g: g["rang"])


def lister_micros(backend: Backend) -> list[Micro]:
    backend.rafraichir()
    defaut = backend.defaut_entree()
    return [Micro(g["nom"], defaut=any(p["index"] == defaut for p in g["appareils"]),
                  alias=tuple(n for n in g["noms"] if n != g["nom"]))
            for g in _groupes(backend)]


def trouver_micro(backend: Backend, nom: str) -> dict | None:
    """Groupe du micro appelé « nom » (nom affiché ou ancien nom), sans relire la liste."""
    if not nom:
        return None
    cle = _cle(nom)
    for g in _groupes(backend):
        if any(_cle(n) == cle for n in g["noms"]) or _meme_micro(cle, g["cle"]):
            return g
    return None


def _reechantillonner(audio: np.ndarray, source: float, cible: int) -> np.ndarray:
    if not len(audio) or source == cible:
        return audio
    n = int(round(len(audio) * cible / source))
    positions = np.arange(n, dtype=np.float64) * (source / cible)
    return np.interp(positions, np.arange(len(audio)), audio).astype(np.float32)


class Enregistreur:
    def __init__(self, nom: str, backend: Backend, frequence: int = FREQUENCE,
                 horloge: Callable[[], float] = time.monotonic) -> None:
        self.nom, self.backend, self.frequence, self.horloge = nom, backend, frequence, horloge
        self._verrou = threading.Lock()
        self._morceaux: list[np.ndarray] = []
        self._flux: Flux | None = None
        self._frequence_source: float = frequence
        self._dernier_appel = self._dernier_son = 0.0

    def demarrer(self) -> None:
        groupe = trouver_micro(self.backend, self.nom)
        if groupe is None and self.nom:
            self.backend.rafraichir()  # branché après le démarrage du PC ?
            groupe = trouver_micro(self.backend, self.nom)
        if groupe is None:
            raise MicroIndisponible(f"Le micro « {self.nom or 'aucun'} » n'est pas branché. "
                                    "Branchez-le ou choisissez-en un autre dans les réglages.")
        self._dernier_appel = self._dernier_son = self.horloge()
        erreurs = []
        essais = [(p, self.frequence) for p in groupe["appareils"]]
        essais += [(p, int(p["frequence"])) for p in groupe["appareils"]
                   if int(p.get("frequence") or self.frequence) != self.frequence]
        for peripherique, frequence in essais:
            flux = None
            try:
                flux = self.backend.ouvrir(peripherique, frequence, self._rappel)
                self._frequence_source = frequence
                flux.start()
                self._flux = flux
                return
            except Exception as e:  # PortAudio : fréquence refusée, périphérique occupé…
                erreurs.append(f"{peripherique.get('api', '?')}/{frequence}: {type(e).__name__}")
                if flux is not None:
                    try:
                        flux.close()
                    except Exception:
                        pass
        raise MicroIndisponible(f"Le micro « {self.nom} » ne peut pas être ouvert. "
                                "Est-il utilisé par un autre programme ? " + CONSEIL_CONFIDENTIALITE,
                                details="; ".join(erreurs))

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
        audio = np.concatenate(morceaux) if morceaux else np.zeros(0, dtype=np.float32)
        return _reechantillonner(audio, self._frequence_source, self.frequence)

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
            return "Le micro semble muet : vérifiez qu'il n'est pas coupé. " + CONSEIL_CONFIDENTIALITE
        return None

    def arreter(self) -> None:
        flux, self._flux = self._flux, None
        if flux is not None:
            try:
                flux.stop()
                flux.close()
            except Exception:
                pass
