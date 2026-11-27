from pathlib import Path

import pytest

from moteur.anonymat import anonymiser
from moteur.consignes import entree
from moteur.consultation import Locuteur, charger

EXEMPLES = Path(__file__).resolve().parent.parent / "exemples"
FICHIERS = sorted(EXEMPLES.glob("*.json"))


def test_trois_exemples():
    assert [f.name for f in FICHIERS] == ["01_otite.json", "02_vaccin.json", "03_pieges.json"]


@pytest.mark.parametrize("fichier", FICHIERS, ids=lambda f: f.name)
def test_exemples_se_chargent(fichier):
    c = charger(fichier)
    assert any(s.locuteur is Locuteur.VETO for s in c.segments)


@pytest.mark.parametrize("fichier", FICHIERS, ids=lambda f: f.name)
def test_aucun_nom_des_exemples_envoye(fichier):
    c = charger(fichier)
    texte = entree(anonymiser(c)[0])
    for categorie in (c.noms.animal, c.noms.proprietaire, c.noms.veterinaire):
        for nom in categorie:
            for partie in nom.replace("-", " ").split():
                if len(partie) >= 3 and partie.lower() not in {"rose"}:
                    assert partie.lower() not in texte.lower(), (fichier.name, partie)


def test_pieges_presents():
    c = charger(EXEMPLES / "03_pieges.json")
    locuteurs = {s.locuteur for s in c.segments}
    assert locuteurs == {Locuteur.VETO, Locuteur.AUTRE, Locuteur.INCERTAIN}
    assert c.fiche.dernier_poids
    assert "Rose" in c.noms.animal
