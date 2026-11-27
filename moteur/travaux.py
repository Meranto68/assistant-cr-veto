"""Consultations en cours : écoute → transcription → rédaction → résultat → effacement."""

from __future__ import annotations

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
from .locuteurs import classer, reference
from .reglages import Reglages
from .vocabulaire import mots_douteux

PAUSE_ECOUTE_S = 1.0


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
    etat: str = "ecoute"             # ecoute, transcription, redaction, attente, pret, erreur
    message: str = ""
    ecoute: object | None = None
    resultat: dict | None = None
    consultation: Consultation | None = None     # anonymisée, gardée pour un nouvel essai
    avertissements: tuple[str, ...] = field(default_factory=tuple)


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
                avertissements=tuple(d.get("avertissements", ())))

    def _sauver(self, t: Travail) -> None:
        self.attente.deposer(t.id, {"cle": t.cle, "etat": t.etat, "message": t.message,
                                    "consultation": vers_dict(t.consultation),
                                    "avertissements": list(t.avertissements),
                                    "resultat": t.resultat})

    # --- cycle d'une consultation -------------------------------------------------------------

    def demarrer(self, fiche: Fiche, noms: NomsPrives, cle: str, place_anamnese: int,
                 place_clinique: int) -> str:
        with self._verrou:
            if any(t.etat == "ecoute" for t in self._travaux.values()):
                raise ErreurMoteur("Une écoute est déjà en cours sur ce poste : terminez-la "
                                   "ou effacez-la d'abord.")
            ecoute = self.fabriquer_ecoute(fiche)
            ecoute.demarrer()
            t = Travail(id=secrets.token_hex(16), cle=cle, fiche=fiche, noms=noms,
                        place_anamnese=place_anamnese, place_clinique=place_clinique,
                        cree_le=self.horloge(), ecoute=ecoute)
            self._travaux[t.id] = t
        if self.boucle_ecoute:
            self.executer(lambda: self._boucle(t))
        return t.id

    def _boucle(self, t: Travail) -> None:
        while t.etat == "ecoute":
            try:
                t.ecoute.avancer()
            except ErreurMoteur as e:
                t.message = e.message
            time.sleep(PAUSE_ECOUTE_S)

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
        segments = tuple(Segment(classer(p.niveau_db, ref, r.micro_porte), p.texte)
                         for p in phrases if p.texte.strip())
        return Consultation(fiche=t.fiche, segments=segments, noms=t.noms,
                            place_anamnese=t.place_anamnese, place_clinique=t.place_clinique)

    def _finir(self, t: Travail) -> None:
        try:
            c = self._consultation(t, t.ecoute.terminer())
        except ErreurMoteur as e:
            t.etat, t.message = "erreur", e.message
            return
        t.ecoute = None
        propre, avertissements = anonymiser(c)
        t.consultation, t.avertissements, t.noms = propre, avertissements, NomsPrives()
        self._rediger(t, c)

    def _rediger(self, t: Travail, c: Consultation) -> None:
        t.etat, t.message = "redaction", "Rédaction par ChatGPT…"
        try:
            resultat = self.rediger_consultation(c)
        except ErreurMoteur as e:
            t.etat = "attente"
            t.message = f"{e.message} Nouvel essai automatique toutes les 5 minutes (24 h au plus)."
            self._sauver(t)
            return
        if t.avertissements and c.noms == NomsPrives():
            prec = [{"champ": "general", "extrait": "", "raison": a} for a in t.avertissements]
            resultat = dict(resultat, doutes=prec + [d for d in resultat.get("doutes", [])
                                                      if d not in prec])
        t.etat, t.message, t.resultat = "pret", "Compte rendu prêt : à relire.", resultat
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
        d = {"id": t.id, "cle": t.cle, "etat": t.etat, "message": t.message,
             "alerte": getattr(t.ecoute, "alerte", None),
             "retard_s": round(getattr(t.ecoute, "retard_s", 0.0), 1)}
        if t.resultat is not None:
            d["resultat"] = t.resultat
        return d

    def lister(self, cle: str) -> list[dict]:
        with self._verrou:
            idents = [t.id for t in self._travaux.values() if t.cle == cle]
        return [self.etat(i) for i in idents]

    def effacer(self, ident: str) -> None:
        with self._verrou:
            t = self._travaux.pop(ident, None)
        if t is not None and t.ecoute is not None:
            t.ecoute.annuler()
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

    def ecoute_en_cours(self) -> bool:
        with self._verrou:
            return any(t.etat == "ecoute" for t in self._travaux.values())
