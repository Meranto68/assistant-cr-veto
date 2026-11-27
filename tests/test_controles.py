import pytest

from moteur.compte_rendu import CompteRendu, Doute
from moteur.consultation import Consultation, Fiche, Locuteur, Segment
from moteur.controles import controler, nombres


def consultation(veto="", autre="", incertain="", dernier_poids=""):
    segments = [Segment(l, t) for l, t in ((Locuteur.AUTRE, autre), (Locuteur.VETO, veto),
                                           (Locuteur.INCERTAIN, incertain)) if t]
    return Consultation(fiche=Fiche(espece="chien", dernier_poids=dernier_poids),
                        segments=tuple(segments))


def raisons(clinique, c, anamnese=""):
    return {d.raison for d in controler(CompteRendu(anamnese, clinique), c)}


@pytest.mark.parametrize("dit, attendu", [
    ("trente-huit virgule six", "38.6"), ("trente-huit six", "38.6"),
    ("douze virgule quatre kilos", "12.4"), ("une fois par jour", "1"),
    ("fréquence cardiaque cent dix", "110"), ("T 38,60", "38.6"),
    ("souffle deux sur six", "2")])
def test_nombres(dit, attendu):
    assert attendu in nombres(dit)


def test_nombres_sans_zero_inutile():
    assert nombres("007 et 0,50 et 0") == {"7", "0.5", "0"}


def test_poids_du_proprietaire_signale():
    c = consultation(veto="je l'examine", autre="il fait 15 kilos je crois")
    assert "Chiffre dit par une autre personne" in raisons("Poids 15 kg", c)


def test_poids_repris_de_la_fiche_signale():
    c = consultation(veto="je l'examine", dernier_poids="12,1 kg le 03/05/2026")
    assert "Chiffre introuvable dans l'enregistrement" in raisons("Poids 12,1 kg", c)


def test_chiffres_du_veterinaire_acceptes():
    c = consultation(veto="température trente-huit virgule six, note d'état corporel cinq")
    assert raisons("T 38,6 °C\nNEC 5/9", c) == set()


def test_dose_toujours_signalee():
    c = consultation(veto="un demi comprimé, 20 mg")
    assert "Poids ou dose : à vérifier" in raisons("20 mg matin et soir", c)


@pytest.mark.parametrize("ligne", ["12,4 kg", "2 comprimés", "0,5 ml", "3 gouttes", "1 pipette",
                                   "1 sachet", "50 µg", "1000 UI", "5 g", "deux comprimés"])
def test_unites_de_poids_et_de_dose(ligne):
    c = consultation(veto="12,4 deux 2 0,5 3 1 50 1000 5")
    assert "Poids ou dose : à vérifier" in raisons(ligne, c)


def test_pas_de_dose_sans_unite():
    c = consultation(veto="fréquence cardiaque cent dix, oreille gauche")
    assert raisons("FC 110\nOreille gauche", c) == set()


def test_chiffre_voix_incertaine():
    c = consultation(veto="je pèse", incertain="trente-neuf deux")
    assert raisons("T 39,2 °C", c) == {"Chiffre dit par une voix incertaine"}


def test_chiffre_du_veterinaire_l_emporte_sur_l_incertain():
    c = consultation(veto="trente-neuf deux", incertain="trente-neuf deux")
    assert raisons("T 39,2 °C", c) == set()


def test_chiffre_introuvable_dans_l_anamnese():
    c = consultation(veto="examen", autre="depuis cinq jours")
    assert raisons("", c, anamnese="Se gratte depuis 8 jours") == {
        "Chiffre introuvable dans l'enregistrement"}


def test_chiffre_du_proprietaire_accepte_dans_l_anamnese():
    c = consultation(veto="examen", autre="depuis cinq jours")
    assert raisons("", c, anamnese="Se gratte depuis 5 jours") == set()


def test_denominateur_d_echelle_non_controle():
    c = consultation(veto="souffle deux, note cinq, douleur un, échelle trois")
    assert raisons("Souffle 2/6\nNEC 5/9\nDouleur 1/10\nGrade 3/4 et 3/5", c) == set()


def test_aucune_parole_du_veterinaire():
    doutes = controler(CompteRendu("a", "b"), consultation(autre="bonjour"))
    assert Doute("general", "", "Aucune parole identifiée comme venant du vétérinaire") in doutes


def test_trop_long_signale():
    c = consultation(veto="x")
    doutes = controler(CompteRendu("a", "x" * 3001), c)
    assert Doute("clinique", "", "Trop long : 3001 caractères pour 3000 disponibles") in doutes


