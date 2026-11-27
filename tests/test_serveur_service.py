import re
import threading

import httpx
import pytest

from moteur.erreurs import ErreurMoteur
from moteur.serveur import ID_EXTENSION, creer_serveur
from moteur.service import MoteurReel

ORIGINE = f"chrome-extension://{ID_EXTENSION}"


class FauxMoteur:
    def __init__(self):
        self.appels = []

    def etat(self):
        return {"version": "test"}

    def micros(self):
        return [{"nom": "Micro-cravate USB"}]

    def choisir_micro(self, nom, porte):
        self.appels.append(("micro", nom, porte))
        return {"ok": True}

    def essai_micro(self):
        return {"niveau_db": -20.0}

    def choisir_modele(self, nom):
        return {"ok": True}

    def connexion(self):
        return {"ok": True}

    def deconnexion(self):
        return {"ok": True}

    def demarrer(self, corps):
        self.appels.append(("demarrer", corps))
        if corps.get("cle") == "erreur":
            raise ErreurMoteur("Connectez d'abord ChatGPT.")
        if corps.get("cle") == "panne":
            raise RuntimeError("secret interne")
        return {"id": "0" * 32}

    def terminer(self, ident):
        return {"ok": True}

    def consultation(self, ident):
        return {"id": ident, "etat": "pret"} if ident == "1" * 32 else None

    def consultations(self, cle):
        return [{"id": "1" * 32, "cle": cle}]

    def effacer(self, ident):
        self.appels.append(("effacer", ident))
        return {"ok": True}

    def rempli(self, ident):
        self.appels.append(("rempli", ident))
        return {"ok": True}


@pytest.fixture
def serveur():
    moteur = FauxMoteur()
    s = creer_serveur(moteur, port=0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_address[1]
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}",
                          headers={"Origin": ORIGINE}, timeout=5)
    yield client, moteur, port
    s.shutdown()
    s.server_close()


def test_etat_et_entetes(serveur):
    client, _, _ = serveur
    r = client.get("/etat")
    assert r.status_code == 200 and r.json() == {"version": "test"}
    assert r.headers["access-control-allow-origin"] == ORIGINE
    assert r.headers["cache-control"] == "no-store"


def test_origine_refusee(serveur):
    client, _, _ = serveur
    for origine in (None, "https://site-malveillant.example", "chrome-extension://autre"):
        entetes = {"Origin": origine} if origine else {}
        r = httpx.get(str(client.base_url) + "/etat", headers=entetes)
        assert r.status_code == 403 and "refus" in r.json()["erreur"]


def test_lecture_sans_origine_avec_le_jeton(serveur):
    # Le vrai Chrome n'envoie pas « Origin » sur les GET d'une extension qui a la permission
    # de l'adresse : l'extension se fait d'abord donner un jeton par un POST (toujours avec Origin).
    client, _, _ = serveur
    base = str(client.base_url)
    r = httpx.get(base + "/etat")
    assert r.status_code == 403 and r.json()["code"] == "jeton"
    jeton = client.post("/jeton").json()["jeton"]
    assert re.fullmatch(r"[0-9a-f]{64}", jeton)
    r = httpx.get(base + "/micros", headers={"X-Assistant-Jeton": jeton})
    assert r.status_code == 200 and r.json() == [{"nom": "Micro-cravate USB"}]
    r = httpx.get(base + "/etat", headers={"X-Assistant-Jeton": "0" * 64})
    assert r.status_code == 403 and r.json()["code"] == "jeton"


def test_jeton_jamais_donne_hors_extension(serveur):
    client, _, _ = serveur
    base = str(client.base_url)
    for origine in (None, "https://site-malveillant.example", "chrome-extension://autre"):
        entetes = {"Origin": origine} if origine else {}
        r = httpx.post(base + "/jeton", headers=entetes)
        assert r.status_code == 403 and "jeton" not in r.json()


def test_envoi_sans_origine_refuse_meme_avec_le_jeton(serveur):
    client, moteur, _ = serveur
    jeton = client.post("/jeton").json()["jeton"]
    n = len(moteur.appels)
    r = httpx.post(str(client.base_url) + f"/consultations/{'1' * 32}/effacer",
                   headers={"X-Assistant-Jeton": jeton})
    assert r.status_code == 403 and len(moteur.appels) == n


