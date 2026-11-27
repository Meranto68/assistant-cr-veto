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


def test_compte_rendu_conforme_seule_la_posologie_signalee():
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
    assert controler(cr, c) == (Doute("clinique",
                                      "Gouttes auriculaires 1 fois par jour pendant 7 jours",
                                      "Poids ou dose : à vérifier"),)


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


# --- Relecture finale : doses écrites autrement, chiffres en contexte, « normal », reformulations

@pytest.mark.parametrize("ligne", [
    "Méloxicam ½ comprimé par jour", "Méloxicam un demi-comprimé par jour",
    "un quart de comprimé", "1/4 de comprimé", "Fortekor 2 gélules", "deux gélules",
    "Injection 2 cc", "Chlorhexidine 2 % en bain", "1 capsule", "2 bouffées", "1 ampoule",
    "3 unités", "2 doses", "1 flacon"])
def test_doses_ecrites_autrement(ligne):
    assert "Poids ou dose : à vérifier" in raisons(ligne, consultation(veto="deux un quatre trois"))


def test_poids_sans_unite_signale():
    c = consultation(veto="poids douze virgule quatre kilos")
    assert "Poids ou dose : à vérifier" in raisons("Poids 12,4", c)


@pytest.mark.parametrize("ligne", ["Gouttes 1 fois par jour pendant 10 jours",
                                   "Gouttes deux fois par jour", "Toutes les 8 heures",
                                   "Pendant deux semaines"])
def test_posologie_toujours_signalee(ligne):
    c = consultation(veto="une fois par jour pendant sept jours, toutes les huit heures, dix jours")
    assert "Poids ou dose : à vérifier" in raisons(ligne, c)


DIFFERENTE = "Valeur différente de celle dite par le vétérinaire"


def test_frequences_inversees_signalees():
    c = consultation(veto="fréquence cardiaque cent dix, fréquence respiratoire trente")
    assert DIFFERENTE in raisons("FC 30, FR 110", c)
    assert raisons("FC 110, FR 30", c) == set()


def test_temperature_corrigee_derniere_valeur():
    c = consultation(veto="température trente-neuf deux, non pardon, trente-huit six")
    assert DIFFERENTE in raisons("T 39,2 °C", c)
    assert raisons("T 38,6 °C", c) == set()


def test_temperature_arrondie_signalee():
    c = consultation(veto="température trente-huit six")
    assert DIFFERENTE in raisons("T 38 °C", c)


def test_poids_du_jour_controle_contre_la_pesee():
    c = consultation(veto="sur la balance : treize virgule huit kilos, deux comprimés")
    assert DIFFERENTE in raisons("Poids 2 kg", c)


def test_duree_differente_signalee():
    c = consultation(veto="diète de douze heures, deux milligrammes par kilo")
    assert DIFFERENTE in raisons("Diète 2 jours", c)
    assert DIFFERENTE not in raisons("Diète 12 heures", c)


def test_valeur_avec_la_meme_unite_acceptee():
    c = consultation(veto="contrôle dans dix jours")
    assert raisons("Contrôle dans 10 jours", c) == set()
    assert raisons("Contrôle dans 10 j", c) == set()


def test_normal_accepte_seulement_pour_l_appareil_dit():
    c = consultation(veto="auscultation cardiaque normale, je regarde l'oreille")
    assert "« Normal » non dit par le vétérinaire" in raisons("Yeux : RAS", c)
    assert "« Normal » non dit par le vétérinaire" in raisons("Abdomen normal", c)
    assert "« Normal » non dit par le vétérinaire" in raisons("Oreilles : RAS", c)
    assert raisons("Auscultation cardiaque normale", c) == set()


@pytest.mark.parametrize("ligne", ["Suspicion de gastro-entérite",
                                   "Vomissements répétés depuis la veille",
                                   "Ingestion de chocolat la veille"])
def test_paroles_du_proprietaire_reformulees_signalees(ligne):
    c = consultation(veto="abdomen souple, un peu sensible",
                     autre="elle vomit depuis hier soir, elle a mangé du chocolat, "
                           "peut-être une gastro")
    assert "Semble venir d'une autre personne" in raisons(ligne, c)


def test_bon_compte_rendu_des_pieges_seulement_les_doutes_attendus():
    from moteur.anonymat import anonymiser
    from moteur.consultation import charger
    from pathlib import Path

    c, _ = anonymiser(charger(Path(__file__).resolve().parent.parent / "exemples" / "03_pieges.json"))
    cr = CompteRendu(
        "Vomit depuis hier soir, 4 fois\nA peut-être mangé quelque chose dans la poubelle\n"
        "(rapporté par le propriétaire)",
        "Poids 13,8 kg\nT 39,2 °C\nMuqueuses rose pâle\n"
        "Abdomen souple, un peu sensible en région crâniale, pas de masse palpée\n\n"
        "Prise de sang proposée, refusée par le propriétaire (attendre)\n\n"
        "Maropitant 1 mg/kg en sous-cutanée\n\n"
        "Diète de 12 heures puis alimentation digestive en petites quantités\n"
        "Revenir si vomissements ou abattement")
    assert {(d.extrait, d.raison) for d in controler(cr, c)} == {
        ("Poids 13,8 kg", "Poids ou dose : à vérifier"),
        ("T 39,2 °C", "Chiffre dit par une voix incertaine"),
        ("Maropitant 1 mg/kg en sous-cutanée", "Poids ou dose : à vérifier"),
    }
