import json

import httpx
import pytest

from moteur import cli
from moteur.chatgpt import Modele, demander, lister_modeles
from moteur.erreurs import (AbonnementNonActive, ConnexionRefusee, QuotaAtteint, ReponseInvalide,
                            ServiceIndisponible)
from outils import client, flux

RESPONSES = "https://api.openai.com/v1/responses"


def jeton(forcer=False):
    return "t"


def test_corps_exact_et_texte():
    vus = []

    def gerer(r):
        vus.append(json.loads(r.content))
        assert str(r.url) == RESPONSES and r.method == "POST"
        assert r.headers["authorization"] == "Bearer t"
        return flux({"type": "response.output_text.delta", "delta": "Bon"},
                    {"type": "response.output_text.delta", "delta": "jour"},
                    {"type": "response.completed"})

    messages = [{"role": "user", "content": "Q"}]
    assert demander(client(gerer), jeton, "m", "I", messages) == "Bonjour"
    assert vus == [{"model": "m", "instructions": "I", "input": messages,
                    "store": False, "stream": True}]


def test_texte_lu_dans_la_reponse_finale_sans_morceaux():
    fin = {"type": "response.completed", "response": {"output": [
        {"type": "message", "content": [{"type": "output_text", "text": "Salut"}]}]}}
    assert demander(client(lambda r: flux(fin)), jeton, "m", "I", []) == "Salut"


def test_flux_coupe_n_est_pas_un_succes():
    http = client(lambda r: flux({"type": "response.output_text.delta", "delta": "Bon"}))
    with pytest.raises(ReponseInvalide):
        demander(http, jeton, "m", "I", [])


def test_reponse_incomplete_n_est_pas_un_succes():
    http = client(lambda r: flux({"type": "response.output_text.delta", "delta": "Bon"},
                                 {"type": "response.incomplete"}))
    with pytest.raises(ReponseInvalide):
        demander(http, jeton, "m", "I", [])


def test_quota_pendant_le_flux():
    http = client(lambda r: flux(
        {"type": "response.output_text.delta", "delta": "Bon"},
        {"type": "response.failed", "response": {"error":
            {"code": "subscription_sharing_usage_limit_exceeded"}}}))
    with pytest.raises(QuotaAtteint):
        demander(http, jeton, "m", "I", [])


def test_quota_429_sans_nouvel_essai():
    appels = []
    http = client(lambda r: appels.append(r) or httpx.Response(
        429, json={"error": {"code": "subscription_sharing_usage_limit_exceeded"}}))
    with pytest.raises(QuotaAtteint) as e:
        demander(http, jeton, "m", "I", [], lambda s: None)
    assert len(appels) == 1
    assert "Utilisation" in str(e.value)


def test_503_trois_attentes():
    attentes = []
    with pytest.raises(ServiceIndisponible):
        demander(client(lambda r: httpx.Response(503)), jeton, "m", "I", [], attentes.append)
    assert attentes == [2, 5, 15]


def test_503_puis_reussite():
    reponses = [httpx.Response(503), flux({"type": "response.output_text.delta", "delta": "ok"},
                                          {"type": "response.completed"})]
    attentes = []
    assert demander(client(lambda r: reponses.pop(0)), jeton, "m", "I", [], attentes.append) == "ok"
    assert attentes == [2]


def test_reseau_coupe_trois_attentes():
    def coupe(r):
        raise httpx.ConnectError("réseau coupé")

    attentes = []
    with pytest.raises(ServiceIndisponible):
        demander(client(coupe), jeton, "m", "I", [], attentes.append)
    assert attentes == [2, 5, 15]


def test_usage_indisponible_pendant_le_flux_reessaie():
    attentes = []
    echec = {"type": "response.failed",
             "response": {"error": {"code": "subscription_sharing_usage_unavailable"}}}
    with pytest.raises(ServiceIndisponible):
        demander(client(lambda r: flux(echec)), jeton, "m", "I", [], attentes.append)
    assert attentes == [2, 5, 15]


def test_401_renouvelle_une_fois():
    forces = []

    def jeton_note(forcer=False):
        forces.append(forcer)
        return "t"

    appels = []
    http = client(lambda r: appels.append(r) or httpx.Response(401, json={"detail": "refusé"}))
    with pytest.raises(ConnexionRefusee):
        demander(http, jeton_note, "m", "I", [])
    assert forces == [False, True]
    assert len(appels) == 2


def test_401_puis_reussite():
    reponses = [httpx.Response(401), flux({"type": "response.output_text.delta", "delta": "ok"},
                                          {"type": "response.completed"})]
    assert demander(client(lambda r: reponses.pop(0)), jeton, "m", "I", []) == "ok"


def test_abonnement_non_eligible():
    http = client(lambda r: httpx.Response(
        403, json={"error": {"code": "subscription_sharing_user_not_eligible"}}))
    with pytest.raises(AbonnementNonActive):
        demander(http, jeton, "m", "I", [])


def test_autre_erreur_avec_statut_code_et_identifiant():
    http = client(lambda r: httpx.Response(
        400, headers={"x-request-id": "req_42"},
        json={"error": {"code": "subscription_sharing_unsupported_capability",
                        "param": "temperature"}}))
    with pytest.raises(ConnexionRefusee) as e:
        demander(http, jeton, "m", "I", [])
    for attendu in ("400", "subscription_sharing_unsupported_capability", "req_42"):
        assert attendu in str(e.value)


def test_liste_les_modeles_visibles():
    corps = {"models": [
        {"slug": "gpt-a", "display_name": "GPT A", "visibility": "list"},
        {"slug": "gpt-cache", "display_name": "Caché", "visibility": "hide"},
        {"slug": "gpt-b", "display_name": "GPT B", "visibility": "list"},
    ]}

    def gerer(r):
        assert str(r.url) == "https://api.openai.com/v1/models" and r.method == "GET"
        assert r.headers["authorization"] == "Bearer t"
        return httpx.Response(200, json=corps)

    assert lister_modeles(client(gerer), jeton) == [Modele("gpt-a", "GPT A"),
                                                     Modele("gpt-b", "GPT B")]


def test_cli_erreur_en_francais(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path))

    def quota(*args, **kwargs):
        raise QuotaAtteint()

    monkeypatch.setattr(cli, "demander", quota)
    assert cli.main(["bonjour", "--modele", "m"]) == 1
    assert "Quota" in capsys.readouterr().err


def test_cli_bonjour(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path))
    vus = {}

    def faux_demander(http, jeton, modele, instructions, messages):
        vus.update(modele=modele, instructions=instructions, messages=messages)
        return "Bonjour !"

    monkeypatch.setattr(cli, "demander", faux_demander)
    monkeypatch.setattr(cli, "lister_modeles", lambda http, jeton: [Modele("gpt-a", "GPT A")])
    assert cli.main(["bonjour"]) == 0
    assert "Bonjour !" in capsys.readouterr().out
    assert vus == {"modele": "gpt-a", "instructions": "Réponds en français, en une phrase.",
                   "messages": [{"role": "user", "content": "Dis bonjour."}]}
