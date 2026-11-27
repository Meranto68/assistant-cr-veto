"""Chiffrement des données gardées sur le poste : DPAPI sous Windows (session de l'utilisateur).

Hors Windows (développement, tests), les fichiers sont seulement protégés par leurs droits.
"""

from __future__ import annotations

import sys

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

    def proteger(donnees: bytes) -> bytes:
        return _appel_dpapi("CryptProtectData", donnees)

    def deproteger(donnees: bytes) -> bytes:
        return _appel_dpapi("CryptUnprotectData", donnees)
else:
    def proteger(donnees: bytes) -> bytes:
        return donnees

    def deproteger(donnees: bytes) -> bytes:
        return donnees
