"""Le moteur qui tourne en arrière-plan sur le PC : service, gardien et vérification."""

from __future__ import annotations

import logging
import logging.handlers
import re
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import replace
from pathlib import Path

import httpx
import numpy as np

from . import __version__
from .attente import Attente
from .audio import CONSEIL_CONFIDENTIALITE, BackendSoundDevice, Enregistreur, lister_micros
from .chatgpt import demander, lister_modeles
from .chemins import dossier_donnees, identifiant_poste
from .coffre import Coffre
from .consultation import depuis_dict
from .ecoute import Ecoute
from .erreurs import ErreurMoteur
from .locuteurs import niveau_db
from .oauth import DROIT_ABONNEMENT, attendre_retour, deconnecter, jeton_valide, port_libre, se_connecter
from .reglages import MODELES, ecrire_reglages, lire_reglages
from .serveur import ORIGINES, PORT, creer_serveur
from .transcription import TranscripteurWhisper
from .travaux import Travaux, redaction_complete
from .vocabulaire import amorce, termes_de_base, termes_perso

journal = logging.getLogger("moteur")
DUREE_ESSAI_S = 5.0
SEUIL_VOIX_DB = -50.0
PAUSE_PURGE_S = 60
PAUSE_ESSAI_S = 300
CODE_DEJA_LANCE = 3