def test_autre_extension_message_clair(serveur):
    client, _, _ = serveur
    r = httpx.get(str(client.base_url) + "/etat", headers={"Origin": "chrome-extension://abcdefgh"})
    assert r.status_code == 403 and "dossier" in r.json()["erreur"]


def test_preflight_accepte_l_entete_du_jeton(serveur):
    client, _, _ = serveur
    r = client.options("/etat", headers={"Access-Control-Request-Method": "GET",
                                         "Access-Control-Request-Headers": "x-assistant-jeton"})
    assert r.status_code == 204 and "X-Assistant-Jeton" in r.headers["access-control-allow-headers"]


def test_hote_refuse(serveur):
    client, _, port = serveur
    r = client.get("/etat", headers={"Host": f"site.example:{port}"})
    assert r.status_code == 403


def test_preflight(serveur):
    client, _, _ = serveur
    r = client.options("/consultations", headers={"Access-Control-Request-Method": "POST"})
    assert r.status_code == 204
    assert "POST" in r.headers["access-control-allow-methods"]


def test_demarrer_et_erreurs(serveur):
    client, moteur, _ = serveur
    corps = {"fiche": {"espece": "chien"}, "cle": "a" * 64}
    assert client.post("/consultations", json=corps).json() == {"id": "0" * 32}
    assert moteur.appels[-1] == ("demarrer", corps)
    r = client.post("/consultations", json={"cle": "erreur"})
    assert r.status_code == 400 and r.json()["erreur"] == "Connectez d'abord ChatGPT."
    r = client.post("/consultations", json={"cle": "panne"})
    assert r.status_code == 500 and "secret" not in r.text
    r = client.post("/consultations", content=b"{pas du json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_routes(serveur):
    client, moteur, _ = serveur
    assert client.get("/micros").json() == [{"nom": "Micro-cravate USB"}]
    client.post("/micro", json={"nom": "Micro-cravate USB", "porte": False})
    assert moteur.appels[-1] == ("micro", "Micro-cravate USB", False)
    assert client.get(f"/consultations/{'1' * 32}").json()["etat"] == "pret"
    assert client.get(f"/consultations/{'2' * 32}").status_code == 404
    assert client.get("/consultations", params={"cle": "k"}).json() == [{"id": "1" * 32, "cle": "k"}]
    client.post(f"/consultations/{'1' * 32}/effacer")
    assert moteur.appels[-1] == ("effacer", "1" * 32)
    assert client.get("/inconnu").status_code == 404


# --- moteur réel, avec de faux micros et une fausse transcription ---------------------------

class FauxBackend:
    def peripheriques(self):
        return [{"index": 0, "nom": "Micro-cravate USB", "entrees": 1, "api": "MME", "frequence": 48000.0},
                {"index": 1, "nom": "Réseau de microphones (Realtek(", "entrees": 2, "api": "MME",
                 "frequence": 48000.0},
                {"index": 2, "nom": "Réseau de microphones (Realtek(R) Audio)", "entrees": 2,
                 "api": "Windows WASAPI", "frequence": 48000.0}]

    def defaut_entree(self):
        return 1

    def rafraichir(self):
        pass

    def ouvrir(self, peripherique, frequence, rappel):
        class Flux:
            def start(self):
                pass

            def stop(self):
                pass

            def close(self):
                pass

        return Flux()


def moteur_reel(tmp_path):
    return MoteurReel(tmp_path, backend=FauxBackend(),
                      transcripteur=lambda modele, dossier: None, demarrer_fils=False)


def test_moteur_reel_etat_initial(tmp_path):
    e = moteur_reel(tmp_path).etat()
    assert e["connexion"]["etat"] == "deconnecte"
    assert e["micro"] == {"nom": "", "porte": True, "reference_db": None}
    assert e["modele"]["nom"] == "turbo" and e["ecoute"] is False


def test_moteur_reel_choix_du_micro(tmp_path):
    m = moteur_reel(tmp_path)
    assert m.micros() == [
        {"nom": "Micro-cravate USB", "defaut": False, "alias": []},
        {"nom": "Réseau de microphones (Realtek(R) Audio)", "defaut": True,
         "alias": ["Réseau de microphones (Realtek("]}]
    with pytest.raises(ErreurMoteur, match="introuvable"):
        m.choisir_micro("Autre micro", True)
    m.choisir_micro("Micro-cravate USB", False)
    assert m.etat()["micro"]["nom"] == "Micro-cravate USB" and m.etat()["micro"]["porte"] is False


def test_micro_integre_choisi_sous_son_ancien_nom_coupe(tmp_path):
    m = moteur_reel(tmp_path)
    m.choisir_micro("Réseau de microphones (Realtek(", True)
    assert m.etat()["micro"]["nom"] == "Réseau de microphones (Realtek(R) Audio)"


def test_moteur_reel_refuse_de_demarrer_sans_chatgpt_ni_micro(tmp_path):
    m = moteur_reel(tmp_path)
    with pytest.raises(ErreurMoteur, match="ChatGPT"):
        m.demarrer({"fiche": {"espece": "chien"}, "cle": "a" * 64})


def test_moteur_reel_corps_invalide(tmp_path, compte):
    from moteur.coffre import Coffre
    Coffre(tmp_path).ecrire(compte)
    m = moteur_reel(tmp_path)
    m.choisir_micro("Micro-cravate USB", True)
    with pytest.raises(ErreurMoteur, match="espece"):
        m.demarrer({"fiche": {}, "cle": "a" * 64})
    with pytest.raises(ErreurMoteur, match="clé"):
        m.demarrer({"fiche": {"espece": "chien"}, "cle": "pas-une-cle"})


def test_moteur_reel_choix_du_modele(tmp_path):
    m = moteur_reel(tmp_path)
    m.choisir_modele("small")
    assert m.etat()["modele"]["nom"] == "small"
    with pytest.raises(ErreurMoteur):
        m.choisir_modele("enorme")


def test_gardien_relance_puis_s_arrete_si_deja_lance():
    from moteur.service import lancer_gardien
    codes, pauses = [1, -9, 3], []
    assert lancer_gardien(appeler=lambda cmd, **o: codes.pop(0), dormir=pauses.append) == 0
    assert pauses == [5.0, 10.0] and codes == []


def test_verifier_ecrit_le_resultat(tmp_path):
    from moteur.service import verifier
    code = verifier(tmp_path / "v.txt")
    texte = (tmp_path / "v.txt").read_text(encoding="utf-8")
    assert texte.startswith("Assistant CR Veto 0.2.2") and "faster_whisper" in texte
    assert code == (1 if "ERREUR" in texte else 0)


def test_cli_connait_les_commandes_du_service():
    from moteur.cli import _analyseur
    for commande in ("service", "gardien", "verifier"):
        assert _analyseur().parse_args([commande]).action


def test_verifier_peut_essayer_une_vraie_transcription(tmp_path, monkeypatch):
    import moteur.service as service
    essais = []

    class FauxWhisper:
        def __init__(self, modele, dossier):
            essais.append(modele)

        def transcrire(self, audio, amorce):
            essais.append(len(audio))
            return []

    monkeypatch.setattr(service, "TranscripteurWhisper", FauxWhisper)
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path))
    service.verifier(tmp_path / "v.txt", transcription=True)
    assert essais == ["tiny", 32000]
    assert "transcription ok" in (tmp_path / "v.txt").read_text(encoding="utf-8")


def test_messages_sans_ligne_de_commande():
    from moteur.erreurs import ConnexionRefusee, ReconnexionNecessaire
    for erreur in (ReconnexionNecessaire(), ConnexionRefusee()):
        assert "réglages de l'extension" in str(erreur)


def test_route_rempli(serveur):
    client, moteur, _ = serveur
    client.post(f"/consultations/{'1' * 32}/rempli")
    assert moteur.appels[-1] == ("rempli", "1" * 32)


def test_moteur_deja_lance_reconnu(serveur):
    from moteur.service import moteur_deja_lance
    import socket
    _, _, port = serveur
    assert moteur_deja_lance(port) is True
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        assert moteur_deja_lance(s.getsockname()[1]) is False


def test_verifier_echoue_sans_vocabulaire(tmp_path, monkeypatch):
    import moteur.service as service
    monkeypatch.setattr(service, "termes_de_base", lambda: ())
    assert service.verifier(tmp_path / "v.txt") == 1
    assert "vocabulaire ERREUR" in (tmp_path / "v.txt").read_text(encoding="utf-8")
