"""Consultations en cours : écoute → transcription → rédaction → résultat → effacement.

Garde-fous : une écoute s'arrête d'elle-même si la page ne donne plus de nouvelles
(onglet fermé, navigateur fermé) ou au bout de 3 heures ; une consultation effacée
ne revient jamais, même si une rédaction se terminait au même moment.
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .anonymat import anonymiser
from .attente import DUREE_MAX_S, Attente
from .compte_rendu import Demande, rediger
from .consultation import Consultation, Fiche, NomsPrives, Segment, depuis_dict, vers_dict
from .controles import controler
from .erreurs import ErreurMoteur
from .locuteurs import classer_phrase, reference
from .reglages import Reglages
from .vocabulaire import mots_douteux

journal = logging.getLogger("moteur")
PAUSE_ECOUTE_S = 1.0
BAIL_S = 180.0                    # sans nouvelles de la page pendant 3 min : écoute arrêtée
DUREE_MAX_ECOUTE_S = 3 * 3600.0
RIEN_ENVOYE = "Rien n'a été envoyé."


def redaction_complete(c: Consultation, demande: Demande, termes: tuple[str, ...],
                       avertissements: tuple[str, ...] = ()) -> dict:
    """Compte rendu et passages à vérifier : avertissements, ChatGPT, contrôles, mots douteux."""
    propre, _ = anonymiser(c)
    cr = rediger(c, demande)
    doutes = [{"champ": "general", "extrait": "", "raison": a} for a in avertissements]
    for d in cr.doutes + controler(cr, propre):
        entree = {"champ": d.champ, "extrait": d.extrait, "raison": d.raison}
        if entree not in doutes:
            doutes.append(entree)
    entendu = " ".join(s.texte for s in propre.segments if s.locuteur.value != "AUTRE")
    for mot, terme in mots_douteux(entendu, termes):
        doutes.append({"champ": "general", "extrait": mot,
                       "raison": f"Mot peut-être mal entendu : « {mot} » (« {terme} » ?)"})
    return {"anamnese": cr.anamnese, "clinique": cr.clinique, "doutes": doutes}


@dataclass
class Travail:
    id: str
    cle: str
    fiche: Fiche
    noms: NomsPrives
    place_anamnese: int
    place_clinique: int
    cree_le: float
    etat: str = "ecoute"   # ecoute, transcription, redaction, attente, pret, erreur, interrompue
    message: str = ""
    ecoute: object | None = None
    resultat: dict | None = None
    consultation: Consultation | None = None     # anonymisée, gardée pour un nouvel essai
    avertissements: tuple[str, ...] = field(default_factory=tuple)
    dernier_contact: float = 0.0
    efface: bool = False
    rempli: bool = False


class Travaux:
    def __init__(self, attente: Attente, fabriquer_ecoute: Callable[[Fiche], object],
                 reglages: Callable[[], Reglages], rediger_consultation: Callable[[Consultation], dict],
                 horloge: Callable[[], float] = time.time,
                 executer: Callable[[Callable[[], None]], None] | None = None,
                 boucle_ecoute: bool = True) -> None:
        self.attente, self.fabriquer_ecoute, self.reglages = attente, fabriquer_ecoute, reglages
        self.rediger_consultation, self.horloge = rediger_consultation, horloge
        self.executer = executer or (lambda f: threading.Thread(target=f, daemon=True).start())
        self.boucle_ecoute = boucle_ecoute
        self._travaux: dict[str, Travail] = {}
        self._verrou = threading.RLock()
        self._recharger()

    # --- persistance (chiffrée, sans noms) -------------------------------------------------

    def _recharger(self) -> None:
        for ident in self.attente.lister():
            d = self.attente.lire(ident)
            if not d:
                continue
            try:
                c = depuis_dict(d["consultation"])
            except (KeyError, ValueError):
                self.attente.retirer(ident)
                continue
            self._travaux[ident] = Travail(
                id=ident, cle=d.get("cle", ""), fiche=c.fiche, noms=NomsPrives(),
                place_anamnese=c.place_anamnese, place_clinique=c.place_clinique,
                cree_le=float(d.get("depose_le", self.horloge())), etat=d.get("etat", "attente"),
                message=d.get("message", ""), resultat=d.get("resultat"), consultation=c,
                avertissements=tuple(d.get("avertissements", ())), rempli=bool(d.get("rempli")))

    def _sauver(self, t: Travail) -> None:
        with self._verrou:                  # jamais après un effacement
            if t.efface or self._travaux.get(t.id) is not t:
                return
            self.attente.deposer(t.id, {"cle": t.cle, "etat": t.etat, "message": t.message,
                                        "consultation": vers_dict(t.consultation),
                                        "avertissements": list(t.avertissements),
                                        "resultat": t.resultat, "rempli": t.rempli})

    def _changer(self, t: Travail, etat: str, message: str) -> bool:
        with self._verrou:
            if t.efface:
                return False
            t.etat, t.message = etat, message
            return True

    # --- écoute -----------------------------------------------------------------------------

    def demarrer(self, fiche: Fiche, noms: NomsPrives, cle: str, place_anamnese: int,
                 place_clinique: int) -> str:
        with self._verrou:
            if self.ecoute_active() is not None:
                raise ErreurMoteur("Une écoute est déjà en cours sur ce poste : terminez-la "
                                   "ou effacez-la d'abord.")
            ecoute = self.fabriquer_ecoute(fiche)
            ecoute.demarrer()
            maintenant = self.horloge()
            t = Travail(id=secrets.token_hex(16), cle=cle, fiche=fiche, noms=noms,
                        place_anamnese=place_anamnese, place_clinique=place_clinique,
                        cree_le=maintenant, ecoute=ecoute, dernier_contact=maintenant)
            self._travaux[t.id] = t
        if self.boucle_ecoute:
            self.executer(lambda: self._boucle(t))
        return t.id

    def _arreter(self, t: Travail, etat: str, message: str) -> None:
        ecoute = t.ecoute
        if self._changer(t, etat, message):
            t.ecoute = None
        if ecoute is not None:
            try:
                ecoute.annuler()
            except Exception as e:
                journal.error("Arrêt du micro : %s", type(e).__name__)

    def _avancer(self, t: Travail) -> None:
        if t.etat != "ecoute" or t.ecoute is None:
            return
        try:
            t.ecoute.avancer()
        except ErreurMoteur as e:          # par exemple modèle en cours de téléchargement
            t.message = e.message
        except Exception as e:
            journal.error("Écoute : %s", type(e).__name__)
            self._arreter(t, "erreur", f"La transcription a échoué ({type(e).__name__}) : "
                                       f"l'écoute est arrêtée. {RIEN_ENVOYE}")

    def avancer_ecoutes(self) -> None:
        with self._verrou:
            en_cours = [t for t in self._travaux.values() if t.etat == "ecoute"]
        for t in en_cours:
            self._avancer(t)

    def surveiller(self) -> None:
        maintenant = self.horloge()
        with self._verrou:
            en_cours = [t for t in self._travaux.values() if t.etat == "ecoute"]
        for t in en_cours:
            if maintenant - t.dernier_contact > BAIL_S:
                self._arreter(t, "interrompue", "Écoute arrêtée : la page VetoPartner ne donnait "
                                                f"plus de nouvelles (onglet fermé ?). {RIEN_ENVOYE}")
            elif maintenant - t.cree_le > DUREE_MAX_ECOUTE_S:
                self._arreter(t, "interrompue", f"Écoute arrêtée au bout de 3 heures. {RIEN_ENVOYE}")

    def _boucle(self, t: Travail) -> None:
        while t.etat == "ecoute" and not t.efface:
            self._avancer(t)
            self.surveiller()
            time.sleep(PAUSE_ECOUTE_S)

    def ecoute_active(self) -> dict | None:
        with self._verrou:
            for t in self._travaux.values():
                if t.etat == "ecoute":
                    return {"id": t.id, "cle": t.cle}
        return None

    def ecoute_en_cours(self) -> bool:
        return self.ecoute_active() is not None

    # --- fin, rédaction, nouvel essai ---------------------------------------------------------

    def terminer(self, ident: str) -> None:
        with self._verrou:
            t = self._travaux.get(ident)
            if t is None or t.etat != "ecoute":
                raise ErreurMoteur("Aucune écoute en cours pour cette consultation.")
            t.etat, t.message = "transcription", "Transcription de la fin de la consultation…"
        self.executer(lambda: self._finir(t))

    def _consultation(self, t: Travail, phrases) -> Consultation:
        r = self.reglages()
        ref = reference([p.niveau_db for p in phrases], r.niveau_reference_db)
        segments = tuple(Segment(classer_phrase(p, ref, r.micro_porte), p.texte)
                         for p in phrases if p.texte.strip())
        return Consultation(fiche=t.fiche, segments=segments, noms=t.noms,
                            place_anamnese=t.place_anamnese, place_clinique=t.place_clinique)

    def _finir(self, t: Travail) -> None:
        try:
            c = self._consultation(t, t.ecoute.terminer())
        except ErreurMoteur as e:
            self._arreter(t, "erreur", f"{e.message} {RIEN_ENVOYE}")
            return
        except Exception as e:
            journal.error("Fin de transcription : %s", type(e).__name__)
            self._arreter(t, "erreur", f"La transcription de la fin a échoué ({type(e).__name__}). "
                                       f"{RIEN_ENVOYE}")
            return
        t.ecoute = None
        propre, avertissements = anonymiser(c)
        t.consultation, t.avertissements, t.noms = propre, avertissements, NomsPrives()
        self._rediger(t, c)

    def _rediger(self, t: Travail, c: Consultation) -> None:
        if not self._changer(t, "redaction", "Rédaction par ChatGPT…"):
            return
        try:
            resultat = self.rediger_consultation(c)
        except Exception as e:
            message = e.message if isinstance(e, ErreurMoteur) else "Rédaction impossible pour le moment."
            if not isinstance(e, ErreurMoteur):
                journal.error("Rédaction : %s", type(e).__name__)
            if self._changer(t, "attente", f"{message} Nouvel essai automatique toutes les "
                                           "5 minutes (24 h au plus)."):
                self._sauver(t)
            return
        if t.avertissements and c.noms == NomsPrives():
            prec = [{"champ": "general", "extrait": "", "raison": a} for a in t.avertissements]
            resultat = dict(resultat, doutes=prec + [d for d in resultat.get("doutes", [])
                                                      if d not in prec])
        with self._verrou:
            if t.efface:
                return
            t.resultat = resultat
            t.etat, t.message = "pret", "Compte rendu prêt : à relire."
        self._sauver(t)

    def reessayer(self) -> None:
        with self._verrou:
            en_attente = [t for t in self._travaux.values() if t.etat == "attente"]
        for t in en_attente:
            self._rediger(t, t.consultation)

    # --- consultation, effacement -----------------------------------------------------------

    def etat(self, ident: str) -> dict | None:
        with self._verrou:
            t = self._travaux.get(ident)
            if t is None:
                return None
            t.dernier_contact = self.horloge()      # la page est là : le bail est renouvelé
            d = {"id": t.id, "cle": t.cle, "etat": t.etat, "message": t.message,
                 "alerte": getattr(t.ecoute, "alerte", None),
                 "retard_s": round(getattr(t.ecoute, "retard_s", 0.0), 1),
                 "cree_le": t.cree_le, "rempli": t.rempli}
            if t.resultat is not None:
                d["resultat"] = t.resultat
        return d

    def lister(self, cle: str) -> list[dict]:
        with self._verrou:
            idents = [t.id for t in self._travaux.values() if t.cle == cle]
        return [e for e in (self.etat(i) for i in idents) if e is not None]

    def marquer_rempli(self, ident: str) -> None:
        with self._verrou:
            t = self._travaux.get(ident)
            if t is None:
                raise ErreurMoteur("Consultation introuvable.")
            t.rempli = True
        if t.consultation is not None:
            self._sauver(t)

    def effacer(self, ident: str) -> None:
        with self._verrou:
            t = self._travaux.pop(ident, None)
            if t is not None:
                t.efface, t.etat = True, "efface"
        if t is not None and t.ecoute is not None:
            try:
                t.ecoute.annuler()
            except Exception as e:
                journal.error("Arrêt du micro : %s", type(e).__name__)
            t.ecoute = None
        try:
            self.attente.retirer(ident)
        except ValueError:
            pass

    def purger(self) -> None:
        limite = self.horloge() - DUREE_MAX_S
        with self._verrou:
            vieux = [i for i, t in self._travaux.items() if t.cree_le < limite]
        for i in vieux:
            self.effacer(i)
        self.attente.purger()
