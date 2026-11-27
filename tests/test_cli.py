import json
from pathlib import Path

import pytest

from moteur import cli
from moteur.chatgpt import Modele
from moteur.compte_rendu import CompteRendu, Doute
from moteur.consultation import Consultation, Fiche, Locuteur, Segment

OTITE = str(Path(__file__).resolve().parent.parent / "exemples" / "01_otite.json")

REPONSE = json.dumps({
    "anamnese": "Se gratte l'oreille gauche depuis 5 jours\n(rapporté par le propriétaire)",
    "clinique": "Poids 12,4 kg, T 38,6 °C, FC 110\n\nOtite externe gauche",
    "doutes": [{"champ": "clinique", "extrait": "Poids 12,4 kg, T 38,6 °C, FC 110",
                "raison": "Poids ou dose : à vérifier"}],
})


@pytest.fixture
def faux_chatgpt(monkeypatch, tmp_path):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path / "donnees"))
    envois = []

    def demander(http, jeton, modele, instructions, messages):
        envois.append({"modele": modele, "instructions": instructions, "messages": messages})
        return REPONSE

    monkeypatch.setattr(cli, "demander", demander)
    monkeypatch.setattr(cli, "lister_modeles", lambda http, jeton: [Modele("gpt-test", "Test")])
    return envois


def test_rediger_affiche_champs_et_doutes(faux_chatgpt, capsys):
    assert cli.main(["rediger", OTITE]) == 0
    sortie = capsys.readouterr().out
    for attendu in ("ANAMNÈSE (", "CLINIQUE (", "À VÉRIFIER (", "Rédigé en"):
        assert attendu in sortie
    assert "Otite externe gauche" in sortie
    assert faux_chatgpt[0]["modele"] == "gpt-test"


def test_rediger_avec_un_modele_choisi(faux_chatgpt):
    assert cli.main(["rediger", OTITE, "--modele", "gpt-autre"]) == 0
    assert faux_chatgpt[0]["modele"] == "gpt-autre"


def test_rediger_n_envoie_aucun_nom(faux_chatgpt):
    cli.main(["rediger", OTITE])
    envoye = json.dumps(faux_chatgpt, ensure_ascii=False)
    assert "Filou" not in envoye and "Camille" not in envoye


def test_rien_ecrit_sur_le_disque(faux_chatgpt, tmp_path, monkeypatch):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path))
    assert cli.main(["rediger", OTITE]) == 0
    for f in tmp_path.rglob("*"):
        assert f.is_dir() or b"otite" not in f.read_bytes().lower()


def test_rediger_fichier_absent(faux_chatgpt, capsys):
    assert cli.main(["rediger", "absent.json"]) == 1
    assert "introuvable" in capsys.readouterr().err


def test_afficher():
    c = Consultation(fiche=Fiche(espece="chien"),
                     segments=(Segment(Locuteur.VETO, "poids quinze kilos"),),
                     place_anamnese=2000)
    cr = CompteRendu("Vient pour un contrôle", "Poids 15 kg",
                     (Doute("clinique", "Poids 15 kg", "Poids ou dose : à vérifier"),
                      Doute("general", "", "« Rose » est aussi un mot courant : vérifier le texte")))
    assert cli.afficher(cr, c, 12.34) == (
        "ANAMNÈSE (22/2000)\n"
        "Vient pour un contrôle\n"
        "\n"
        "CLINIQUE (11/3000)\n"
        "Poids 15 kg\n"
        "\n"
        "À VÉRIFIER (2)\n"
        "- [clinique] Poids ou dose : à vérifier : Poids 15 kg\n"
        "- [général] « Rose » est aussi un mot courant : vérifier le texte\n"
        "\n"
        "Relisez tout le compte rendu avant de valider.\n"
        "Rédigé en 12,3 s")


def test_afficher_sans_doute():
    c = Consultation(fiche=Fiche(espece="chien"), segments=(Segment(Locuteur.VETO, "FC cent dix"),))
    sortie = cli.afficher(CompteRendu("", "FC 110"), c, 1.0)
    assert "À VÉRIFIER (0)\nAucun passage signalé." in sortie
