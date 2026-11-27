import json

import pytest

from moteur.protection import deproteger, proteger
from moteur.reglages import MODELES, Reglages, ecrire_reglages, lire_reglages
from moteur.vocabulaire import amorce, mots_douteux, termes_de_base, termes_perso


def test_protection_aller_retour():
    assert deproteger(proteger(b"secret \x0a\x00")) == b"secret \x0a\x00"


def test_reglages_par_defaut(tmp_path):
    assert lire_reglages(tmp_path) == Reglages()
    assert Reglages().modele == "turbo" and Reglages().micro_porte is True
    assert MODELES == ("turbo", "small")


def test_reglages_aller_retour(tmp_path):
    r = Reglages(micro="Micro-cravate USB", micro_porte=False, niveau_reference_db=-22.5,
                 modele="small")
    ecrire_reglages(tmp_path, r)
    assert lire_reglages(tmp_path) == r


def test_reglages_illisibles_ou_invalides_valent_defaut(tmp_path):
    (tmp_path / "reglages.json").write_text("{pas du json", encoding="utf-8")
    assert lire_reglages(tmp_path) == Reglages()
    (tmp_path / "reglages.json").write_text(json.dumps({"modele": "enorme", "micro": 3}),
                                            encoding="utf-8")
    assert lire_reglages(tmp_path) == Reglages()


def test_modele_inconnu_refuse(tmp_path):
    with pytest.raises(ValueError):
        ecrire_reglages(tmp_path, Reglages(modele="enorme"))


def test_vocabulaire_de_base():
    termes = termes_de_base()
    assert len(termes) > 100
    for attendu in ("méloxicam", "otite", "auscultation", "maropitant", "leishmaniose"):
        assert attendu in termes


def test_vocabulaire_perso(tmp_path):
    assert termes_perso(tmp_path) == ()
    (tmp_path / "vocabulaire_perso.txt").write_text("# produits du cabinet\nOtoclean\n\n Vétoquinol \n",
                                                    encoding="utf-8")
    assert termes_perso(tmp_path) == ("Otoclean", "Vétoquinol")


def test_amorce_courte_factures_en_premier():
    texte = amorce(("Nettoyant Otoclean 45,00 €", "Consultation"), ("Produit maison",),
                   termes_de_base())
    assert len(texte) <= 600
    assert texte.startswith("Consultation vétérinaire.")
    assert texte.index("Otoclean") < texte.index("Produit maison") < texte.index("méloxicam")
    assert "45,00" not in texte


def test_mot_douteux_propose_sans_remplacer():
    texte = "Je donne du méloxicame et du maropitan, otites, auscultation normale"
    douteux = mots_douteux(texte, termes_de_base())
    assert ("méloxicame", "méloxicam") in douteux
    assert ("maropitan", "maropitant") in douteux
    assert all(m not in {"otites", "auscultation", "normale"} for m, _ in douteux)
