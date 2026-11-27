"""Outils communs aux tests (aucun accès réseau)."""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qsl, urlsplit

import httpx
import jwt

EMETTEUR = "https://auth.openai.com"


def client(gestionnaire) -> httpx.Client:
    """Client HTTP dont chaque requête est confiée à `gestionnaire`."""
    return httpx.Client(transport=httpx.MockTransport(gestionnaire))


def requete(url: str) -> dict[str, str]:
    return dict(parse_qsl(urlsplit(url).query))


def formulaire(r: httpx.Request) -> dict[str, str]:
    return dict(parse_qsl(r.content.decode()))


def id_token(cle_privee, **revendications) -> str:
    maintenant = int(time.time())
    contenu = {
        "iss": EMETTEUR,
        "aud": "oaiapp_123",
        "sub": "utilisateur-1",
        "email": "veto@exemple.invalid",
        "iat": maintenant,
        "exp": maintenant + 3600,
    }
    contenu.update(revendications)
    contenu = {k: v for k, v in contenu.items() if v is not None}
    return jwt.encode(contenu, cle_privee, algorithm="RS256", headers={"kid": "cle-test"})


def flux(*evenements) -> httpx.Response:
    """Réponse en flux (server-sent events) faite des événements donnés."""
    corps = "".join(f"event: {e.get('type', '')}\ndata: {json.dumps(e)}\n\n" for e in evenements)
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=corps.encode())


def consultation(paroles=(), animal=(), proprietaire=(), factures=(), veterinaire=(), **fiche):
    """Consultation fictive dont toutes les paroles sont celles du vétérinaire."""
    from moteur.consultation import Consultation, Fiche, Locuteur, NomsPrives, Segment

    return Consultation(
        fiche=Fiche(espece=fiche.pop("espece", "chien"), lignes_facture=tuple(factures), **fiche),
        segments=tuple(Segment(Locuteur.VETO, p) for p in paroles),
        noms=NomsPrives(animal=tuple(animal), proprietaire=tuple(proprietaire),
                        veterinaire=tuple(veterinaire)),
    )


def textes(c) -> str:
    """Toutes les paroles et tous les champs de la fiche, réunis."""
    from dataclasses import astuple

    morceaux = [s.texte for s in c.segments]
    for valeur in astuple(c.fiche):
        morceaux.extend(valeur if isinstance(valeur, tuple) else [valeur])
    return "\n".join(morceaux)
