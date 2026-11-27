"""Appels à ChatGPT avec l'abonnement de l'utilisateur (API Responses, en flux, sans stockage).

Références : https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference,
.../preview-limitations et .../errors-and-recovery.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Callable, Iterator

import httpx

from .erreurs import (AbonnementNonActive, ConnexionRefusee, ErreurMoteur, QuotaAtteint,
                      ReponseInvalide, ServiceIndisponible)

API = "https://api.openai.com/v1"
PAUSES_S = (2, 5, 15)
DELAIS = httpx.Timeout(30.0, read=180.0)

Jeton = Callable[[bool], str]          # argument : forcer le renouvellement

CODES_QUOTA = frozenset({"subscription_sharing_usage_limit_exceeded"})
CODES_NON_ELIGIBLE = frozenset({"subscription_sharing_user_not_eligible"})
CODES_TEMPORAIRES = frozenset({"subscription_sharing_usage_unavailable",
                               "subscription_sharing_user_unavailable"})


@dataclass(frozen=True)
class Modele:
    slug: str
    nom: str


class _Reessayer(Exception):
    """Panne passagère : la demande peut être renvoyée après une pause."""


def _code_et_detail(corps: object) -> tuple[str, str]:
    if not isinstance(corps, dict):
        return "", ""
    erreur = corps.get("error")
    if isinstance(erreur, dict):
        code = str(erreur.get("code") or "")
        param = erreur.get("param")
        return code, f"param={param}" if param else ""
    if isinstance(erreur, str):
        return erreur, ""
    detail = corps.get("detail")
    return "", str(detail) if detail else ""


def _erreur_pour(statut: int | None, code: str, detail: str, requete: str) -> Exception:
    """Traduit une erreur d'admission ou de flux. Rend _Reessayer pour une panne passagère."""
    if statut == 429 or code in CODES_QUOTA:
        return QuotaAtteint()
    if code in CODES_NON_ELIGIBLE:
        return AbonnementNonActive()
    if statut == 503 or (statut is not None and statut >= 500) or code in CODES_TEMPORAIRES:
        return _Reessayer()
    morceaux = [f"HTTP {statut}" if statut else "", code, detail,
                f"requête {requete}" if requete else ""]
    details = ", ".join(m for m in morceaux if m)
    if statut == 401:
        return ConnexionRefusee("ChatGPT n'accepte pas la connexion de ce poste. "
                                "Reconnectez-vous dans les réglages de l'extension (ou : python -m moteur connexion)", details=details)
    if statut == 403:
        return ConnexionRefusee("ChatGPT refuse l'accès pour ce compte (droits, compte ou région).",
                                details=details)
    return ConnexionRefusee("ChatGPT a refusé la demande.", details=details)


def _envoyer(http: httpx.Client, jeton: Jeton, methode: str, url: str,
             attendre: Callable[[float], None], lire: Callable[[httpx.Response], object],
             **options) -> object:
    """Envoie la requête avec les règles communes : 401 → un renouvellement, panne → pauses."""
    forcer = False
    pauses = list(PAUSES_S)
    while True:
        try:
            entetes = {"Authorization": f"Bearer {jeton(forcer)}"}
            with http.stream(methode, url, headers=entetes, timeout=DELAIS, **options) as r:
                if r.status_code == 200:
                    return lire(r)
                r.read()
                try:
                    code, detail = _code_et_detail(r.json())
                except ValueError:
                    code, detail = "", ""
                if r.status_code == 401 and not forcer:
                    forcer = True
                    continue
                raise _erreur_pour(r.status_code, code, detail, r.headers.get("x-request-id", ""))
        except (_Reessayer, httpx.TransportError):
            if not pauses:
                raise ServiceIndisponible() from None
            attendre(pauses.pop(0))


def lister_modeles(http: httpx.Client, jeton: Jeton,
                   attendre: Callable[[float], None] = time.sleep) -> list[Modele]:
    def lire(r: httpx.Response) -> list[Modele]:
        r.read()
        try:
            entrees = r.json().get("models", [])
        except (ValueError, AttributeError):
            raise ReponseInvalide("La liste des modèles ChatGPT est illisible.") from None
        return [Modele(str(e["slug"]), str(e.get("display_name") or e["slug"]))
                for e in entrees
                if isinstance(e, dict) and e.get("visibility") == "list" and e.get("slug")]

    return _envoyer(http, jeton, "GET", f"{API}/models", attendre, lire)


def _evenements(r: httpx.Response) -> Iterator[dict]:
    for ligne in r.iter_lines():
        if not ligne.startswith("data:"):
            continue
        charge = ligne[5:].strip()
        if not charge or charge == "[DONE]":
            continue
        try:
            evenement = json.loads(charge)
        except ValueError:
            raise ReponseInvalide() from None
        if isinstance(evenement, dict):
            yield evenement


def _texte_final(evenement: dict) -> str:
    reponse = evenement.get("response")
    if not isinstance(reponse, dict):
        return ""
    morceaux = []
    for sortie in reponse.get("output") or []:
        for contenu in (sortie.get("content") or []) if isinstance(sortie, dict) else []:
            if isinstance(contenu, dict) and contenu.get("type") == "output_text":
                morceaux.append(str(contenu.get("text", "")))
    return "".join(morceaux)


def _lire_flux(r: httpx.Response) -> str:
    morceaux: list[str] = []
    for evenement in _evenements(r):
        genre = evenement.get("type")
        if genre == "response.output_text.delta":
            morceaux.append(str(evenement.get("delta", "")))
        elif genre == "response.completed":
            return "".join(morceaux) or _texte_final(evenement)
        elif genre == "response.failed":
            reponse = evenement.get("response")
            erreur = reponse.get("error") if isinstance(reponse, dict) else None
            code = str(erreur.get("code") or "") if isinstance(erreur, dict) else ""
            exception = _erreur_pour(None, code, "", "")
            if isinstance(exception, ConnexionRefusee):
                raise ReponseInvalide(details=code or "response.failed")
            raise exception
        elif genre == "response.incomplete":
            raise ReponseInvalide(details="response.incomplete")
    raise ReponseInvalide(details="flux terminé sans response.completed")


def demander(http: httpx.Client, jeton: Jeton, modele: str, instructions: str,
             messages: list[dict[str, str]],
             attendre: Callable[[float], None] = time.sleep) -> str:
    """Texte complet de la réponse ; jamais de texte partiel (sinon une ErreurMoteur)."""
    corps = {"model": modele, "instructions": instructions, "input": messages,
             "store": False, "stream": True}
    texte = _envoyer(http, jeton, "POST", f"{API}/responses", attendre, _lire_flux, json=corps)
    if not isinstance(texte, str):  # pragma: no cover - garde-fou
        raise ErreurMoteur()
    return texte
