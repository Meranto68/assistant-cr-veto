"""API locale du moteur pour l'extension. Reste sur le PC et n'accepte que l'extension.

Refus si l'en-tête Host n'est pas local (attaque par rebond DNS). Ensuite :
- un envoi (POST) doit venir de l'extension (en-tête Origin) : un site web ne peut pas l'imiter ;
- une lecture (GET) doit porter l'en-tête Origin de l'extension ou le jeton secret du moteur.
  Chrome n'envoie pas Origin sur les lectures d'une extension autorisée sur l'adresse ;
  l'extension demande donc d'abord le jeton par un envoi (POST /jeton), qui, lui, porte Origin.
  Un site web ne peut ni obtenir le jeton ni ajouter l'en-tête sans l'accord du moteur.
Aucun contenu de consultation n'est écrit dans un journal.
"""

from __future__ import annotations

import json
import logging
import hmac
import re
import secrets
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Protocol
from urllib.parse import parse_qs, urlsplit

from .erreurs import ErreurMoteur

PORT = 47811
ID_EXTENSION = "cdchlbnniajllbbennblcaphjogmkdkg"
ORIGINES = frozenset({f"chrome-extension://{ID_EXTENSION}"})
TAILLE_MAX = 1_000_000
ENTETE_JETON = "X-Assistant-Jeton"
DOSSIER_EXTENSION = r"%LOCALAPPDATA%\Programs\AssistantCRVeto\extension"
_ID = r"([0-9a-f]{32})"

journal = logging.getLogger("moteur")


class Moteur(Protocol):
    def etat(self) -> dict: ...
    def micros(self) -> list[dict]: ...
    def choisir_micro(self, nom: str, porte: bool) -> dict: ...
    def essai_micro(self) -> dict: ...
    def choisir_modele(self, nom: str) -> dict: ...
    def connexion(self) -> dict: ...
    def deconnexion(self) -> dict: ...
    def demarrer(self, corps: dict) -> dict: ...
    def terminer(self, ident: str) -> dict: ...
    def consultation(self, ident: str) -> dict | None: ...
    def consultations(self, cle: str) -> list[dict]: ...
    def effacer(self, ident: str) -> dict: ...
    def rempli(self, ident: str) -> dict: ...


class _Introuvable(Exception):
    pass


def _routes(m: Moteur, methode: str, chemin: str, requete: dict, corps: dict):
    if methode == "GET":
        if chemin == "/etat":
            return m.etat()
        if chemin == "/micros":
            return m.micros()
        if chemin == "/consultations":
            return m.consultations(requete.get("cle", ""))
        trouve = re.fullmatch(f"/consultations/{_ID}", chemin)
        if trouve:
            resultat = m.consultation(trouve.group(1))
            if resultat is None:
                raise _Introuvable()
            return resultat
    if methode == "POST":
        simples = {"/micro/essai": m.essai_micro, "/connexion": m.connexion,
                   "/deconnexion": m.deconnexion}
        if chemin in simples:
            return simples[chemin]()
        if chemin == "/micro":
            return m.choisir_micro(str(corps.get("nom", "")), bool(corps.get("porte", True)))
        if chemin == "/modele":
            return m.choisir_modele(str(corps.get("nom", "")))
        if chemin == "/consultations":
            return m.demarrer(corps)
        trouve = re.fullmatch(f"/consultations/{_ID}/(terminer|effacer|rempli)", chemin)
        if trouve:
            action = {"terminer": m.terminer, "effacer": m.effacer, "rempli": m.rempli}
            return action[trouve.group(2)](trouve.group(1))
    raise _Introuvable()


class _Serveur(ThreadingHTTPServer):
    """Un seul moteur par poste : sous Windows, le port est réservé en exclusivité."""

    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class _Refus(Exception):
    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


