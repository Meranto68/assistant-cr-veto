import pytest

from moteur.anonymat import anonymiser
from moteur.consultation import NomsPrives
from outils import consultation, textes


def test_noms_retires_partout():
    c = consultation(["MAELYS se gratte, dit madame Exemple"], animal=("Maëlys",),
                     proprietaire=("Exemple Camille",), factures=("Bilan Maelys 45,00 €",))
    propre, _ = anonymiser(c)
    tout = textes(propre).lower()
    for interdit in ("maelys", "maëlys", "exemple", "camille", "45,00"):
        assert interdit not in tout
    assert propre.noms == NomsPrives()


def test_nom_complet_et_parties():
    propre, _ = anonymiser(consultation(
        ["Camille Exemple est là. Exemple-Camille ? camille !"], proprietaire=("Exemple Camille",)))
    assert propre.segments[0].texte == (
        "[propriétaire] [propriétaire] est là. [propriétaire]-[propriétaire] ? [propriétaire] !")


def test_nom_du_veterinaire_et_champs_de_la_fiche():
    c = consultation(["Le docteur Dupontel examine"], veterinaire=("Dr Dupontel",),
                     animal=("Filou",), antecedents="Filou allergique", race="Filou ?")
    propre, _ = anonymiser(c)
    assert propre.segments[0].texte == "Le docteur [vétérinaire] examine"
    assert propre.fiche.antecedents == "[animal] allergique"
    assert propre.fiche.race == "[animal] ?"


def test_ne_coupe_pas_les_mots():
    propre, _ = anonymiser(consultation(
        ["symptômes depuis qu'il est tombé, Tom boite"], animal=("Tom",)))
    assert propre.segments[0].texte == "symptômes depuis qu'il est tombé, [animal] boite"


def test_nom_apres_apostrophe():
    propre, _ = anonymiser(consultation(["le chien d'Élodie"], proprietaire=("Elodie",)))
    assert propre.segments[0].texte == "le chien d'[propriétaire]"


def test_nom_qui_est_un_mot_courant():
    propre, avertissements = anonymiser(consultation(
        ["muqueuses roses. Rose va bien, gencive rose"], animal=("Rose",)))
    assert propre.segments[0].texte == "muqueuses roses. [animal] va bien, gencive rose"
    assert "Rose" in avertissements[0]
    assert avertissements[0] == "« Rose » est aussi un mot courant : vérifier le texte"


def test_un_seul_avertissement_par_nom():
    _, avertissements = anonymiser(consultation(["Noisette, noisette"], animal=("Noisette",)))
    assert len(avertissements) == 1


def test_sans_nom_commun_pas_d_avertissement():
    _, avertissements = anonymiser(consultation(["Filou"], animal=("Filou",)))
    assert avertissements == ()


def test_numeros_retires():
    propre, _ = anonymiser(consultation(
        ["puce 000 000 000 000 000, téléphone 06 00 00 00 00, T 38,6 FC 110"]))
    assert propre.segments[0].texte == "puce [numéro], téléphone [numéro], T 38,6 FC 110"


def test_autres_formes_de_numeros():
    propre, _ = anonymiser(consultation(
        ["puce 250269999999999, appeler le +33 6 00 00 00 00 ou le 03.89.00.00.00"]))
    assert propre.segments[0].texte == "puce [numéro], appeler le [numéro] ou le [numéro]"


def test_les_chiffres_cliniques_restent():
    texte = "Poids 12,4 kg, 0,5 ml deux fois par jour, souffle 2/6, FC 110, T 38,6"
    propre, _ = anonymiser(consultation([texte]))
    assert propre.segments[0].texte == texte


def test_montants_retires_des_factures():
    propre, _ = anonymiser(consultation(factures=(
        "Consultation 45,00 €", "Vaccin 62 EUR", "Pipette 12,50", "Comprimés 2,5 mg 10,20 euros")))
    assert propre.fiche.lignes_facture == ("Consultation", "Vaccin", "Pipette", "Comprimés 2,5 mg")


def test_consultation_d_origine_intacte():
    c = consultation(["Filou"], animal=("Filou",))
    anonymiser(c)
    assert c.segments[0].texte == "Filou" and c.noms.animal == ("Filou",)


def test_particules_des_noms_jamais_retirees():
    propre, _ = anonymiser(consultation(["Je donne des gouttes et les comprimés de Bois"],
                                        proprietaire=("Martin des Bois", "Les Ormes")))
    assert propre.segments[0].texte == "Je donne des gouttes et les comprimés de [propriétaire]"


@pytest.mark.parametrize("nom, phrase", [
    ("Chocolat", "A-t-il mangé du chocolat ? Le chocolat est toxique."),
    ("Gris", "pelage gris, robe grise"),
    ("Petit", "un petit nodule"),
    ("Marron", "selles marron"),
])
def test_nom_qui_est_un_mot_courant_garde_le_mot(nom, phrase):
    propre, avertissements = anonymiser(consultation([phrase], animal=(nom,)))
    assert propre.segments[0].texte == phrase
    assert any(nom in a for a in avertissements)


def test_nom_retire_en_minuscule_signale():
    propre, avertissements = anonymiser(consultation(["il a mangé un biscuit"],
                                                     animal=("Biscuit",)))
    assert propre.segments[0].texte == "il a mangé un [animal]"
    assert avertissements == ("« biscuit » retiré comme nom : vérifier le texte",)
