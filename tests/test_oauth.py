import base64
import hashlib
import socket
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlencode

import httpx
import pytest

from moteur.erreurs import (AbonnementNonActive, ConnexionRefusee, ReconnexionNecessaire,
                            ServiceIndisponible)
from moteur.oauth import (attendre_retour, deconnecter, jeton_valide, lire_retour,
                          preparer_tentative, se_connecter, url_autorisation)
from outils import client, formulaire, id_token, requete

JETON = "https://auth.openai.com/api/accounts/oauth/token"
JWKS = "https://auth.openai.com/.well-known/jwks.json"
CONFIGURATION = "https://auth.openai.com/.well-known/openid-configuration"
REVOCATION = "https://auth.openai.com/api/accounts/oauth/revoke"
TOUTES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"


def test_premiere_connexion():
    t = preparer_tentative(None)
    q = requete(url_autorisation(t, "urn:uuid:x", None))
    assert q["client_id"] == "dynamic_agent_client"
    assert q["agent_name_hint"] == "Assistant compte rendu veto"
    assert q["ext_agent_host_id"] == "urn:uuid:x"
    assert q["redirect_uri"] == "http://127.0.0.1:1455/auth/callback"
    assert q["scope"] == TOUTES
    assert q["resource"] == "https://api.openai.com/v1"
    assert q["response_type"] == "code" and q["code_challenge_method"] == "S256"
    assert q["state"] and q["nonce"] and q["code_challenge"]
    attendu = base64.urlsafe_b64encode(hashlib.sha256(t.verifier.encode()).digest()).rstrip(b"=")
    assert q["code_challenge"] == attendu.decode()
    assert "id_token_hint" not in q and "prompt" not in q


def test_adresse_d_autorisation():
    url = url_autorisation(preparer_tentative(None), "urn:uuid:x", None)
    assert url.startswith("https://auth.openai.com/api/accounts/authorize?")


def test_tentatives_differentes():
    a, b = preparer_tentative(None), preparer_tentative(None)
    assert a.state != b.state and a.nonce != b.nonce and a.verifier != b.verifier


def test_reconnexion_sans_nom_agent(compte):
    t = preparer_tentative(compte, port=1460)
    q = requete(url_autorisation(t, "urn:uuid:x", compte))
    assert q["client_id"] == "oaiapp_123"
    assert "agent_name_hint" not in q
    assert q["id_token_hint"] == "ancien-id-token"
    assert q["login_hint"] == "veto@exemple.invalid"
    assert q["redirect_uri"] == "http://127.0.0.1:1460/auth/callback"
    assert "prompt" not in q


def test_reconnexion_redemande_le_consentement(compte):
    sans_droit = replace(compte, portees=("openid", "profile", "email"), id_token="")
    q = requete(url_autorisation(preparer_tentative(sans_droit), "urn:uuid:x", sans_droit))
    assert q["prompt"] == "consent"
    assert "id_token_hint" not in q


@pytest.mark.parametrize("requete_retour", [
    "error=access_denied&state={s}",
    "code=c&state=autre&client_id=oaiapp_1",
    "code=c&state={s}",
    "state={s}&client_id=oaiapp_1",
])
def test_retour_refuse(requete_retour):
    t = preparer_tentative(None)
    with pytest.raises(ConnexionRefusee):
        lire_retour(f"{t.redirect_uri}?{requete_retour.format(s=t.state)}", t)


def test_retour_accepte():
    t = preparer_tentative(None)
    assert lire_retour(f"{t.redirect_uri}?code=c&state={t.state}&client_id=oaiapp_1", t) == (
        "c", "oaiapp_1")


def test_retour_de_reconnexion(compte):
    t = preparer_tentative(compte)
    assert lire_retour(f"{t.redirect_uri}?code=c&state={t.state}", t) == ("c", "oaiapp_123")
    with pytest.raises(ConnexionRefusee):
        lire_retour(f"{t.redirect_uri}?code=c&state={t.state}&client_id=oaiapp_999", t)


