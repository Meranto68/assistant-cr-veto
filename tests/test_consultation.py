import json

import pytest

from moteur.consultation import (Consultation, Fiche, Locuteur, NomsPrives, Segment, charger)

EXEMPLE = {
    "fiche": {"espece": "chien", "race": "croisé", "sexe": "mâle", "sterilisation": "castré",
              "age": "4 ans", "dernier_poids": "12,1 kg le 03/05/2026",
              "antecedents": "aucun", "informations_visite": "consultation",
              "lignes_facture": ["Consultation", "Nettoyant auriculaire"]},
    "segments": [{"locuteur": "AUTRE", "texte": "Il se gratte."},
                 {"locuteur": "VETO", "texte": "Température 38,6."},
                 {"locuteur": "INCERTAIN", "texte": "Douze kilos."}],
    "noms": {"animal": ["Filou"], "proprietaire": ["Exemple"], "veterinaire": []},
    "place_anamnese": 2500,
}


def _ecrire(tmp_path, contenu):
    chemin = tmp_path / "c.json"
    chemin.write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
    return chemin


def test_charger_une_consultation(tmp_path):
    c = charger(_ecrire(tmp_path, EXEMPLE))
    assert isinstance(c, Consultation)
    assert c.fiche == Fiche(espece="chien", race="croisé", sexe="mâle", sterilisation="castré",
                            age="4 ans", dernier_poids="12,1 kg le 03/05/2026",
                            antecedents="aucun", informations_visite="consultation",
                            lignes_facture=("Consultation", "Nettoyant auriculaire"))
    assert c.segments == (Segment(Locuteur.AUTRE, "Il se gratte."),
                          Segment(Locuteur.VETO, "Température 38,6."),
                          Segment(Locuteur.INCERTAIN, "Douze kilos."))
    assert c.noms == NomsPrives(animal=("Filou",), proprietaire=("Exemple",))
    assert (c.place_anamnese, c.place_clinique) == (2500, 3000)


def test_charger_refuse_un_locuteur_inconnu(tmp_path):
    contenu = dict(EXEMPLE, segments=[{"locuteur": "PROPRIO", "texte": "bonjour"}])
    with pytest.raises(ValueError, match="PROPRIO"):
        charger(_ecrire(tmp_path, contenu))


@pytest.mark.parametrize("contenu, extrait", [
    ({"segments": []}, "fiche"),
    ({"fiche": {"race": "croisé"}, "segments": []}, "espece"),
    (dict(EXEMPLE, place_clinique=3001), "place_clinique"),
    (dict(EXEMPLE, place_anamnese=-1), "place_anamnese"),
    (dict(EXEMPLE, segments="texte"), "segments"),
    (dict(EXEMPLE, segments=[{"locuteur": "VETO"}]), "texte"),
    (dict(EXEMPLE, inconnu=1), "inconnu"),
])
def test_charger_refuse_un_fichier_mal_forme(tmp_path, contenu, extrait):
    with pytest.raises(ValueError, match=extrait):
        charger(_ecrire(tmp_path, contenu))


def test_charger_fichier_absent_ou_illisible(tmp_path):
    with pytest.raises(ValueError, match="introuvable"):
        charger(tmp_path / "absent.json")
    (tmp_path / "x.json").write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON"):
        charger(tmp_path / "x.json")