def creer_serveur(moteur: Moteur, port: int = PORT, origines=ORIGINES,
                  jeton: str | None = None) -> ThreadingHTTPServer:
    jeton = jeton or secrets.token_hex(32)

    class Gestionnaire(BaseHTTPRequestHandler):
        server_version = "AssistantCRVeto"
        timeout = 30

        def log_message(self, *args):          # rien dans les journaux
            pass

        def _origine_autorisee(self) -> str | None:
            vrai_port = self.server.server_address[1]
            hote = self.headers.get("Host", "")
            if hote not in {f"127.0.0.1:{vrai_port}", f"localhost:{vrai_port}"}:
                return None
            origine = self.headers.get("Origin", "")
            return origine if origine in origines else None

        def _autoriser(self, methode: str) -> str | None:
            """Origine à renvoyer à l'extension (ou None si elle n'a pas envoyé Origin) ; _Refus sinon."""
            origine = self._origine_autorisee()
            if origine is not None:
                return origine
            vrai_port = self.server.server_address[1]
            if self.headers.get("Host", "") not in {f"127.0.0.1:{vrai_port}", f"localhost:{vrai_port}"}:
                raise _Refus("Origine refusée : seule l'extension peut parler au moteur.")
            recue = self.headers.get("Origin")
            if recue and recue.startswith(("chrome-extension://", "extension://")):
                raise _Refus("Extension refusée : ce n'est pas celle installée avec le moteur. Dans "
                             "chrome://extensions, retirez-la puis chargez le dossier « extension » du "
                             f"programme installé ({DOSSIER_EXTENSION}).")
            if recue or methode != "GET":
                raise _Refus("Origine refusée : seule l'extension peut parler au moteur.")
            fourni = self.headers.get(ENTETE_JETON, "")
            if not fourni or not hmac.compare_digest(fourni.encode(), jeton.encode()):
                raise _Refus("Accès refusé : jeton de l'extension absent ou périmé.", code="jeton")
            return None

        def _repondre(self, statut: int, donnees, origine: str | None) -> None:
            corps = b"" if donnees is None else json.dumps(donnees, ensure_ascii=False).encode()
            self.send_response(statut)
            if origine:
                self.send_header("Access-Control-Allow-Origin", origine)
                self.send_header("Vary", "Origin")
            self.send_header("Cache-Control", "no-store")
            if donnees is not None:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def do_OPTIONS(self):  # noqa: N802 - nom imposé
            origine = self._origine_autorisee()
            if origine is None:
                self._repondre(403, {"erreur": "Origine refusée."}, None)
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origine)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", f"Content-Type, {ENTETE_JETON}")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _traiter(self, methode: str) -> None:
            try:
                origine = self._autoriser(methode)
            except _Refus as refus:
                reponse = {"erreur": str(refus)}
                if refus.code:
                    reponse["code"] = refus.code
                self._repondre(403, reponse, None)
                return
            adresse = urlsplit(self.path)
            if methode == "POST" and adresse.path == "/jeton":
                # Seulement par un envoi portant l'Origin de l'extension (vérifié ci-dessus).
                self._repondre(200, {"jeton": jeton}, origine)
                return
            requete = {k: v[0] for k, v in parse_qs(adresse.query).items()}
            corps: dict = {}
            if methode == "POST":
                taille = int(self.headers.get("Content-Length") or 0)
                if taille > TAILLE_MAX:
                    self._repondre(413, {"erreur": "Demande trop grande."}, origine)
                    return
                brut = self.rfile.read(taille) if taille else b""
                try:
                    corps = json.loads(brut.decode("utf-8")) if brut else {}
                except (ValueError, UnicodeDecodeError):
                    self._repondre(400, {"erreur": "Demande illisible."}, origine)
                    return
                if not isinstance(corps, dict):
                    self._repondre(400, {"erreur": "Demande illisible."}, origine)
                    return
            try:
                self._repondre(200, _routes(moteur, methode, adresse.path, requete, corps), origine)
            except _Introuvable:
                self._repondre(404, {"erreur": "Introuvable."}, origine)
            except ErreurMoteur as e:
                self._repondre(400, {"erreur": str(e)}, origine)
            except Exception as e:                      # rien d'interne n'est renvoyé
                journal.error("Erreur interne sur %s %s : %s", methode, adresse.path,
                              type(e).__name__)
                self._repondre(500, {"erreur": "Erreur interne du moteur."}, origine)

        def do_GET(self):  # noqa: N802
            self._traiter("GET")

        def do_POST(self):  # noqa: N802
            self._traiter("POST")

    return _Serveur(("127.0.0.1", port), Gestionnaire)