def test_place_restante_utilisee():
    c = Consultation(fiche=Fiche(espece="chien"), segments=(Segment(Locuteur.VETO, "a"),),
                     place_anamnese=5)
    assert "Trop long : 6 caractères pour 5 disponibles" in raisons("", c, anamnese="aaaaaa")


@pytest.mark.parametrize("ligne", ["Auscultation normale", "Abdomen : RAS",
                                   "Yeux : rien à signaler", "Muqueuses normales"])
def test_normal_non_dit_signale(ligne):
    c = consultation(veto="j'ausculte le cœur")
    assert "« Normal » non dit par le vétérinaire" in raisons(ligne, c)


def test_normal_dit_par_le_veterinaire():
    c = consultation(veto="auscultation cardiaque normale, abdomen RAS")
    assert raisons("Auscultation cardiaque normale\nAbdomen : RAS", c) == set()


def test_normal_dans_l_anamnese_non_controle():
    c = consultation(veto="examen", autre="il mange normalement")
    assert raisons("", c, anamnese="Appétit normal (rapporté par le propriétaire)") == set()


def test_ligne_qui_semble_venir_d_une_autre_personne():
    c = consultation(veto="je regarde l'oreille", autre="il vomit beaucoup depuis mardi soir")
    assert "Semble venir d'une autre personne" in raisons("Vomit beaucoup depuis mardi soir", c)


def test_ligne_du_veterinaire_pas_signalee():
    c = consultation(veto="conduit auditif gauche rouge avec cérumen brun",
                     autre="il secoue la tête et se gratte")
    assert raisons("Conduit auditif gauche rouge, cérumen brun", c) == set()


def test_ligne_non_mentionne_ignoree():
    c = consultation(veto="examen", autre="température douleur hydratation muqueuses")
    assert raisons("Température, muqueuses, hydratation, douleur : non mentionné", c) == set()


def test_un_doute_par_ligne_et_par_raison_avec_la_ligne_en_extrait():
    c = consultation(veto="examen")
    doutes = controler(CompteRendu("", "Poids 15 kg, FC 140"), c)
    introuvables = [d for d in doutes if d.raison == "Chiffre introuvable dans l'enregistrement"]
    assert introuvables == [Doute("clinique", "Poids 15 kg, FC 140",
                                  "Chiffre introuvable dans l'enregistrement")]


def test_compte_rendu_conforme_sans_doute():
    c = consultation(
        autre="il se gratte l'oreille gauche depuis cinq jours, il s'est baigné le week-end",
        veto="poids douze virgule quatre kilos, température trente-huit virgule six, fréquence "
             "cardiaque cent dix. Le conduit auditif gauche est rouge avec du cérumen brun, "
             "c'est une otite externe gauche. Je fais un nettoyage auriculaire. Des gouttes "
             "auriculaires une fois par jour pendant sept jours, contrôle dans dix jours.")
    cr = CompteRendu(
        "Se gratte l'oreille gauche depuis 5 jours\nBaignade le week-end dernier\n"
        "(rapporté par le propriétaire)",
        "T 38,6 °C, FC 110\nNEC, FR, muqueuses : non mentionné\n\n"
        "Conduit auditif gauche rouge, cérumen brun\nOtite externe gauche\n\n"
        "Gouttes auriculaires 1 fois par jour pendant 7 jours\n\nContrôle dans 10 jours")
    assert controler(cr, c) == ()


def test_article_un_pas_pris_pour_un_chiffre():
    c = consultation(veto="examen")
    assert raisons("Une otite externe", c, anamnese="Vient pour un contrôle") == set()


@pytest.mark.parametrize("ligne", ["un demi comprimé matin et soir", "une pipette",
                                   "trois gouttes"])
def test_dose_ecrite_en_lettres(ligne):
    assert "Poids ou dose : à vérifier" in raisons(ligne, consultation(veto="un demi trois"))


def test_nombre_en_deux_mots_en_fin_de_phrase():
    assert "39.2" in nombres("Température trente-neuf deux.")
    assert "38.6" in nombres("T trente-huit six, puis FC")


def test_temperature_incertaine_en_fin_de_phrase():
    c = consultation(veto="je palpe", incertain="Température trente-neuf deux.")
    assert raisons("T 39,2 °C", c) == {"Chiffre dit par une voix incertaine"}


def test_hypothese_du_proprietaire_reformulee_signalee():
    c = consultation(veto="abdomen souple, un peu sensible",
                     autre="je pense qu'elle a mangé quelque chose dans la poubelle, "
                           "peut-être une gastro")
    assert "Semble venir d'une autre personne" in raisons(
        "Possible gastro-entérite par ingestion dans la poubelle", c)
