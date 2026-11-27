"""Connexion « Sign in with ChatGPT » pour un client open source, sans secret ni clé API.

Références : https://developers.openai.com/siwc/token-sharing-open-source/sign-in,
.../profiles-and-sessions et .../errors-and-recovery.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.server
import logging
import secrets
import socket
import time
from dataclasses import dataclass, replace
from typing import Callable
from urllib.parse import parse_qs, quote, urlencode, urlsplit

import httpx

from .coffre import Coffre, Identifiants
from .erreurs import (AbonnementNonActive, ConnexionRefusee, ReconnexionNecessaire,
                      ServiceIndisponible)
from .idtoken import verifier_id_token

AUTORISATION = "https://auth.openai.com/api/accounts/authorize"
JETON = "https://auth.openai.com/api/accounts/oauth/token"
JWKS = "https://auth.openai.com/.well-known/jwks.json"
CONFIGURATION = "https://auth.openai.com/.well-known/openid-configuration"
REVOCATION_PAR_DEFAUT = "https://auth.openai.com/api/accounts/oauth/revoke"
RESSOURCE = "https://api.openai.com/v1"
PORTEES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
DROIT_ABONNEMENT = "chatgpt.tokens.use.direct"
CLIENT_ENREGISTREMENT = "dynamic_agent_client"
NOM_AGENT = "Assistant compte rendu veto"
CHEMIN_RETOUR = "/auth/callback"
PORT_PAR_DEFAUT = 1455
MARGE_EXPIRATION_S = 300
journal = logging.getLogger("moteur")
CODES_DEFINITIFS = frozenset({"invalid_grant", "invalid_refresh_token", "token_expired",
                              "refresh_token_expired", "refresh_token_invalidated",
                              "refresh_token_reused"})


@dataclass(frozen=True)
class Tentative:
    state: str
    nonce: str
    verifier: str
    redirect_uri: str
    client_id: str


def _defi(verifier: str) -> str:
    empreinte = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(empreinte).rstrip(b"=").decode("ascii")


def preparer_tentative(compte: Identifiants | None, port: int = PORT_PAR_DEFAUT) -> Tentative:
    """Valeurs neuves (state, nonce, PKCE) pour une tentative de connexion."""
    return Tentative(
        state=secrets.token_urlsafe(32),
        nonce=secrets.token_urlsafe(32),
        verifier=secrets.token_urlsafe(64),
        redirect_uri=f"http://127.0.0.1:{port}{CHEMIN_RETOUR}",
        client_id=compte.client_id if compte and compte.client_id else CLIENT_ENREGISTREMENT,
    )


def url_autorisation(t: Tentative, id_poste: str, compte: Identifiants | None) -> str:
    parametres = {
        "client_id": t.client_id,
        "response_type": "code",
        "redirect_uri": t.redirect_uri,
        "scope": PORTEES,
        "resource": RESSOURCE,
        "state": t.state,
        "nonce": t.nonce,
        "code_challenge_method": "S256",
        "code_challenge": _defi(t.verifier),
        "ext_agent_host_id": id_poste,
    }
    if t.client_id == CLIENT_ENREGISTREMENT:
        parametres["agent_name_hint"] = NOM_AGENT
    elif compte is not None:
        if compte.id_token:
            parametres["id_token_hint"] = compte.id_token
        if compte.email:
            parametres["login_hint"] = compte.email
        if compte.portees and DROIT_ABONNEMENT not in compte.portees:
            parametres["prompt"] = "consent"
    return f"{AUTORISATION}?{urlencode(parametres, quote_via=quote)}"


def _parametres(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url.strip()).query).items()}


def lire_retour(url_retour: str, t: Tentative) -> tuple[str, str]:
    """Contrôle l'adresse de retour et rend (code, client_id émis)."""
    q = _parametres(url_retour)
    if not hmac.compare_digest(q.get("state", ""), t.state):
        raise ConnexionRefusee(
            "La réponse de connexion ne correspond pas à cette tentative. Relancez la connexion.")
    if "error" in q:
        raise ConnexionRefusee("Connexion refusée ou annulée dans le navigateur.",
                               details=q["error"])
    code = q.get("code", "")
    if not code:
        raise ConnexionRefusee("La réponse de connexion ne contient pas de code. "
                               "Relancez la connexion.")
    client_id = q.get("client_id", "")
    if t.client_id == CLIENT_ENREGISTREMENT:
        if not client_id or client_id == CLIENT_ENREGISTREMENT:
            raise ConnexionRefusee("L'enregistrement de l'application n'a pas abouti. "
                                   "Relancez la connexion.")
    elif client_id and client_id != t.client_id:
        raise ConnexionRefusee("La réponse de connexion vise une autre inscription de "
                               "l'application. Rien n'a été modifié.")
    else:
        client_id = t.client_id
    return code, client_id


