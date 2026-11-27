import json

import pytest

from moteur.attente import Attente
from moteur.consultation import Fiche, Locuteur, NomsPrives
from moteur.ecoute import Phrase
from moteur.erreurs import ErreurMoteur, QuotaAtteint
from moteur.reglages import Reglages
from moteur.travaux import Travaux, redaction_complete

ID = "0123456789abcdef0123456789abcdef"


class Horloge:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def test_attente_aller_retour_et_expiration(tmp_path):
    h = Horloge()
    a = Attente(tmp_path, horloge=h)
    a.deposer(ID, {"etat": "attente", "x": 1})
    assert a.lister() == [ID] and a.lire(ID)["x"] == 1
    h.t += 23 * 3600
    a.deposer(ID, {"etat": "pret", "x": 2})            # la date de dépôt d'origine est gardée
    h.t += 2 * 3600
    assert a.lire(ID) is None and a.lister() == []


def test_attente_refuse_un_identifiant_bizarre(tmp_path):
    with pytest.raises(ValueError):
        Attente(tmp_path).deposer("../../etc", {})


def test_attente_retirer(tmp_path):
    a = Attente(tmp_path)
    a.deposer(ID, {"etat": "pret"})
    a.retirer(ID)
    a.retirer(ID)
    assert a.lister() == []


class FausseEcoute:
    def __init__(self, phrases, alerte=None):
        self.phrases, self.alerte, self.retard_s = phrases, alerte, 0.0
        self.demarree = self.annulee = False

    def demarrer(self):
        self.demarree = True

    def avancer(self, final=False):
        pass

    def terminer(self):
        return self.phrases

    def annuler(self):
        self.annulee = True


PHRASES = [Phrase(0, 1, "Il vomit depuis hier, dit Mme Exemple.", -35.0),
           Phrase(1, 2, "Température trente-huit six.", -20.0),
           Phrase(2, 3, "Fréquence cardiaque cent dix.", -21.0),
           Phrase(3, 4, "Filou va bien.", -19.0),
           Phrase(4, 5, "Je vous donne des gouttes.", -20.5),
           Phrase(5, 6, "Peut-être.", -27.0)]
FICHE = Fiche(espece="chien")
NOMS = NomsPrives(animal=("Filou",), proprietaire=("Exemple",))


def fabriquer(tmp_path, rediger, ecoute=None, h=None, porte=True):
    ecoutes = []

    def fabriquer_ecoute(fiche):
        e = ecoute or FausseEcoute(PHRASES)
        ecoutes.append(e)
        return e

    t = Travaux(Attente(tmp_path, horloge=h or Horloge()), fabriquer_ecoute,
                lambda: Reglages(micro="m", micro_porte=porte, niveau_reference_db=-20.0),
                rediger, horloge=h or Horloge(), executer=lambda f: f(), boucle_ecoute=False)
    return t, ecoutes


def test_parcours_complet(tmp_path):
    recues = []

    def rediger(c):
        recues.append(c)
        return {"anamnese": "a", "clinique": "b", "doutes": []}

    t, ecoutes = fabriquer(tmp_path, rediger)
    ident = t.demarrer(FICHE, NOMS, "cle-1", 3000, 2500)
    assert ecoutes[0].demarree and t.etat(ident)["etat"] == "ecoute"
    t.terminer(ident)
    etat = t.etat(ident)
    assert etat["etat"] == "pret" and etat["resultat"]["clinique"] == "b"
    c = recues[0]
    assert [s.locuteur for s in c.segments] == [Locuteur.AUTRE, Locuteur.VETO, Locuteur.VETO,
                                               Locuteur.VETO, Locuteur.VETO, Locuteur.INCERTAIN]
    assert c.noms == NOMS and c.place_clinique == 2500
    assert [x["id"] for x in t.lister("cle-1")] == [ident] and t.lister("autre") == []


