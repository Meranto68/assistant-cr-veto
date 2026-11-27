from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

sys.path.insert(0, str(Path(__file__).parent))

from moteur.coffre import Coffre, Identifiants  # noqa: E402

PORTEES = ("openid", "profile", "email", "offline_access", "resource.invoke",
           "chatgpt.tokens.use.direct")


@pytest.fixture(scope="session")
def cle():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def jwks(cle):
    publique = RSAAlgorithm.to_jwk(cle.public_key(), as_dict=True)
    publique.update({"kid": "cle-test", "alg": "RS256", "use": "sig"})
    return {"keys": [publique]}


@pytest.fixture
def compte() -> Identifiants:
    return Identifiants(
        client_id="oaiapp_123",
        email="veto@exemple.invalid",
        sujet="utilisateur-1",
        id_token="ancien-id-token",
        access_token="ancien-acces",
        refresh_token="ancien-renouvellement",
        expire_le=time.time() + 3600,
        portees=PORTEES,
    )


@pytest.fixture
def coffre(tmp_path) -> Coffre:
    return Coffre(tmp_path / "donnees")


@pytest.fixture
def coffre_expire(coffre, compte) -> Coffre:
    coffre.ecrire(replace(compte, expire_le=time.time() - 10))
    return coffre