def port_libre(prefere: int = PORT_PAR_DEFAUT) -> int:
    """Le port préféré s'il est libre, sinon un autre port libre (seul le port peut changer)."""
    for port in (prefere, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return s.getsockname()[1]
    raise ConnexionRefusee("Aucun port local libre pour recevoir la réponse de connexion.")


PAGE_TERMINEE = ("<!doctype html><meta charset='utf-8'><title>Connexion</title>"
                 "<p>Connexion reçue. Vous pouvez fermer cette page et revenir au moteur.</p>")


def attendre_retour(port: int, delai_s: float = 300,
                    pret: Callable[[], None] | None = None) -> str:
    """Écoute sur 127.0.0.1:port et rend l'adresse complète de retour.

    `pret` est appelé une fois l'écoute ouverte : c'est là qu'il faut ouvrir le navigateur.
    """
    recu: list[str] = []

    class Gestionnaire(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - nom imposé
            if urlsplit(self.path).path != CHEMIN_RETOUR:
                self.send_error(404)
                return
            recu.append(f"http://127.0.0.1:{port}{self.path}")
            corps = PAGE_TERMINEE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *args):  # rien dans les journaux (l'adresse contient le code)
            pass

    try:
        serveur = http.server.HTTPServer(("127.0.0.1", port), Gestionnaire)
    except OSError as e:
        raise ConnexionRefusee(f"Le port local {port} est déjà utilisé.", details=str(e)) from None
    with serveur:
        if pret is not None:
            pret()
        limite = time.monotonic() + delai_s
        while not recu:
            reste = limite - time.monotonic()
            if reste <= 0:
                raise ConnexionRefusee("Aucune réponse de connexion reçue à temps. "
                                       "Relancez la connexion dans les réglages de l'extension.")
            serveur.timeout = min(reste, 0.5)
            serveur.handle_request()
    return recu[0]


def _code_erreur(r: httpx.Response) -> str:
    try:
        corps = r.json()
    except ValueError:
        return ""
    if not isinstance(corps, dict):
        return ""
    erreur = corps.get("error")
    if isinstance(erreur, dict):
        return str(erreur.get("code") or erreur.get("type") or "")
    if isinstance(erreur, str):
        return erreur
    return ""


def _detail(r: httpx.Response, code: str) -> str:
    """Détail technique d'un refus (statut, code, description, n° de demande), sans aucun secret."""
    description = ""
    try:
        corps = r.json()
    except ValueError:
        corps = None
    if isinstance(corps, dict):
        erreur = corps.get("error")
        description = (corps.get("error_description")
                       or (erreur.get("message") if isinstance(erreur, dict) else "")
                       or corps.get("detail") or "")
    description = " ".join(str(description).split())[:200]
    demande = r.headers.get("x-request-id") or r.headers.get("cf-ray") or ""
    texte = f"HTTP {r.status_code}" + (f" {code}" if code else "")
    if description:
        texte += f" : {description}"
    if demande:
        texte += f", demande {demande}"
    return texte


def _garder_inscription(coffre: Coffre, compte: Identifiants | None, client_id: str) -> Identifiants:
    """Garde l'identifiant d'application attribué, pour que la prochaine autorisation le réutilise."""
    if compte is not None and compte.client_id == client_id:
        return compte
    garde = (Identifiants(client_id=client_id, email="", sujet="") if compte is None
             else replace(compte, client_id=client_id))
    with coffre.verrou():
        coffre.ecrire(garde)
    return garde


def _poster(http: httpx.Client, url: str, donnees: dict[str, str]) -> httpx.Response:
    try:
        r = http.post(url, data=donnees)
    except httpx.TransportError:
        raise ServiceIndisponible() from None
    if r.status_code >= 500:
        raise ServiceIndisponible(details=f"HTTP {r.status_code}")
    return r


def _portees(valeur: object) -> tuple[str, ...]:
    if isinstance(valeur, str):
        return tuple(valeur.split())
    if isinstance(valeur, (list, tuple)):
        return tuple(str(v) for v in valeur)
    return ()


def se_connecter(http: httpx.Client, coffre: Coffre, id_poste: str,
                 obtenir_retour: Callable[[str], str],
                 port: int = PORT_PAR_DEFAUT) -> Identifiants:
    """Connexion complète. `obtenir_retour` reçoit l'adresse d'autorisation et rend celle de retour."""
    compte = coffre.lire()
    for essai in (1, 2):
        t = preparer_tentative(compte, port)
        url_retour = obtenir_retour(url_autorisation(t, id_poste, compte))
        code, client_id = lire_retour(url_retour, t)

        r = _poster(http, JETON, {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": code,
            "code_verifier": t.verifier,
            "redirect_uri": t.redirect_uri,
            "resource": RESSOURCE,
        })
        if r.status_code == 200:
            break
        code_erreur = _code_erreur(r)
        detail = _detail(r, code_erreur)
        journal.warning("Échange du code de connexion refusé (essai %d) : %s", essai, detail)
        if code_erreur != "invalid_grant":
            raise ConnexionRefusee("OpenAI a refusé la connexion. Relancez-la dans les réglages de "
                                   "l'extension ; si cela recommence, envoyez le détail entre parenthèses.",
                                   details=detail)
        # Doc OpenAI : abandonner ce code et refaire une autorisation neuve avec l'identifiant
        # d'application attribué à cette tentative (gardé aussi pour les prochaines connexions).
        compte = _garder_inscription(coffre, compte, client_id)
        if essai == 2:
            raise ConnexionRefusee("OpenAI a refusé deux fois d'ouvrir la session. Relancez la "
                                   "connexion dans les réglages de l'extension ; si cela recommence, "
                                   "envoyez le détail entre parenthèses.", details=detail)
    try:
        corps = r.json()
        jeton_identite = corps["id_token"]
        acces = corps["access_token"]
    except (ValueError, KeyError, TypeError):
        raise ConnexionRefusee("Réponse de connexion incomplète. Relancez la connexion.") from None

    try:
        jwks = http.get(JWKS).raise_for_status().json()
    except (httpx.HTTPError, ValueError):
        raise ServiceIndisponible("Impossible de vérifier l'identité renvoyée par OpenAI "
                                  "pour le moment. Réessayez dans quelques minutes.") from None
    revendications = verifier_id_token(jeton_identite, jwks, client_id, t.nonce)

    if compte is not None and compte.sujet and revendications["sub"] != compte.sujet:
        raise ConnexionRefusee(
            "Ce n'est pas le compte ChatGPT enregistré sur ce poste : rien n'a été modifié. "
            f"Reconnectez-vous avec le compte {compte.email or 'utilisé la première fois'}.")

    portees = _portees(corps.get("scope")) or _portees(_parametres(url_retour).get("scope"))
    if "scope" not in corps and "scope" not in _parametres(url_retour):
        portees = tuple(PORTEES.split())     # RFC 6749 §5.1 : absent = accordé tel que demandé
    ids = Identifiants(
        client_id=client_id,
        email=str(revendications.get("email", "")),
        sujet=str(revendications["sub"]),
        id_token=jeton_identite,
        access_token=acces,
        refresh_token=str(corps.get("refresh_token", "")),
        expire_le=time.time() + float(corps.get("expires_in", 3600)),
        portees=portees,
    )
    with coffre.verrou():
        coffre.ecrire(ids)
    if DROIT_ABONNEMENT not in portees:
        raise AbonnementNonActive()
    return ids


def jeton_valide(http: httpx.Client, coffre: Coffre, forcer: bool = False) -> str:
    """Jeton d'accès utilisable, renouvelé s'il expire dans moins de 5 minutes ou si `forcer`."""
    with coffre.verrou():
        ids = coffre.lire()
        if ids is None:
            raise ReconnexionNecessaire("Aucun compte ChatGPT n'est connecté sur ce poste. "
                                        "Connectez-vous dans les réglages de l'extension.")
        if not (ids.access_token or ids.refresh_token):
            raise ReconnexionNecessaire()
        if DROIT_ABONNEMENT not in ids.portees:
            raise AbonnementNonActive()
        if (not forcer and ids.access_token
                and ids.expire_le - time.time() > MARGE_EXPIRATION_S):
            return ids.access_token
        if not ids.refresh_token:
            raise ReconnexionNecessaire()

        r = _poster(http, JETON, {
            "grant_type": "refresh_token",
            "client_id": ids.client_id,
            "refresh_token": ids.refresh_token,
            "resource": RESSOURCE,
        })
        if r.status_code != 200:
            code = _code_erreur(r)
            if code in CODES_DEFINITIFS:
                coffre.effacer_jetons()
                raise ReconnexionNecessaire()
            journal.warning("Renouvellement de la session refusé : %s", _detail(r, code))
            if code == "invalid_client":
                raise ConnexionRefusee("L'inscription de l'application n'est plus reconnue. "
                                       "Relancez la connexion dans les réglages de l'extension.",
                                       details=code)
            raise ConnexionRefusee(details=_detail(r, code))
        try:
            corps = r.json()
            acces = str(corps["access_token"])
        except (ValueError, KeyError, TypeError):
            raise ServiceIndisponible("Réponse de renouvellement illisible. "
                                      "Réessayez dans quelques minutes.") from None
        nouveau = replace(
            ids,
            access_token=acces,
            refresh_token=str(corps.get("refresh_token") or ids.refresh_token),
            id_token=str(corps.get("id_token") or ids.id_token),
            expire_le=time.time() + float(corps.get("expires_in", 3600)),
            portees=_portees(corps.get("scope")) or ids.portees,
        )
        coffre.ecrire(nouveau)
        return nouveau.access_token


def deconnecter(http: httpx.Client, coffre: Coffre,
                attendre: Callable[[float], None] = time.sleep) -> bool:
    """Révoque la session puis efface les jetons. True si la révocation est confirmée."""
    with coffre.verrou():
        ids = coffre.lire()
        if ids is None or not ids.refresh_token:
            if ids is not None:
                coffre.effacer_jetons()
            return True
        adresse = REVOCATION_PAR_DEFAUT
        try:
            adresse = http.get(CONFIGURATION).raise_for_status().json()["revocation_endpoint"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        confirme = False
        for essai in range(3):
            try:
                r = http.post(adresse, data={"token": ids.refresh_token,
                                             "token_type_hint": "refresh_token",
                                             "client_id": ids.client_id})
                if r.status_code == 200:
                    confirme = True
                    break
                if r.status_code < 500:
                    break
            except httpx.TransportError:
                pass
            if essai < 2:
                attendre(2 ** essai)
        coffre.effacer_jetons()
        return confirme
