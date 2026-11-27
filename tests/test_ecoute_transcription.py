import numpy as np
import pytest

from moteur.ecoute import Ecoute, Phrase
from moteur.erreurs import ErreurMoteur
from moteur.transcription import Morceau, TranscripteurWhisper

F = 16000


def ton(amplitude, secondes):
    t = np.arange(int(secondes * F)) / F
    return (amplitude * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(secondes):
    return np.zeros(int(secondes * F), dtype=np.float32)


class FauxEnregistreur:
    def __init__(self, *morceaux):
        self.morceaux = list(morceaux)
        self.alerte = None
        self.demarre = self.arrete = False

    def demarrer(self):
        self.demarre = True

    def lire(self):
        return self.morceaux.pop(0) if self.morceaux else np.zeros(0, dtype=np.float32)

    def arreter(self):
        self.arrete = True


class FauxTranscripteur:
    """Une phrase par seconde 0–1 de chaque morceau, puis une phrase sur la fin."""

    def __init__(self):
        self.durees, self.amorces = [], []

    def transcrire(self, audio, amorce):
        self.durees.append(len(audio) / F)
        self.amorces.append(amorce)
        n = len(self.durees)
        fin = len(audio) / F
        return [Morceau(0.0, 1.0, f"début {n}"), Morceau(max(0.0, fin - 1.0), fin, f"fin {n}")]


def test_decoupe_sur_un_silence_et_garde_la_suite():
    audio = np.concatenate([ton(0.3, 28.5), silence(0.5), ton(0.3, 6.0)])
    t = FauxTranscripteur()
    e = Ecoute(FauxEnregistreur(audio), t, "Consultation vétérinaire.")
    e.demarrer()
    e.avancer()
    assert len(t.durees) == 1 and 28.5 <= t.durees[0] <= 29.0
    assert t.amorces == ["Consultation vétérinaire."]
    assert 6.0 <= e.retard_s <= 6.5            # seul l'audio pas encore transcrit est gardé


def test_rien_a_transcrire_avant_30_secondes():
    t = FauxTranscripteur()
    e = Ecoute(FauxEnregistreur(ton(0.3, 10.0)), t, "")
    e.demarrer()
    e.avancer()
    assert t.durees == [] and e.retard_s == pytest.approx(10.0)


def test_terminer_transcrit_la_fin_et_vide_l_audio():
    audio = np.concatenate([ton(0.3, 28.5), silence(0.5), ton(0.05, 6.0)])
    enregistreur = FauxEnregistreur(audio)
    e = Ecoute(enregistreur, FauxTranscripteur(), "")
    e.demarrer()
    e.avancer()
    phrases = e.terminer()
    assert enregistreur.arrete and e.retard_s == 0.0
    assert [p.texte for p in phrases] == ["début 1", "fin 1", "début 2", "fin 2"]
    assert phrases[2].debut == pytest.approx(phrases[1].fin, abs=0.01)   # temps continu
    assert phrases[0].niveau_db == pytest.approx(-13.5, abs=0.2)           # ton 0,3
    assert phrases[3].niveau_db == pytest.approx(-29.0, abs=0.2)           # ton 0,05


def test_annuler_efface_tout():
    e = Ecoute(FauxEnregistreur(ton(0.3, 10.0)), FauxTranscripteur(), "")
    e.demarrer()
    e.avancer()
    e.annuler()
    assert e.retard_s == 0.0 and e.terminer() == []


def test_alerte_du_micro_transmise():
    enregistreur = FauxEnregistreur()
    enregistreur.alerte = "Le micro semble muet"
    assert Ecoute(enregistreur, FauxTranscripteur(), "").alerte == "Le micro semble muet"


class FauxModele:
    def __init__(self):
        self.appels = []

    def transcribe(self, audio, **options):
        self.appels.append(options)

        class S:
            def __init__(self, start, end, text):
                self.start, self.end, self.text = start, end, text

        return iter([S(0.0, 1.5, " Bonjour. "), S(1.5, 2.0, "  ")]), None


def test_whisper_charge_une_fois_avec_les_bons_reglages(tmp_path):
    fabriques = []
    modele = FauxModele()

    def fabrique(nom, dossier):
        fabriques.append((nom, dossier))
        return modele

    t = TranscripteurWhisper("turbo", tmp_path, fabrique=fabrique)
    assert t.etat == "absent"
    assert t.transcrire(silence(2.0), "Amorce") == [Morceau(0.0, 1.5, "Bonjour.")]
    t.transcrire(silence(2.0), "")
    assert fabriques == [("turbo", tmp_path / "modeles")] and t.etat == "pret"
    options = modele.appels[0]
    assert options["language"] == "fr" and options["vad_filter"] is True
    assert options["initial_prompt"] == "Amorce" and modele.appels[1]["initial_prompt"] is None
    assert options["condition_on_previous_text"] is False


def test_whisper_echec_de_chargement(tmp_path):
    def fabrique(nom, dossier):
        raise OSError("pas de réseau")

    t = TranscripteurWhisper("small", tmp_path, fabrique=fabrique)
    with pytest.raises(ErreurMoteur, match="transcription"):
        t.transcrire(silence(1.0), "")
    assert t.etat == "erreur"


def test_phrase():
    assert Phrase(0.0, 1.0, "a", -20.0).texte == "a"


def test_echec_de_transcription_ne_perd_pas_d_audio():
    class Capricieux(FauxTranscripteur):
        def __init__(self):
            super().__init__()
            self.echecs = 1

        def transcrire(self, audio, amorce):
            if self.echecs:
                self.echecs -= 1
                raise ErreurMoteur("modèle pas prêt")
            return super().transcrire(audio, amorce)

    t = Capricieux()
    e = Ecoute(FauxEnregistreur(ton(0.3, 70.0)), t, "")
    e.demarrer()
    with pytest.raises(ErreurMoteur):
        e.avancer()
    e.terminer()
    assert sum(t.durees) == pytest.approx(70.0, abs=0.01)


def test_niveaux_haut_et_bas_d_une_phrase():
    class UnePhrase(FauxTranscripteur):
        def transcrire(self, audio, amorce):
            return [Morceau(0.0, len(audio) / F, "deux voix")]

    audio = np.concatenate([ton(0.3, 1.0), ton(0.05, 3.0)])
    e = Ecoute(FauxEnregistreur(audio), UnePhrase(), "")
    e.demarrer()
    p = e.terminer()[0]
    assert p.niveau_haut == pytest.approx(-13.5, abs=0.3)
    assert p.niveau_bas == pytest.approx(-29.0, abs=0.3)