class MoteurReel:
    def __init__(self, dossier: Path, backend=None, transcripteur=None, http=None,
                 demarrer_fils: bool = True) -> None:
        self.dossier = Path(dossier)
        self.coffre = Coffre(self.dossier)
        self.http = http or httpx.Client(timeout=30.0)
        self._backend = backend
        self._fabrique = transcripteur or (lambda modele, d: TranscripteurWhisper(modele, d))
        self._transcripteur = None
        self._modele_transcripteur = None
        self._modele_redaction: str | None = None
        self._connexion_en_cours = False
        self._connexion_message = ""
        self._verrou = threading.Lock()
        self.demarrer_fils = demarrer_fils
        self.travaux = Travaux(Attente(self.dossier), self._fabriquer_ecoute,
                               lambda: lire_reglages(self.dossier), self._rediger)
        if demarrer_fils:
            threading.Thread(target=self._entretien, daemon=True).start()

    # --- ressources --------------------------------------------------------------------------

    def backend(self):
        if self._backend is None:
            try:
                self._backend = BackendSoundDevice()
            except Exception as e:
                raise ErreurMoteur("Accès aux micros impossible sur ce PC.",
                                   details=type(e).__name__) from None
        return self._backend

    def transcripteur(self):
        modele = lire_reglages(self.dossier).modele
        with self._verrou:
            if self._transcripteur is None or self._modele_transcripteur != modele:
                self._transcripteur = self._fabrique(modele, self.dossier)
                self._modele_transcripteur = modele
            return self._transcripteur

    def _preparer_en_fond(self) -> None:
        t = self.transcripteur()
        if self.demarrer_fils and t is not None and getattr(t, "etat", "") in ("absent", "erreur"):
            threading.Thread(target=lambda: _sans_erreur(t.preparer), daemon=True).start()

    def _jeton(self):
        return lambda forcer=False: jeton_valide(self.http, self.coffre, forcer)

    def _termes(self, lignes_facture=()) -> tuple[str, ...]:
        return tuple(lignes_facture) + termes_perso(self.dossier) + termes_de_base()

    # --- état et réglages --------------------------------------------------------------------

    def _connecte(self) -> bool:
        ids = self.coffre.lire()
        return bool(ids and DROIT_ABONNEMENT in ids.portees
                    and (ids.access_token or ids.refresh_token))

    def etat(self) -> dict:
        r = lire_reglages(self.dossier)
        ids = self.coffre.lire()
        if self._connexion_en_cours:
            connexion = "en_cours"
        else:
            connexion = "connecte" if self._connecte() else "deconnecte"
        t = self._transcripteur if self._modele_transcripteur == r.modele else None
        return {
            "version": __version__,
            "connexion": {"etat": connexion, "email": ids.email if ids else "",
                          "message": self._connexion_message},
            "micro": {"nom": r.micro, "porte": r.micro_porte,
                      "reference_db": r.niveau_reference_db},
            "modele": {"nom": r.modele, "etat": getattr(t, "etat", "absent"),
                       "message": getattr(t, "message", "")},
            "ecoute": self.travaux.ecoute_en_cours(),
            "ecoute_active": self.travaux.ecoute_active(),
        }

    def micros(self) -> list[dict]:
        try:
            return [{"nom": m.nom, "defaut": m.defaut, "alias": list(m.alias)}
                    for m in lister_micros(self.backend())]
        except ErreurMoteur:
            raise
        except Exception as e:
            raise ErreurMoteur("Impossible de lister les micros.", details=type(e).__name__) from None

    def choisir_micro(self, nom: str, porte: bool) -> dict:
        trouve = next((m["nom"] for m in self.micros() if nom == m["nom"] or nom in m["alias"]), None)
        if trouve is None:
            raise ErreurMoteur(f"Micro « {nom} » introuvable : est-il branché ?")
        nom = trouve
        r = lire_reglages(self.dossier)
        reference_db = r.niveau_reference_db if (r.micro == nom and r.micro_porte == porte) else None
        ecrire_reglages(self.dossier, replace(r, micro=nom, micro_porte=porte,
                                              niveau_reference_db=reference_db))
        return {"ok": True}

    def essai_micro(self) -> dict:
        if self.travaux.ecoute_en_cours():
            raise ErreurMoteur("Une écoute est en cours : terminez-la avant l'essai du micro.")
        r = lire_reglages(self.dossier)
        if not r.micro:
            raise ErreurMoteur("Choisissez d'abord un micro.")
        e = Enregistreur(r.micro, self.backend())
        e.demarrer()
        time.sleep(DUREE_ESSAI_S)
        e.arreter()
        audio = e.lire()
        pas = 8000
        niveaux = [niveau_db(audio[i:i + pas]) for i in range(0, max(len(audio) - pas + 1, 1), pas)]
        niveau = float(np.percentile(niveaux, 90)) if niveaux else -120.0
        message = ""
        if niveau < SEUIL_VOIX_DB:
            message = ("Le micro n'entend presque rien : parlez près du micro, ou vérifiez "
                       "qu'il n'est pas coupé. " + CONSEIL_CONFIDENTIALITE)
        elif r.micro_porte:
            ecrire_reglages(self.dossier, replace(r, niveau_reference_db=round(niveau, 1)))
            message = "Niveau de votre voix enregistré."
        texte = None
        t = self.transcripteur()
        if getattr(t, "etat", "") == "pret" and niveau >= SEUIL_VOIX_DB:
            texte = " ".join(m.texte for m in t.transcrire(audio, ""))
        elif getattr(t, "etat", "") != "pret":
            self._preparer_en_fond()
            message += " Le modèle de transcription se prépare (téléchargement au premier lancement)."
        return {"niveau_db": round(niveau, 1), "texte": texte, "message": message.strip()}

    def choisir_modele(self, nom: str) -> dict:
        if nom not in MODELES:
            raise ErreurMoteur(f"Modèle inconnu : choisissez parmi {', '.join(MODELES)}.")
        ecrire_reglages(self.dossier, replace(lire_reglages(self.dossier), modele=nom))
        self._preparer_en_fond()
        return {"ok": True}

    # --- ChatGPT -------------------------------------------------------------------------------

    def connexion(self) -> dict:
        with self._verrou:
            if self._connexion_en_cours:
                return {"etat": "en_cours"}
            self._connexion_en_cours, self._connexion_message = True, ""
        threading.Thread(target=self._connecter, daemon=True).start()
        return {"etat": "en_cours"}

    def _connecter(self) -> None:
        try:
            port = port_libre()
            se_connecter(self.http, self.coffre, identifiant_poste(self.dossier),
                         lambda url: attendre_retour(port, pret=lambda: webbrowser.open(url)),
                         port=port)
            self._connexion_message = ""
            self._modele_redaction = None
        except ErreurMoteur as e:
            self._connexion_message = str(e)
        except Exception as e:
            journal.error("Connexion : %s", type(e).__name__)
            self._connexion_message = "La connexion à ChatGPT a échoué."
        finally:
            self._connexion_en_cours = False

    def deconnexion(self) -> dict:
        return {"ok": True, "confirme": deconnecter(self.http, self.coffre)}

    def _modele(self) -> str:
        if self._modele_redaction is None:
            modeles = lister_modeles(self.http, self._jeton())
            if not modeles:
                raise ErreurMoteur("Aucun modèle ChatGPT disponible pour ce compte.")
            self._modele_redaction = modeles[0].slug
        return self._modele_redaction

    def _rediger(self, c) -> dict:
        jeton, modele = self._jeton(), self._modele()
        return redaction_complete(
            c, lambda consignes, messages: demander(self.http, jeton, modele, consignes, messages),
            self._termes(c.fiche.lignes_facture))

    # --- consultations -------------------------------------------------------------------------

    def _fabriquer_ecoute(self, fiche):
        r = lire_reglages(self.dossier)
        texte = amorce(fiche.lignes_facture, termes_perso(self.dossier), termes_de_base())
        return Ecoute(Enregistreur(r.micro, self.backend()), self.transcripteur(), texte)

    def demarrer(self, corps: dict) -> dict:
        if not self._connecte():
            raise ErreurMoteur("Connectez d'abord ChatGPT dans les réglages de l'extension.")
        if not lire_reglages(self.dossier).micro:
            raise ErreurMoteur("Choisissez d'abord le micro dans les réglages de l'extension.")
        try:
            c = depuis_dict({"fiche": corps.get("fiche"), "segments": [],
                             "noms": corps.get("noms"),
                             "place_anamnese": corps.get("place_anamnese", 3000),
                             "place_clinique": corps.get("place_clinique", 3000)})
        except ValueError as e:
            raise ErreurMoteur(str(e)) from None
        cle = corps.get("cle")
        if not isinstance(cle, str) or not re.fullmatch(r"[0-9a-f]{64}", cle):
            raise ErreurMoteur("La clé de fiche est invalide.")
        self._preparer_en_fond()
        ident = self.travaux.demarrer(c.fiche, c.noms, cle, c.place_anamnese, c.place_clinique)
        return {"id": ident}

    def terminer(self, ident: str) -> dict:
        self.travaux.terminer(ident)
        return {"ok": True}

    def consultation(self, ident: str) -> dict | None:
        return self.travaux.etat(ident)

    def consultations(self, cle: str) -> list[dict]:
        return self.travaux.lister(cle)

    def effacer(self, ident: str) -> dict:
        self.travaux.effacer(ident)
        return {"ok": True}

    def rempli(self, ident: str) -> dict:
        self.travaux.marquer_rempli(ident)
        return {"ok": True}

    def _entretien(self) -> None:
        dernier_essai = time.monotonic()
        while True:
            time.sleep(PAUSE_PURGE_S)
            _sans_erreur(self.travaux.surveiller)
            _sans_erreur(self.travaux.purger)
            if time.monotonic() - dernier_essai >= PAUSE_ESSAI_S:
                dernier_essai = time.monotonic()
                _sans_erreur(self.travaux.reessayer)


