import numpy as np
import pytest

from moteur.audio import Enregistreur, Micro, lister_micros
from moteur.consultation import Locuteur
from moteur.erreurs import MicroIndisponible
from moteur.locuteurs import SILENCE_DB, classer, niveau_db, reference


def ton(amplitude: float, secondes: float = 1.0, frequence: int = 16000) -> np.ndarray:
    t = np.arange(int(secondes * frequence)) / frequence
    return (amplitude * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def test_niveau_db():
    assert niveau_db(np.zeros(1600, dtype=np.float32)) == SILENCE_DB
    assert niveau_db(np.array([], dtype=np.float32)) == SILENCE_DB
    assert niveau_db(ton(1.0)) == pytest.approx(-3.0, abs=0.1)
    assert niveau_db(ton(0.1)) == pytest.approx(-23.0, abs=0.1)


@pytest.mark.parametrize("niveau, attendu", [
    (-20.0, Locuteur.VETO), (-26.0, Locuteur.VETO), (-27.0, Locuteur.INCERTAIN),
    (-33.0, Locuteur.INCERTAIN), (-34.0, Locuteur.AUTRE), (-50.0, Locuteur.AUTRE)])
def test_classer_micro_porte(niveau, attendu):
    assert classer(niveau, -20.0, porte=True) is attendu


def test_micro_pose_tout_incertain():
    assert classer(-20.0, -20.0, porte=False) is Locuteur.INCERTAIN
    assert classer(-20.0, None, porte=True) is Locuteur.INCERTAIN


def test_reference():
    assert reference([], None) is None
    assert reference([-30.0], -22.0) == -22.0
    assert reference([-30.0, -25.0], None) == -25.0
    niveaux = [-40.0] * 10 + [-20.0] * 10
    assert reference(niveaux, -60.0) == pytest.approx(-20.0)


class FauxFlux:
    def __init__(self, rappel):
        self.rappel, self.actif = rappel, False

    def start(self):
        self.actif = True

    def stop(self):
        self.actif = False

    def close(self):
        pass


class FauxBackend:
    def __init__(self, peripheriques):
        self._peripheriques = peripheriques
        self.flux = None

    def peripheriques(self):
        return self._peripheriques

    def api_par_defaut(self):
        return 0

    def ouvrir(self, index, frequence, rappel):
        assert frequence == 16000
        self.index = index
        self.flux = FauxFlux(rappel)
        return self.flux


PERIPHERIQUES = [
    {"index": 0, "nom": "Mappeur de sons Microsoft - Input", "entrees": 2, "api": 0},
    {"index": 1, "nom": "Micro-cravate USB", "entrees": 1, "api": 0},
    {"index": 2, "nom": "Haut-parleurs", "entrees": 0, "api": 0},
    {"index": 3, "nom": "Micro-cravate USB", "entrees": 1, "api": 1},
    {"index": 4, "nom": "Microphone (Webcam)", "entrees": 1, "api": 0},
    {"index": 5, "nom": "Microphone (Webcam)", "entrees": 2, "api": 0},
]


def test_lister_micros_sans_doublon_ni_sortie():
    assert lister_micros(FauxBackend(PERIPHERIQUES)) == [Micro("Micro-cravate USB"),
                                                        Micro("Microphone (Webcam)")]


def test_micro_absent_jamais_remplace():
    with pytest.raises(MicroIndisponible, match="Micro-casque"):
        Enregistreur("Micro-casque", FauxBackend(PERIPHERIQUES)).demarrer()


def test_enregistre_et_rend_les_nouveaux_echantillons():
    backend = FauxBackend(PERIPHERIQUES)
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: 0.0)
    e.demarrer()
    assert backend.index == 1 and backend.flux.actif
    backend.flux.rappel(ton(0.5, 0.5).reshape(-1, 1), None)
    backend.flux.rappel(ton(0.5, 0.5).reshape(-1, 1), None)
    assert e.lire().shape == (16000,)
    assert e.lire().shape == (0,)
    e.arreter()
    assert not backend.flux.actif


def test_micro_muet_signale():
    temps = [0.0]
    backend = FauxBackend(PERIPHERIQUES)
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: temps[0])
    e.demarrer()
    for _ in range(25):
        temps[0] += 1.0
        backend.flux.rappel(np.zeros((16000, 1), dtype=np.float32), None)
    assert "muet" in e.alerte
    backend.flux.rappel(ton(0.3).reshape(-1, 1), None)
    assert e.alerte is None


def test_micro_debranche_signale():
    temps = [0.0]
    backend = FauxBackend(PERIPHERIQUES)
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: temps[0])
    e.demarrer()
    backend.flux.rappel(ton(0.3).reshape(-1, 1), None)
    temps[0] = 5.0
    assert "débranché" in e.alerte
    backend.flux.rappel(ton(0.3).reshape(-1, 1), "input overflow")
    assert e.alerte is None or "débranché" not in e.alerte