def test_micro_pose_tout_incertain(tmp_path):
    recues = []
    t, _ = fabriquer(tmp_path, lambda c: recues.append(c) or {"anamnese": "", "clinique": "",
                                                              "doutes": []}, porte=False)
    t.terminer(t.demarrer(FICHE, NOMS, "c", 3000, 3000))
    assert {s.locuteur for s in recues[0].segments} == {Locuteur.INCERTAIN}


def test_une_seule_ecoute_a_la_fois(tmp_path):
    t, _ = fabriquer(tmp_path, lambda c: {})
    t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    with pytest.raises(ErreurMoteur, match="déjà en cours"):
        t.demarrer(FICHE, NOMS, "c", 3000, 3000)


def test_quota_met_en_attente_sans_les_noms_puis_reessaie(tmp_path):
    reponses = [QuotaAtteint(), {"anamnese": "a", "clinique": "b", "doutes": []}]
    recues = []

    def rediger(c):
        recues.append(c)
        r = reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    t, _ = fabriquer(tmp_path, rediger)
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(ident)
    assert t.etat(ident)["etat"] == "attente" and "Quota" in t.etat(ident)["message"]
    contenu = b"".join(f.read_bytes() for f in (tmp_path / "attente").iterdir())
    assert b"Filou" not in contenu and b"Exemple" not in contenu
    t.reessayer()
    assert t.etat(ident)["etat"] == "pret"
    assert recues[1].noms == NomsPrives()


def test_reprise_apres_redemarrage(tmp_path):
    t, _ = fabriquer(tmp_path, lambda c: (_ for _ in ()).throw(QuotaAtteint()))
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(ident)
    t2, _ = fabriquer(tmp_path, lambda c: {"anamnese": "a", "clinique": "b", "doutes": []})
    assert t2.etat(ident)["etat"] == "attente"
    t2.reessayer()
    assert t2.etat(ident)["etat"] == "pret"


def test_expiration_24_heures(tmp_path):
    h = Horloge()
    t, _ = fabriquer(tmp_path, lambda c: {"anamnese": "a", "clinique": "b", "doutes": []}, h=h)
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(ident)
    h.t += 24 * 3600 + 1
    t.purger()
    assert t.etat(ident) is None and list((tmp_path / "attente").iterdir()) == []


def test_effacer(tmp_path):
    t, ecoutes = fabriquer(tmp_path, lambda c: {"anamnese": "a", "clinique": "b", "doutes": []})
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.effacer(ident)
    assert ecoutes[0].annulee and t.etat(ident) is None


def test_alerte_du_micro_visible(tmp_path):
    t, _ = fabriquer(tmp_path, lambda c: {}, ecoute=FausseEcoute(PHRASES, alerte="Micro muet"))
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    assert t.etat(ident)["alerte"] == "Micro muet"


def test_redaction_complete_reunit_les_doutes():
    from moteur.consultation import Consultation, Segment

    c = Consultation(fiche=Fiche(espece="chien"),
                     segments=(Segment(Locuteur.VETO, "Filou : méloxicame, poids douze kilos"),),
                     noms=NomsPrives(animal=("Filou",)))
    envoyes = []

    def demande(consignes, messages):
        envoyes.append(messages)
        return json.dumps({"anamnese": "", "clinique": "Poids 12 kg\nMéloxicam",
                           "doutes": [{"champ": "clinique", "extrait": "Poids 12 kg",
                                       "raison": "Poids ou dose : à vérifier"}]})

    r = redaction_complete(c, demande, ("méloxicam",), ("Avertissement précédent",))
    raisons = [d["raison"] for d in r["doutes"]]
    assert raisons[0] == "Avertissement précédent"
    assert raisons.count("Poids ou dose : à vérifier") == 1
    assert any("méloxicame" in d["raison"] for d in r["doutes"])
    assert "Filou" not in json.dumps(envoyes, ensure_ascii=False)


# --- relecture finale lots 2-4 ------------------------------------------------------------