def _serveur_openai(cle, jwks, scope=TOUTES, sujet="utilisateur-1", vus=None):
    """Simule l'échange du code : rend un id_token signé avec le nonce de la tentative."""
    etat = {}

    def obtenir_retour(url):
        q = requete(url)
        etat["nonce"] = q["nonce"]
        retour = {"code": "code-1", "state": q["state"], "client_id": "oaiapp_123"}
        return f"{q['redirect_uri']}?{urlencode(retour)}"

    def gerer(r: httpx.Request):
        if vus is not None:
            vus.append(r)
        if str(r.url) == JWKS:
            return httpx.Response(200, json=jwks)
        if str(r.url) == JETON:
            corps = {
                "access_token": "acces-1", "refresh_token": "renouvellement-1",
                "id_token": id_token(cle, nonce=etat["nonce"], sub=sujet),
                "token_type": "Bearer", "expires_in": 3600, "scope": scope,
            }
            if scope is None:
                del corps["scope"]
            return httpx.Response(200, json=corps)
        return httpx.Response(404)

    return client(gerer), obtenir_retour


def test_connexion_enregistre_le_compte(cle, jwks, coffre):
    vus = []
    http, obtenir_retour = _serveur_openai(cle, jwks, vus=vus)
    ids = se_connecter(http, coffre, "urn:uuid:x", obtenir_retour)
    assert (ids.client_id, ids.email, ids.sujet, ids.access_token) == (
        "oaiapp_123", "veto@exemple.invalid", "utilisateur-1", "acces-1")
    assert coffre.lire() == ids
    echange = formulaire(next(r for r in vus if str(r.url) == JETON))
    assert echange["grant_type"] == "authorization_code"
    assert echange["client_id"] == "oaiapp_123"
    assert echange["code"] == "code-1"
    assert echange["redirect_uri"] == "http://127.0.0.1:1455/auth/callback"
    assert echange["resource"] == "https://api.openai.com/v1"
    assert echange["code_verifier"]
    assert "client_secret" not in echange


def test_connexion_sans_droit_abonnement(cle, jwks, coffre):
    http, obtenir_retour = _serveur_openai(cle, jwks, scope="openid profile email")
    with pytest.raises(AbonnementNonActive):
        se_connecter(http, coffre, "urn:uuid:x", obtenir_retour)
    assert coffre.lire().client_id == "oaiapp_123"
    with pytest.raises(AbonnementNonActive):
        jeton_valide(http, coffre)


def test_reconnexion_autre_compte_refusee(cle, jwks, coffre, compte):
    coffre.ecrire(compte)
    http, obtenir_retour = _serveur_openai(cle, jwks, sujet="quelqu-un-d-autre")
    with pytest.raises(ConnexionRefusee):
        se_connecter(http, coffre, "urn:uuid:x", obtenir_retour)
    assert coffre.lire() == compte


def _serveur_qui_refuse(cle, jwks, refus: int, vus: list):
    """Refuse les `refus` premiers échanges de code (invalid_grant), accepte les suivants."""
    etat = {"echanges": 0, "urls": []}

    def obtenir_retour(url):
        q = requete(url)
        etat["urls"].append(url)
        etat["nonce"] = q["nonce"]
        retour = {"code": f"code-{len(etat['urls'])}", "state": q["state"]}
        if q["client_id"] == "dynamic_agent_client":
            retour["client_id"] = "oaiapp_123"
        return f"{q['redirect_uri']}?{urlencode(retour)}"

    def gerer(r: httpx.Request):
        vus.append(r)
        if str(r.url) == JWKS:
            return httpx.Response(200, json=jwks)
        etat["echanges"] += 1
        if etat["echanges"] <= refus:
            return httpx.Response(400, headers={"x-request-id": "req-42"},
                                  json={"error": "invalid_grant",
                                        "error_description": "Invalid authorization code"})
        return httpx.Response(200, json={
            "access_token": "acces-1", "refresh_token": "renouvellement-1",
            "id_token": id_token(cle, nonce=etat["nonce"]), "expires_in": 3600, "scope": TOUTES})

    return client(gerer), obtenir_retour, etat


