import time

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from moteur.erreurs import ConnexionRefusee
from moteur.idtoken import verifier_id_token
from outils import id_token


def test_id_token_accepte(cle, jwks):
    jeton = id_token(cle, nonce="n1")
    revendications = verifier_id_token(jeton, jwks, "oaiapp_123", "n1")
    assert revendications["sub"] == "utilisateur-1"
    assert revendications["email"] == "veto@exemple.invalid"


def test_id_token_sans_nonce_attendu(cle, jwks):
    assert verifier_id_token(id_token(cle), jwks, "oaiapp_123", None)["sub"] == "utilisateur-1"


@pytest.mark.parametrize("revendications, client_id, nonce", [
    ({"nonce": "autre"}, "oaiapp_123", "n1"),
    ({"nonce": None}, "oaiapp_123", "n1"),
    ({"nonce": "n1", "aud": "oaiapp_999"}, "oaiapp_123", "n1"),
    ({"nonce": "n1", "iss": "https://ailleurs.invalid"}, "oaiapp_123", "n1"),
    ({"nonce": "n1", "exp": int(time.time()) - 3600}, "oaiapp_123", "n1"),
    ({"nonce": "n1", "sub": None}, "oaiapp_123", "n1"),
], ids=["nonce", "nonce-absent", "audience", "emetteur", "expiration", "sujet-absent"])
def test_id_token_refuse(cle, jwks, revendications, client_id, nonce):
    with pytest.raises(ConnexionRefusee):
        verifier_id_token(id_token(cle, **revendications), jwks, client_id, nonce)


def test_id_token_mauvaise_signature(jwks):
    autre = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(ConnexionRefusee):
        verifier_id_token(id_token(autre, nonce="n1"), jwks, "oaiapp_123", "n1")


def test_id_token_illisible(jwks):
    with pytest.raises(ConnexionRefusee):
        verifier_id_token("pas-un-jeton", jwks, "oaiapp_123", None)