def _sans_erreur(fonction) -> None:
    try:
        fonction()
    except Exception as e:
        journal.error("Tâche de fond : %s", type(e).__name__)


def _journaliser(dossier: Path) -> None:
    gestionnaire = logging.handlers.RotatingFileHandler(
        dossier / "moteur.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    gestionnaire.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    journal.addHandler(gestionnaire)
    journal.setLevel(logging.INFO)


def moteur_deja_lance(port: int = PORT) -> bool:
    """Un moteur répond-il déjà sur ce port ? (sinon le port est pris par autre chose)"""
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/etat", headers={"Origin": next(iter(ORIGINES))},
                      timeout=3.0)
        return r.status_code == 200 and "version" in r.json()
    except Exception:
        return False


def lancer_service() -> int:
    dossier = dossier_donnees()
    _journaliser(dossier)
    try:
        serveur = creer_serveur(MoteurReel(dossier))
    except OSError as e:
        if moteur_deja_lance():
            journal.info("Le moteur tourne déjà sur ce poste.")
            return CODE_DEJA_LANCE
        journal.error("Port %s indisponible : %s", PORT, type(e).__name__)
        return 1
    journal.info("Moteur %s démarré.", __version__)
    try:
        serveur.serve_forever()
    finally:
        serveur.server_close()
    return 0


def commande_service() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "service"]
    return [sys.executable, "-m", "moteur", "service"]


def lancer_gardien(appeler=subprocess.call, dormir=time.sleep) -> int:
    """Relance le moteur s'il s'arrête ; s'arrête s'il tourne déjà ou s'arrête proprement."""
    options = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
    pause = 5.0
    while True:
        debut = time.monotonic()
        code = appeler(commande_service(), **options)
        if code in (0, CODE_DEJA_LANCE):
            return 0
        if time.monotonic() - debut > 300:
            pause = 5.0
        dormir(pause)
        pause = min(pause * 2, 300.0)


def verifier(sortie=None, transcription: bool = False) -> int:
    """Vérifie que les composants s'importent ; avec transcription, charge le petit modèle
    « tiny » (téléchargé) et transcrit 2 s de son (utilisé par la construction)."""
    lignes = [f"Assistant CR Veto {__version__}"]
    code = 0
    for nom in ("numpy", "ctranslate2", "faster_whisper", "sounddevice", "httpx", "jwt",
                "text_to_num"):
        try:
            module = __import__(nom)
            lignes.append(f"{nom} {getattr(module, '__version__', 'ok')}")
        except Exception as e:
            lignes.append(f"{nom} ERREUR {type(e).__name__}: {e}")
            code = 1
    termes = termes_de_base()
    lignes.append(f"vocabulaire {len(termes)} termes" if len(termes) >= 100
                  else f"vocabulaire ERREUR ({len(termes)} termes)")
    code = code if len(termes) >= 100 else 1
    try:
        import faster_whisper
        actifs = Path(faster_whisper.__file__).parent / "assets"
        assert any(actifs.glob("silero_vad*.onnx"))
        lignes.append("filtre de voix (VAD) ok")
    except Exception:
        lignes.append("filtre de voix (VAD) ERREUR")
        code = 1
    if transcription:
        try:
            t = np.arange(32000) / 16000
            son = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
            TranscripteurWhisper("tiny", dossier_donnees()).transcrire(son, "")
            lignes.append("transcription ok")
        except Exception as e:
            lignes.append(f"transcription ERREUR {type(e).__name__}: {e}")
            code = 1
    texte = "\n".join(lignes) + "\n"
    chemin = Path(sortie) if sortie else dossier_donnees() / "verifier.txt"
    chemin.write_text(texte, encoding="utf-8")
    if sys.stdout is not None:
        print(texte, end="")
    return code