def test_code_refuse_on_relance_une_fois_avec_l_identifiant_attribue(cle, jwks, coffre):
    # Doc OpenAI : sur invalid_grant, abandonner le code et refaire une autorisation neuve
    # avec l'identifiant d'application attribué à cette tentative.
    vus = []
    http, obtenir_retour, etat = _serveur_qui_refuse(cle, jwks, refus=1, vus=vus)
    ids = se_connecter(http, coffre, "urn:uuid:x", obtenir_retour)
    assert ids.client_id == "oaiapp_123" and ids.access_token == "acces-1"
    assert len(etat["urls"]) == 2
    deuxieme = requete(etat["urls"][1])
    assert deuxieme["client_id"] == "oaiapp_123" and "agent_name_hint" not in deuxieme
    assert deuxieme["state"] != requete(etat["urls"][0])["state"]
    echanges = [formulaire(r) for r in vus if str(r.url) == JETON]
    assert [e["code"] for e in echanges] == ["code-1", "code-2"]
    assert echanges[1]["client_id"] == "oaiapp_123"


def test_code_refuse_deux_fois_message_clair_et_identifiant_garde(cle, jwks, coffre, caplog):
    vus = []
    http, obtenir_retour, etat = _serveur_qui_refuse(cle, jwks, refus=5, vus=vus)
    with caplog.at_level("WARNING", logger="moteur"):
        with pytest.raises(ConnexionRefusee) as erreur:
            se_connecter(http, coffre, "urn:uuid:x", obtenir_retour)
    message = str(erreur.value)
    assert "python" not in message and "réglages de l'extension" in message
    assert "invalid_grant" in message and "Invalid authorization code" in message
    assert len(etat["urls"]) == 2
    garde = coffre.lire()
    assert garde.client_id == "oaiapp_123" and not garde.access_token and not garde.refresh_token
    journal = caplog.text
    assert "invalid_grant" in journal and "req-42" in journal and "400" in journal
    assert "code-1" not in journal and "code-2" not in journal


def test_adresse_d_autorisation_entierement_encodee():
    t = preparer_tentative(None)
    url = url_autorisation(t, "urn:uuid:x", None)
    assert "redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2Fauth%2Fcallback" in url


def test_aucun_message_ne_renvoie_a_la_ligne_de_commande():
    racine = Path(__file__).resolve().parent.parent / "moteur"
    for nom in ("erreurs.py", "oauth.py", "chatgpt.py", "service.py", "travaux.py", "serveur.py"):
        assert "python -m moteur" not in (racine / nom).read_text(encoding="utf-8"), nom


def test_jeton_encore_valide_sans_appel(coffre, compte):
    coffre.ecrire(compte)
    appels = []
    http = client(lambda r: appels.append(r) or httpx.Response(500))
    assert jeton_valide(http, coffre) == "ancien-acces"
    assert appels == []


def test_sans_compte_il_faut_se_connecter(coffre):
    with pytest.raises(ReconnexionNecessaire):
        jeton_valide(client(lambda r: httpx.Response(500)), coffre)


def test_renouvellement_remplace_le_jeton(coffre_expire):
    vus = []

    def gerer(r):
        vus.append(formulaire(r))
        return httpx.Response(200, json={"access_token": "acces-2",
                                         "refresh_token": "renouvellement-2",
                                         "expires_in": 3600, "scope": TOUTES})

    assert jeton_valide(client(gerer), coffre_expire) == "acces-2"
    assert vus == [{"grant_type": "refresh_token", "client_id": "oaiapp_123",
                    "refresh_token": "ancien-renouvellement",
                    "resource": "https://api.openai.com/v1"}]
    lu = coffre_expire.lire()
    assert (lu.access_token, lu.refresh_token) == ("acces-2", "renouvellement-2")
    assert lu.expire_le > time.time() + 3000


def test_renouvellement_force(coffre, compte):
    coffre.ecrire(compte)
    http = client(lambda r: httpx.Response(200, json={"access_token": "acces-3",
                                                      "refresh_token": "r3",
                                                      "expires_in": 3600}))
    assert jeton_valide(http, coffre, forcer=True) == "acces-3"


@pytest.mark.parametrize("code", ["invalid_grant", "invalid_refresh_token", "token_expired",
                                  "refresh_token_expired", "refresh_token_invalidated",
                                  "refresh_token_reused"])
