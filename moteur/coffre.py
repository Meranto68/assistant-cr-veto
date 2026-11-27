"""Rangement protégé des jetons de connexion ChatGPT, hors du dépôt.

Un seul fichier `jetons.bin` dans le dossier de données : droits 0600, et sous
Windows contenu chiffré pour la session de l'utilisateur (DPAPI). Les jetons ne
sont jamais écrits ailleurs, ni dans un journal.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Iterator

from .erreurs import ServiceIndisponible

FICHIER = "jetons.bin"
FICHIER_VERROU = "jetons.verrou"


@dataclass(frozen=True)
class Identifiants:
    client_id: str
    email: str
    sujet: str
    id_token: str = ""
    access_token: str = ""
    refresh_token: str = ""
    expire_le: float = 0.0              # secondes Unix
    portees: tuple[str, ...] = ()


if sys.platform == "win32":  # pragma: no cover - testé seulement sous Windows
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _INTERFACE_INTERDITE = 0x01

    def _appel_dpapi(nom: str, donnees: bytes) -> bytes:
        # CryptProtectData et CryptUnprotectData ont la même forme d'appel :
        # (entrée, description, entropie, réservé, invite, options, sortie).
        fonction = getattr(ctypes.windll.crypt32, nom)
        tampon = ctypes.create_string_buffer(donnees, len(donnees))
        entree = _Blob(len(donnees), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)))
        sortie = _Blob()
        if not fonction(ctypes.byref(entree), None, None, None, None,
                        _INTERFACE_INTERDITE, ctypes.byref(sortie)):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(sortie.pbData, sortie.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(sortie.pbData)

    def _proteger(donnees: bytes) -> bytes:
        return _appel_dpapi("CryptProtectData", donnees)

    def _deproteger(donnees: bytes) -> bytes:
        return _appel_dpapi("CryptUnprotectData", donnees)
else:
    def _proteger(donnees: bytes) -> bytes:
        return donnees

    def _deproteger(donnees: bytes) -> bytes:
        return donnees


class Coffre:
    def __init__(self, dossier: Path, attente_verrou: float = 30.0,
                 age_max_verrou: float = 60.0) -> None:
        self.dossier = Path(dossier)
        self.attente_verrou = attente_verrou
        self.age_max_verrou = age_max_verrou

    @property
    def _chemin(self) -> Path:
        return self.dossier / FICHIER

    def lire(self) -> Identifiants | None:
        try:
            brut = self._chemin.read_bytes()
        except FileNotFoundError:
            return None
        try:
            donnees = json.loads(_deproteger(brut).decode("utf-8"))
            donnees["portees"] = tuple(donnees.get("portees", ()))
            return Identifiants(**donnees)
        except (OSError, ValueError, TypeError, UnicodeDecodeError):
            return None

    def ecrire(self, ids: Identifiants) -> None:
        self.dossier.mkdir(parents=True, exist_ok=True)
        contenu = _proteger(json.dumps(asdict(ids)).encode("utf-8"))
        temporaire = self.dossier / (FICHIER + ".tmp")
        # O_BINARY : sous Windows, sans lui, chaque octet 0x0A devient 0x0D 0x0A.
        drapeaux = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        descripteur = os.open(temporaire, drapeaux, 0o600)
        with os.fdopen(descripteur, "wb") as f:
            f.write(contenu)
        if sys.platform != "win32":
            os.chmod(temporaire, 0o600)
        os.replace(temporaire, self._chemin)

    def effacer_jetons(self) -> None:
        ids = self.lire()
        if ids is not None:
            self.ecrire(replace(ids, id_token="", access_token="", refresh_token="",
                                expire_le=0.0))

    def supprimer(self) -> None:
        """Oublie entièrement le compte enregistré sur ce poste."""
        with contextlib.suppress(FileNotFoundError):
            self._chemin.unlink()

    @contextlib.contextmanager
    def verrou(self) -> Iterator[None]:
        """Un seul processus à la fois touche aux jetons (renouvellement qui tourne)."""
        self.dossier.mkdir(parents=True, exist_ok=True)
        chemin = self.dossier / FICHIER_VERROU
        limite = time.monotonic() + self.attente_verrou
        while True:
            try:
                descripteur = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                break
            except FileExistsError:
                with contextlib.suppress(FileNotFoundError):
                    if time.time() - chemin.stat().st_mtime > self.age_max_verrou:
                        chemin.unlink()
                        continue
                if time.monotonic() >= limite:
                    raise ServiceIndisponible(
                        "Une autre opération sur la connexion ChatGPT est en cours. "
                        "Réessayez dans un instant.")
                time.sleep(0.05)
        try:
            os.write(descripteur, str(os.getpid()).encode())
            os.close(descripteur)
            yield
        finally:
            with contextlib.suppress(FileNotFoundError):
                chemin.unlink()
