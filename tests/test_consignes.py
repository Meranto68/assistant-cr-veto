from moteur.consignes import entree, instructions
from moteur.consultation import Consultation, Fiche, Locuteur, Segment


def test_consignes_reprennent_la_trame():
    texte = instructions(2500, 2800)
    for attendu in ("2500", "2800", "rapporté par le propriétaire", "non mentionné",
                    "température", "fréquence cardiaque", "recoloration", "locomoteur",
                    "antiparasitaires", "dernier poids",
                    '"anamnese"', '"clinique"', '"doutes"'):
        assert attendu in texte
    assert "{place_anamnese}" not in texte and "{place_clinique}" not in texte


def test_consignes_texte_exact_du_debut_et_de_la_fin():
    texte = instructions(3000, 3000)
    assert texte.startswith("Tu rédiges le compte rendu d'une consultation vétérinaire en "
                            "français, à partir d'une transcription et d'informations de la fiche.")
    assert texte.endswith('{"anamnese": "...", "clinique": "...", "doutes": [{"champ": '
                          '"anamnese, clinique ou general", "extrait": "...", "raison": "..."}]}')
    assert "Longueur maximale : ANAMNÈSE 3000 caractères, CLINIQUE 3000 caractères." in texte


def test_entree_separe_fiche_et_paroles():
    c = Consultation(
        fiche=Fiche(espece="chat", age="3 ans", dernier_poids="4,1 kg le 02/02/2026",
                    lignes_facture=("Consultation", "Vaccin")),
        segments=(Segment(Locuteur.AUTRE, "Il vomit."), Segment(Locuteur.VETO, "T 38,5."),
                  Segment(Locuteur.INCERTAIN, "Quatre kilos.")))
    assert entree(c) == (
        "FICHE (contexte seulement, jamais un constat du jour)\n"
        "Espèce : chat\n"
        "Âge : 3 ans\n"
        "Dernier poids : 4,1 kg le 02/02/2026\n"
        "Lignes de facture : Consultation ; Vaccin\n"
        "\n"
        "TRANSCRIPTION\n"
        "[AUTRE PERSONNE] Il vomit.\n"
        "[VÉTÉRINAIRE] T 38,5.\n"
        "[VOIX INCERTAINE] Quatre kilos.")


def test_entree_ignore_les_paroles_vides():
    c = Consultation(fiche=Fiche(espece="chien"),
                     segments=(Segment(Locuteur.VETO, "  "), Segment(Locuteur.VETO, "FC 110")))
    assert entree(c).endswith("TRANSCRIPTION\n[VÉTÉRINAIRE] FC 110")
