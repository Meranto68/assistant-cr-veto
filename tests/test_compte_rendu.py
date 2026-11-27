import copy
import json

import pytest

from moteur.compte_rendu import CompteRendu, Doute, analyser, longueur, rediger
from moteur.consultation import Consultation, Fiche, Locuteur, NomsPrives, Segment
from moteur.erreurs import ReponseInvalide


class faux:
    """Faux ChatGPT : note chaque appel et rend les réponses données, dans l'ordre."""

    def __init__(self, *reponses):
        self.reponses = list(reponses)
        self.appels = []

    def __call__(self, consignes, messages):
        self.appels.append((consignes, copy.deepcopy(messages)))
        return self.reponses.pop(0)


@pytest.fixture
def consultation_exemple():
    return Consultation(
        fiche=Fiche(espece="chien", antecedents="Filou : allergie connue",
                    lignes_facture=("Consultation Filou 45,00 €",)),
        segments=(Segment(Locuteur.AUTRE, "Filou se gratte depuis 5 jours, dit Mme Exemple."),
                  Segment(Locuteur.VETO, "Filou, température 38,6.")),
        noms=NomsPrives(animal=("Filou",), proprietaire=("Exemple",)),
    )


def test_longueur():
    assert longueur("a\nb") == 4
    assert longueur("a\r\nb") == 4
    assert longueur("") == 0


@pytest.mark.parametrize("reponse", ["Voici le compte rendu", '{"anamnese": "a"}',
                                     '{"anamnese": "a", "clinique": 3}', "[]",
                                     'Voici : {"anamnese": "a", "clinique": "b"}'])
def test_reponse_refusee(reponse):
    with pytest.raises(ReponseInvalide):
        analyser(reponse)


def test_reponse_lue():
    cr = analyser(json.dumps({"anamnese": "Motif", "clinique": "T 38,6 °C\r\nFC 110",
                              "doutes": [{"champ": "clinique", "extrait": "FC 110",
                                          "raison": "voix incertaine"}]}))
    assert cr == CompteRendu("Motif", "T 38,6 °C\nFC 110",
                             (Doute("clinique", "FC 110", "voix incertaine"),))


def test_reponse_dans_un_bloc_de_code():
    cr = analyser('```json\n{"anamnese": "a", "clinique": "b"}\n```')
    assert cr == CompteRendu("a", "b")


def test_doutes_mal_formes_ignores_ou_ranges_en_general():
    cr = analyser(json.dumps({"anamnese": "a", "clinique": "b", "doutes": [
        "texte seul", {"champ": "anamnèse", "extrait": "x", "raison": "r"},
        {"champ": "ailleurs", "extrait": 3, "raison": "r2"}, {"extrait": "y"}]}))
    assert cr.doutes == (Doute("anamnese", "x", "r"), Doute("general", "3", "r2"))


def test_aucun_nom_envoye(consultation_exemple):
    demande = faux('{"anamnese": "a", "clinique": "b"}')
    rediger(consultation_exemple, demande)
    envoye = str(demande.appels)
    assert "Filou" not in envoye and "Exemple" not in envoye
    assert "45,00" not in envoye


def test_un_seul_appel_quand_tout_va_bien(consultation_exemple):
    demande = faux('{"anamnese": "a", "clinique": "b"}')
    assert rediger(consultation_exemple, demande) == CompteRendu("a", "b")
    consignes, messages = demande.appels[0]
    assert consignes.startswith("Tu rédiges le compte rendu")
    assert messages[0]["role"] == "user"
    assert messages[0]["content"].startswith("FICHE (contexte seulement")


def test_un_seul_nouvel_essai(consultation_exemple):
    demande = faux("oups", "oups")
    with pytest.raises(ReponseInvalide):
        rediger(consultation_exemple, demande)
    assert len(demande.appels) == 2


def test_nouvel_essai_reussi(consultation_exemple):
    demande = faux("oups", '{"anamnese": "a", "clinique": "b"}')
    assert rediger(consultation_exemple, demande) == CompteRendu("a", "b")
    _, messages = demande.appels[1]
    assert messages[-2] == {"role": "assistant", "content": "oups"}
    assert messages[-1] == {"role": "user",
                            "content": "Réponds uniquement avec l'objet JSON demandé."}


def test_trop_long_demande_de_condenser(consultation_exemple):
    long = json.dumps({"anamnese": "a", "clinique": "x" * 3001})
    court = json.dumps({"anamnese": "a", "clinique": "court"})
    demande = faux(long, court)
    assert rediger(consultation_exemple, demande).clinique == "court"
    assert len(demande.appels) == 2
    _, messages = demande.appels[1]
    assert "condense" in messages[-1]["content"]
    assert "3001" in messages[-1]["content"]


def test_trop_long_rendu_entier_si_toujours_trop_long(consultation_exemple):
    long = json.dumps({"anamnese": "a", "clinique": "x" * 3001})
    demande = faux(long, long)
    assert rediger(consultation_exemple, demande).clinique == "x" * 3001
    assert len(demande.appels) == 2


def test_condensation_illisible_garde_le_premier_texte(consultation_exemple):
    long = json.dumps({"anamnese": "a", "clinique": "x" * 3001})
    demande = faux(long, "oups")
    assert rediger(consultation_exemple, demande).clinique == "x" * 3001


def test_place_restante_respectee():
    c = Consultation(fiche=Fiche(espece="chien"), segments=(Segment(Locuteur.VETO, "FC 110"),),
                     place_anamnese=10, place_clinique=3000)
    demande = faux(json.dumps({"anamnese": "a" * 11, "clinique": "b"}),
                   json.dumps({"anamnese": "a", "clinique": "b"}))
    rediger(c, demande)
    assert "ANAMNÈSE 10 caractères" in demande.appels[0][0]
    assert len(demande.appels) == 2


def test_avertissement_devient_un_doute():
    c = Consultation(fiche=Fiche(espece="chat"), segments=(Segment(Locuteur.VETO, "Rose va bien"),),
                     noms=NomsPrives(animal=("Rose",)))
    cr = rediger(c, faux(json.dumps({"anamnese": "a", "clinique": "b", "doutes": [
        {"champ": "clinique", "extrait": "b", "raison": "r"}]})))
    assert cr.doutes == (Doute("general", "", "« Rose » est aussi un mot courant : vérifier le texte"),
                         Doute("clinique", "b", "r"))


@pytest.mark.parametrize("doutes", [3, True, "texte", {"champ": "clinique"}])
def test_doutes_qui_ne_sont_pas_une_liste(doutes):
    cr = analyser(json.dumps({"anamnese": "a", "clinique": "b", "doutes": doutes}))
    assert cr == CompteRendu("a", "b")
