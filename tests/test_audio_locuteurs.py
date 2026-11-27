import numpy as np
import pytest

from moteur.audio import BackendSoundDevice, Enregistreur, lister_micros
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
        self.rappel, self.actif, self.ferme = rappel, False, False

    def start(self):
        self.actif = True

    def stop(self):
        self.actif = False

    def close(self):
        self.ferme = True


def appareil(index, nom, api, entrees=1, frequence=48000.0):
    return {"index": index, "nom": nom, "entrees": entrees, "api": api, "frequence": frequence}


# Ce que Windows montre sur un portable avec un micro intégré, une webcam et un micro-cravate USB :
# chaque micro apparaît une fois par « famille » de pilotes, avec un nom coupé à 31 lettres en MME.
PERIPHERIQUES = [
    appareil(0, "Mappeur de sons Microsoft - Input", "MME", entrees=2),
    appareil(1, "Micro-cravate USB", "MME"),
    appareil(2, "Haut-parleurs (Realtek(R) Audio", "MME", entrees=0),
    appareil(3, "Réseau de microphones (Realtek(", "MME", entrees=2),
    appareil(4, "Microphone (Webcam)", "MME"),
    appareil(5, "Pilote de capture audio principal", "Windows DirectSound", entrees=2),
    appareil(6, "Réseau de microphones (Realtek(R) Audio)", "Windows DirectSound", entrees=2),
    appareil(7, "Micro-cravate USB", "Windows WASAPI"),
    appareil(8, "Réseau de microphones (Realtek(R) Audio)", "Windows WASAPI", entrees=2),
    appareil(9, "Microphone (Webcam)", "Windows WASAPI"),
    appareil(10, "Réseau de microphones (Realtek HD Audio Mic input)", "Windows WDM-KS", entrees=2),
]


class FauxBackend:
    def __init__(self, peripheriques=PERIPHERIQUES, defaut=3, refus=(), apres_rafraichir=None):
        self._peripheriques, self.defaut, self.refus = list(peripheriques), defaut, set(refus)
        self.apres_rafraichir = apres_rafraichir
        self.rafraichissements, self.essais, self.flux = 0, [], None

    def peripheriques(self):
        return self._peripheriques

    def defaut_entree(self):
        return self.defaut

    def rafraichir(self):
        self.rafraichissements += 1
        if self.apres_rafraichir is not None:
            self._peripheriques = self.apres_rafraichir

    def ouvrir(self, peripherique, frequence, rappel):
        self.essais.append((peripherique["index"], frequence))
        if (peripherique["api"], frequence) in self.refus or peripherique["api"] in self.refus:
            raise OSError("Invalid sample rate")
        self.index, self.frequence = peripherique["index"], frequence
        self.flux = FauxFlux(rappel)
        return self.flux


def test_tous_les_micros_installes_sont_proposes_y_compris_le_micro_integre():
    micros = lister_micros(FauxBackend())
    assert [(m.nom, m.defaut) for m in micros] == [
        ("Micro-cravate USB", False),
        ("Réseau de microphones (Realtek(R) Audio)", True),
        ("Microphone (Webcam)", False),
    ]
    assert "Réseau de microphones (Realtek(" in micros[1].alias


def test_la_liste_est_relue_a_chaque_fois():
    backend = FauxBackend(apres_rafraichir=PERIPHERIQUES + [appareil(11, "Casque Bluetooth", "Windows WASAPI")])
    assert "Casque Bluetooth" in [m.nom for m in lister_micros(backend)]
    assert backend.rafraichissements == 1


def test_micro_branche_apres_le_demarrage_du_pc():
    backend = FauxBackend(apres_rafraichir=PERIPHERIQUES + [appareil(11, "Casque Bluetooth", "Windows WASAPI")])
    Enregistreur("Casque Bluetooth", backend).demarrer()
    assert backend.index == 11


def test_micro_absent_jamais_remplace():
    with pytest.raises(MicroIndisponible, match="Micro-casque"):
        Enregistreur("Micro-casque", FauxBackend()).demarrer()


def test_ancien_nom_coupe_toujours_reconnu():
    backend = FauxBackend()
    Enregistreur("Réseau de microphones (Realtek(", backend).demarrer()
    assert backend.index in (3, 6, 8)


def test_si_une_famille_de_pilotes_refuse_on_essaie_les_autres():
    backend = FauxBackend(refus={"Windows WASAPI"})
    Enregistreur("Réseau de microphones (Realtek(R) Audio)", backend).demarrer()
    assert backend.index in (3, 6) and backend.essais[0][0] == 8