def test_ecoute_arretee_si_la_page_ne_donne_plus_de_nouvelles(tmp_path):
    h = Horloge()
    redige = []
    t, ecoutes = fabriquer(tmp_path, lambda c: redige.append(c) or {}, h=h)
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    h.t += 100
    t.etat(ident)                       # la page demande des nouvelles : le bail est renouvelé
    h.t += 100
    t.surveiller()
    assert t.etat(ident)["etat"] == "ecoute"
    h.t += 181
    t.surveiller()
    assert ecoutes[0].annulee and redige == []
    e = t.etat(ident)
    assert e["etat"] == "interrompue" and "Rien n'a été envoyé" in e["message"]
    assert t.ecoute_active() is None


def test_ecoute_limitee_a_trois_heures(tmp_path):
    h = Horloge()
    t, ecoutes = fabriquer(tmp_path, lambda c: {}, h=h)
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    for _ in range(110):
        h.t += 100
        t.etat(ident)
        t.surveiller()
    assert t.etat(ident)["etat"] == "interrompue" and ecoutes[0].annulee


def test_ecoute_active_visible(tmp_path):
    t, _ = fabriquer(tmp_path, lambda c: {})
    assert t.ecoute_active() is None
    ident = t.demarrer(FICHE, NOMS, "cle-x", 3000, 3000)
    assert t.ecoute_active() == {"id": ident, "cle": "cle-x"}


def test_effacer_pendant_la_redaction_ne_ressuscite_rien(tmp_path):
    boite = {}

    def rediger(c):
        boite["t"].effacer(boite["id"])
        return {"anamnese": "a", "clinique": "b", "doutes": []}

    t, _ = fabriquer(tmp_path, rediger)
    boite["t"] = t
    boite["id"] = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(boite["id"])
    assert t.etat(boite["id"]) is None
    assert not (tmp_path / "attente").exists() or list((tmp_path / "attente").iterdir()) == []
    t2, _ = fabriquer(tmp_path, lambda c: {})
    assert t2.lister("c") == []


def test_erreur_inattendue_a_la_fin(tmp_path):
    class Casse(FausseEcoute):
        def terminer(self):
            raise RuntimeError("bad_alloc")

    t, _ = fabriquer(tmp_path, lambda c: {}, ecoute=Casse(PHRASES))
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(ident)
    e = t.etat(ident)
    assert e["etat"] == "erreur" and "transcription" in e["message"].lower()


def test_erreur_inattendue_pendant_l_ecoute_arrete_le_micro(tmp_path):
    class Casse(FausseEcoute):
        def avancer(self, final=False):
            raise RuntimeError("bad_alloc")

    ecoute = Casse(PHRASES)
    t, _ = fabriquer(tmp_path, lambda c: {}, ecoute=ecoute)
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.avancer_ecoutes()
    assert t.etat(ident)["etat"] == "erreur" and ecoute.annulee


def test_erreur_inattendue_de_redaction_met_en_attente(tmp_path):
    def rediger(c):
        raise ValueError("réponse bizarre")

    t, _ = fabriquer(tmp_path, rediger)
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(ident)
    assert t.etat(ident)["etat"] == "attente"


def test_phrase_melant_deux_voix_incertaine(tmp_path):
    recues = []
    phrases = [Phrase(0, 4, "Je l'ausculte, il tousse depuis lundi", -25.5, -20.0, -34.0)] + PHRASES[1:]
    t, _ = fabriquer(tmp_path, lambda c: recues.append(c) or {"anamnese": "", "clinique": "",
                                                              "doutes": []},
                     ecoute=FausseEcoute(phrases))
    t.terminer(t.demarrer(FICHE, NOMS, "c", 3000, 3000))
    assert recues[0].segments[0].locuteur is Locuteur.INCERTAIN


def test_compte_rendu_rempli_marque_et_garde(tmp_path):
    t, _ = fabriquer(tmp_path, lambda c: {"anamnese": "a", "clinique": "b", "doutes": []})
    ident = t.demarrer(FICHE, NOMS, "c", 3000, 3000)
    t.terminer(ident)
    assert t.etat(ident)["rempli"] is False
    t.marquer_rempli(ident)
    assert t.etat(ident)["rempli"] is True
    t2, _ = fabriquer(tmp_path, lambda c: {})
    assert t2.etat(ident)["rempli"] is True
