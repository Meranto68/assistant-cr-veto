"""Vérification de l'identité (id_token) renvoyée par OpenAI."""

from __future__ import annotations

import hmac

import jwt

from .erreurs import ConnexionRefusee

EMETTEUR = "https://auth.openai.com"
ALGORITHME = "RS256"


def verifier_id_token(id_token: str, jwks: dict, client_id: str, nonce: str | None) -> dict:
    """Rend les revendications si signature, émetteur, audience, expiration et nonce sont bons."""
    try:
        entete = jwt.get_unverified_header(id_token)
        cles = jwt.PyJWKSet.from_dict(jwks)
        identifiant = entete.get("kid")
        candidates = [k for k in cles.keys if identifiant is None or k.key_id == identifiant]
        if not candidates:
            raise jwt.InvalidTokenError("clé de signature inconnue")
        revendications = jwt.decode(
            id_token, candidates[0].key, algorithms=[ALGORITHME], audience=client_id,
            issuer=EMETTEUR, leeway=60, options={"require": ["exp", "iss", "aud", "sub"]})
    except (jwt.PyJWTError, ValueError, TypeError, KeyError) as e:
        raise ConnexionRefusee(
            "L'identité renvoyée par OpenAI n'a pas pu être vérifiée. Relancez la connexion.",
            details=type(e).__name__) from None
    if nonce is not None and not hmac.compare_digest(str(revendications.get("nonce", "")), nonce):
        raise ConnexionRefusee(
            "La réponse de connexion ne correspond pas à cette tentative. Relancez la connexion.")
    return revendications