def test_micro_qui_refuse_16_khz_enregistre_a_sa_frequence_et_reste_a_16_khz():
    refus = {(api, 16000) for api in ("MME", "Windows DirectSound", "Windows WASAPI")}
    backend = FauxBackend(refus=refus)
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: 0.0)
    e.demarrer()
    assert backend.frequence == 48000
    backend.flux.rappel(ton(0.5, 1.0, 48000).reshape(-1, 1), None)
    audio = e.lire()
    assert audio.shape == (16000,)
    assert niveau_db(audio) == pytest.approx(niveau_db(ton(0.5)), abs=0.5)


def test_aucune_famille_ne_marche():
    backend = FauxBackend(refus={"MME", "Windows DirectSound", "Windows WASAPI"})
    with pytest.raises(MicroIndisponible, match="ne peut pas être ouvert"):
        Enregistreur("Micro-cravate USB", backend).demarrer()


def test_enregistre_et_rend_les_nouveaux_echantillons():
    backend = FauxBackend()
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: 0.0)
    e.demarrer()
    assert backend.index == 7 and backend.frequence == 16000 and backend.flux.actif
    backend.flux.rappel(ton(0.5, 0.5).reshape(-1, 1), None)
    backend.flux.rappel(ton(0.5, 0.5).reshape(-1, 1), None)
    assert e.lire().shape == (16000,)
    assert e.lire().shape == (0,)
    e.arreter()
    assert not backend.flux.actif and backend.flux.ferme


def test_micro_muet_signale():
    temps = [0.0]
    backend = FauxBackend()
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: temps[0])
    e.demarrer()
    for _ in range(25):
        temps[0] += 1.0
        backend.flux.rappel(np.zeros((16000, 1), dtype=np.float32), None)
    assert "muet" in e.alerte and "Confidentialité" in e.alerte
    backend.flux.rappel(ton(0.3).reshape(-1, 1), None)
    assert e.alerte is None


def test_micro_debranche_signale():
    temps = [0.0]
    backend = FauxBackend()
    e = Enregistreur("Micro-cravate USB", backend, horloge=lambda: temps[0])
    e.demarrer()
    backend.flux.rappel(ton(0.3).reshape(-1, 1), None)
    temps[0] = 5.0
    assert "débranché" in e.alerte
    backend.flux.rappel(ton(0.3).reshape(-1, 1), "input overflow")
    assert e.alerte is None or "débranché" not in e.alerte


# --- accès réel (PortAudio) simulé : la liste n'est relue que si aucun micro n'est ouvert -------

class FauxSoundDevice:
    class default:
        device = [0, -1]

    class WasapiSettings:
        def __init__(self, auto_convert=False):
            self.auto_convert = auto_convert

    def __init__(self):
        self.terminaisons = self.initialisations = 0
        self.ouvertures = []

    def query_hostapis(self):
        return [{"name": "MME"}, {"name": "Windows DirectSound"}, {"name": "Windows WASAPI"}]

    def query_devices(self):
        return [{"name": "Réseau de microphones (Realtek(", "max_input_channels": 2, "hostapi": 0,
                 "default_samplerate": 44100.0},
                {"name": "Réseau de microphones (Realtek(R) Audio)", "max_input_channels": 2, "hostapi": 2,
                 "default_samplerate": 48000.0}]

    def _terminate(self):
        self.terminaisons += 1

    def _initialize(self):
        self.initialisations += 1

    def InputStream(self, **reglages):
        self.ouvertures.append(reglages)
        return FauxFlux(reglages["callback"])


def test_backend_reel_liste_toutes_les_familles_et_relit_sans_couper_une_ecoute():
    sd = FauxSoundDevice()
    b = BackendSoundDevice(sd)
    apis = sorted(p["api"] for p in b.peripheriques())
    assert apis == ["MME", "Windows WASAPI"]
    assert b.defaut_entree() == 0
    flux = b.ouvrir(b.peripheriques()[1], 16000, lambda d, e: None)
    assert sd.ouvertures[-1]["extra_settings"].auto_convert is True
    b.rafraichir()
    assert sd.terminaisons == 0  # un micro est ouvert : on ne touche à rien
    flux.close()
    b.rafraichir()
    assert sd.terminaisons == 1 and sd.initialisations == 1