def test_renouvellement_impossible(code, coffre_expire):
    appels = []
    http = client(lambda r: appels.append(r) or httpx.Response(400, json={"error": code}))
    for _ in range(2):
        with pytest.raises(ReconnexionNecessaire):
            jeton_valide(http, coffre_expire)
    assert len(appels) == 1                      # pas de boucle
    assert coffre_expire.lire().client_id == "oaiapp_123"
    assert coffre_expire.lire().refresh_token == ""


def test_renouvellement_impossible_code_imbrique(coffre_expire):
    http = client(lambda r: httpx.Response(401, json={"error": {"code": "refresh_token_reused"}}))
    with pytest.raises(ReconnexionNecessaire):
        jeton_valide(http, coffre_expire)


def test_client_invalide(coffre_expire):
    avant = coffre_expire.lire()
    http = client(lambda r: httpx.Response(401, json={"error": "invalid_client"}))
    with pytest.raises(ConnexionRefusee):
        jeton_valide(http, coffre_expire)
    assert coffre_expire.lire() == avant


def test_panne_garde_les_jetons(coffre_expire):
    avant = coffre_expire.lire()
    with pytest.raises(ServiceIndisponible):
        jeton_valide(client(lambda r: httpx.Response(503)), coffre_expire)
    assert coffre_expire.lire() == avant


def test_reseau_coupe_garde_les_jetons(coffre_expire):
    avant = coffre_expire.lire()

    def coupe(r):
        raise httpx.ConnectError("réseau coupé")

    with pytest.raises(ServiceIndisponible):
        jeton_valide(client(coupe), coffre_expire)
    assert coffre_expire.lire() == avant


def test_deconnexion_revoque_et_efface(coffre, compte):
    coffre.ecrire(compte)
    vus = []

    def gerer(r):
        vus.append(r)
        if str(r.url) == CONFIGURATION:
            return httpx.Response(200, json={"revocation_endpoint": REVOCATION})
        return httpx.Response(200)

    assert deconnecter(client(gerer), coffre) is True
    revocation = formulaire(vus[-1])
    assert str(vus[-1].url) == REVOCATION
    assert revocation == {"token": "ancien-renouvellement", "token_type_hint": "refresh_token",
                          "client_id": "oaiapp_123"}
    lu = coffre.lire()
    assert lu.client_id == "oaiapp_123" and lu.refresh_token == ""


def test_deconnexion_non_confirmee(coffre, compte):
    coffre.ecrire(compte)
    revocations = []

    def gerer(r):
        if str(r.url) == CONFIGURATION:
            return httpx.Response(200, json={"revocation_endpoint": REVOCATION})
        revocations.append(r)
        return httpx.Response(503)

    assert deconnecter(client(gerer), coffre, attendre=lambda s: None) is False
    assert len(revocations) == 3
    assert coffre.lire().refresh_token == ""


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_attendre_retour():
    port = _port_libre()
    adresse = f"http://127.0.0.1:{port}/auth/callback?code=c&state=s"

    def visiter():
        try:                                   # une autre page ne termine pas l'attente
            urllib.request.urlopen(f"http://127.0.0.1:{port}/favicon.ico").close()
        except urllib.error.HTTPError:
            pass
        with urllib.request.urlopen(adresse) as reponse:
            assert reponse.status == 200

    def pret():
        threading.Thread(target=visiter, daemon=True).start()

    assert attendre_retour(port, delai_s=5, pret=pret) == adresse


def test_attendre_retour_delai_depasse():
    with pytest.raises(ConnexionRefusee):
        attendre_retour(_port_libre(), delai_s=0.3)


def test_connexion_sans_champ_scope_vaut_droits_demandes(cle, jwks, coffre):
    """RFC 6749 §5.1 : scope peut manquer quand il est identique à la demande."""
    http, obtenir_retour = _serveur_openai(cle, jwks, scope=None)
    ids = se_connecter(http, coffre, "urn:uuid:x", obtenir_retour)
    assert "chatgpt.tokens.use.direct" in ids.portees
    assert jeton_valide(http, coffre) == "acces-1"
