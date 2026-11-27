"""Contrôles automatiques du compte rendu : ce qui doit être relu par le vétérinaire.

Les contrôles comparent le compte rendu à ce qui a été dit. Les informations de la
fiche ne comptent jamais comme une parole du jour. Ce sont des garde-fous : ils
signalent, ils ne garantissent rien, et la relecture du vétérinaire reste obligatoire.
"""

from __future__ import annotations

import re
import unicodedata

from text_to_num import alpha2digit

from .compte_rendu import CompteRendu, Doute, longueur
from .consultation import Consultation, Locuteur

AUCUN_VETO = "Aucune parole identifiée comme venant du vétérinaire"
VOIX_INCERTAINE = "Chiffre dit par une voix incertaine"
AUTRE_PERSONNE = "Chiffre dit par une autre personne"
INTROUVABLE = "Chiffre introuvable dans l'enregistrement"
VALEUR_DIFFERENTE = "Valeur différente de celle dite par le vétérinaire"
POIDS_OU_DOSE = "Poids ou dose : à vérifier"
NORMAL_NON_DIT = "« Normal » non dit par le vétérinaire"
SEMBLE_AUTRE = "Semble venir d'une autre personne"

DENOMINATEURS = frozenset({"4", "5", "6", "9", "10"})
PART_AUTRE_MIN = 0.6
MOTS_MIN = 3
ENTENDUS_MIN = 1
LETTRES_MIN = 4
RACINE = 4                      # mots comparés sur leurs 4 premières lettres (vomit, vomissements)
FENETRE_MAX = 60
MOTS_VIDES = frozenset({"dans", "avec", "pour", "depuis", "plus", "sans", "mais", "tres", "elle",
                        "elles", "nous", "vous", "leur", "leurs", "cette", "tout", "tous",
                        "fait", "etre", "avoir", "sont", "etait", "donc", "alors", "aussi",
                        "comme", "quand"})
MOTS_NORMAL = frozenset({"normal", "normale", "normaux", "normales", "rien", "signaler", "ras"})

_PETITS = r"une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|demi|quart"
_NOMBRE = re.compile(r"\d+(?:[.,]\d+)?")
_PAIRE = re.compile(r"(?<![\d])(?<![\d][.,])(\d+) (\d)(?!\d)(?![.,]\d)")
_UNITE = re.compile(
    r"(?:\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?|[½¼¾]|(?<![^\W\d_])(?:" + _PETITS + r"))"
    r"(?:\s*-\s*|\s+de\s+|\s+d'|\s*)"
    r"(?:kilogrammes?|kilos?|kg|milligrammes?|mg|microgrammes?|µg|mcg|grammes?|g|millilitres?|"
    r"ml|cc|UI|unités?|%|comprimés?|cp|gélules?|capsules?|gouttes?|pipettes?|sachets?|doses?|"
    r"bouffées?|pressions?|pulvérisations?|applications?|cuillères?|mesures?|ampoules?|"
    r"flacons?)(?![^\W\d_])",
    re.IGNORECASE)
_POSOLOGIE = re.compile(
    r"(?:\d+|" + _PETITS + r")\s*fois\s*(?:par|/)|pendant\s+(?:\d+|" + _PETITS + r")"
    r"|toutes\s+les\s+(?:\d+|" + _PETITS + r"|douze)|matin\s+et\s+soir|\d\s*x\s*/\s*j")
_POIDS = re.compile(r"(?<![^\W\d_])poids(?![^\W\d_])")
_NORMAL = re.compile(r"(?<![^\W\d_])(?:normal|normale|normaux|normales|rien a signaler)"
                     r"(?![^\W\d_])")
_RAS = re.compile(r"(?<![^\W\d_])RAS(?![^\W\d_])")

# Constantes : le mot qui précède le chiffre (texte plié : sans accents ni majuscules).
_CONSTANTES = {
    "temperature": r"temperature|temp|t(?=\s*:?\s*\d)",
    "fc": r"fc|frequence cardiaque|rythme cardiaque",
    "fr": r"fr|frequence respiratoire",
    "nec": r"nec|note d'etat corporel|etat corporel",
    "trc": r"trc|temps de recoloration(?: capillaire)?",
    "poids": r"poids|pese|pesee|balance",
}
_MOT_CLE = re.compile("|".join(
    rf"(?P<{nom}>(?<![^\W\d_])(?:{motif})(?![^\W\d_]))" for nom, motif in _CONSTANTES.items()))
_COUPURE = re.compile(r"\.(?!\d)|;|\n")
_VALEUR = re.compile(r"(?<![\d.,])(\d+)(?:[.,](\d+))?")

# Unités : le mot qui suit le chiffre.
_FAMILLES = {
    "kg": r"kilogrammes?|kilos?|kg",
    "g": r"grammes?|g",
    "mg": r"milligrammes?|mg",
    "ml": r"millilitres?|ml",
    "jours": r"jours?|j",
    "semaines": r"semaines?|sem",
    "mois": r"mois",
    "heures": r"heures?|h",
    "minutes": r"minutes?|min",
    "fois": r"fois",
}
_NOMBRE_UNITE = re.compile(
    r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:" + "|".join(
        rf"(?P<{nom}>{motif})" for nom, motif in _FAMILLES.items()) + r")(?![^\W\d_])")


def _chiffres(texte: str) -> str:
    """Paroles : tous les nombres dits deviennent des chiffres (« une fois » → 1 fois)."""
    return alpha2digit(texte, "fr", threshold=0)


def _chiffres_rapport(texte: str) -> str:
    """Compte rendu : seuil par défaut, pour ne pas prendre l'article « un » pour un chiffre."""
    return alpha2digit(texte, "fr")


def _normaliser_nombre(brut: str) -> str:
    entier, _, decimales = brut.replace(",", ".").partition(".")
    entier = entier.lstrip("0") or "0"
    decimales = decimales.rstrip("0")
    return f"{entier}.{decimales}" if decimales else entier


def _plier(texte: str) -> str:
    decompose = unicodedata.normalize("NFD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


def _fusionner_paires(texte: str) -> str:
    """« 38 6 » (dit « trente-huit six ») devient « 38,6 »."""
    return _PAIRE.sub(r"\1,\2", texte)


def nombres(texte: str) -> set[str]:
    """Nombres dits ou écrits, normalisés (point décimal, sans zéro inutile)."""
    converti = _chiffres(texte)
    resultat = {_normaliser_nombre(m) for m in _NOMBRE.findall(converti)}
    for m in _PAIRE.finditer(converti):         # « trente-huit six » → 38.6
        resultat.add(_normaliser_nombre(f"{m.group(1)}.{m.group(2)}"))
    return resultat


def _nombres_controles(ligne: str) -> list[str]:
    """Nombres d'une ligne du compte rendu, sans le dénominateur d'une échelle (5/9)."""
    converti = _chiffres_rapport(ligne)
    resultat = []
    for m in _NOMBRE.finditer(converti):
        valeur = _normaliser_nombre(m.group())
        if converti[:m.start()].rstrip().endswith("/") and valeur in DENOMINATEURS:
            continue
        resultat.append(valeur)
    return resultat


def _valeurs(fenetre: str) -> list[str]:
    return [_normaliser_nombre(m.group(1) + ("." + m.group(2) if m.group(2) else ""))
            for m in _VALEUR.finditer(fenetre)]


def _fenetres(texte_plie: str) -> list[tuple[str, list[str]]]:
    """(constante, valeurs qui suivent son mot-clé jusqu'au mot-clé ou à la phrase suivante)."""
    trouves = list(_MOT_CLE.finditer(texte_plie))
    resultat = []
    for i, m in enumerate(trouves):
        fin = trouves[i + 1].start() if i + 1 < len(trouves) else len(texte_plie)
        fenetre = texte_plie[m.end():fin]
        coupure = _COUPURE.search(fenetre)
        if coupure:
            fenetre = fenetre[:coupure.start()]
        resultat.append((m.lastgroup, _valeurs(fenetre[:FENETRE_MAX])))
    return resultat


def _paires_unites(texte_plie: str) -> list[tuple[str, str]]:
    return [(_normaliser_nombre(m.group(1)), m.lastgroup)
            for m in _NOMBRE_UNITE.finditer(texte_plie)]


def _racines(texte: str) -> set[str]:
    return {m[:RACINE] for m in re.findall(r"[^\W\d_]+", _plier(texte))
            if len(m) >= LETTRES_MIN and m not in MOTS_VIDES}


def _dit_normal(texte: str) -> bool:
    return bool(_NORMAL.search(_plier(texte)) or _RAS.search(texte))


class _Paroles:
    def __init__(self, c: Consultation) -> None:
        def reunir(locuteur: Locuteur) -> str:
            return "\n".join(s.texte for s in c.segments if s.locuteur is locuteur)

        self.veto = reunir(Locuteur.VETO)
        self.autre = reunir(Locuteur.AUTRE)
        self.incertain = reunir(Locuteur.INCERTAIN)
        self.n_veto, self.n_autre, self.n_incertain = (
            nombres(self.veto), nombres(self.autre), nombres(self.incertain))
        self.r_veto, self.r_autre = _racines(self.veto), _racines(self.autre)

        veto_plie = _plier(_fusionner_paires(_chiffres(self.veto)))
        self.constantes: dict[str, set[str]] = {}
        for nom, valeurs in _fenetres(veto_plie):
            if valeurs:                          # la dernière valeur dite l'emporte
                self.constantes.setdefault(nom, set()).add(valeurs[-1])
        self.unites = set(_paires_unites(veto_plie))

        # « Normal » n'est accepté que pour ce que le vétérinaire a dit normal, dans la même
        # proposition (« auscultation cardiaque normale »).
        self.normal_dit: list[set[str]] = []
        for s in c.segments:
            if s.locuteur is Locuteur.VETO:
                for proposition in re.split(r"[,.;:\n]", s.texte):
                    if _dit_normal(proposition):
                        self.normal_dit.append(_racines(proposition) - _RACINES_NORMAL)


_RACINES_NORMAL = {m[:RACINE] for m in MOTS_NORMAL}


def _verifier_contexte(ligne: str, p: _Paroles, deja: set[str], ajouter) -> None:
    """Chiffre dit par le vétérinaire, mais pas pour cette constante ou avec cette unité."""
    for nom, valeurs in _fenetres(_plier(_chiffres_rapport(ligne))):
        attendues = p.constantes.get(nom)
        if valeurs and attendues and valeurs[0] not in attendues and valeurs[0] not in deja:
            ajouter(VALEUR_DIFFERENTE)
    for valeur, famille in _paires_unites(_plier(_fusionner_paires(_chiffres(ligne)))):
        if (valeur, famille) not in p.unites and valeur not in deja:
            ajouter(VALEUR_DIFFERENTE)


def _normal_justifie(ligne: str, p: _Paroles) -> bool:
    contenu = _racines(ligne) - _RACINES_NORMAL
    return any(contenu & dit for dit in p.normal_dit)


def _raisons_ligne(ligne: str, champ: str, p: _Paroles) -> list[str]:
    raisons: list[str] = []

    def ajouter(raison: str) -> None:
        if raison not in raisons:
            raisons.append(raison)

    signales: set[str] = set()
    for n in _nombres_controles(ligne):
        if champ == "clinique":
            if n in p.n_veto:
                continue
            signales.add(n)
            if n in p.n_incertain:
                ajouter(VOIX_INCERTAINE)
            elif n in p.n_autre:
                ajouter(AUTRE_PERSONNE)
            else:
                ajouter(INTROUVABLE)
        elif n not in p.n_veto | p.n_autre | p.n_incertain:
            ajouter(INTROUVABLE)

    if champ == "clinique":
        _verifier_contexte(ligne, p, signales, ajouter)

    rapport = _chiffres_rapport(ligne)
    if (_UNITE.search(rapport) or _POSOLOGIE.search(_plier(rapport))
            or (champ == "clinique" and _POIDS.search(_plier(ligne)))):
        ajouter(POIDS_OU_DOSE)

    if champ == "clinique":
        if _dit_normal(ligne) and not _normal_justifie(ligne, p):
            ajouter(NORMAL_NON_DIT)
        if "non mentionne" not in _plier(ligne):
            racines = _racines(ligne)
            entendues = [r for r in racines if r in p.r_autre or r in p.r_veto]
            if len(racines) >= MOTS_MIN and len(entendues) >= ENTENDUS_MIN:
                venues_d_autre = [r for r in entendues if r not in p.r_veto]
                if len(venues_d_autre) / len(entendues) >= PART_AUTRE_MIN:
                    ajouter(SEMBLE_AUTRE)
    return raisons


def controler(cr: CompteRendu, c: Consultation) -> tuple[Doute, ...]:
    """Un doute par ligne et par raison, avec la ligne comme extrait."""
    p = _Paroles(c)
    doutes: list[Doute] = []
    if not p.veto.strip():
        doutes.append(Doute("general", "", AUCUN_VETO))
    for champ, texte, place in (("anamnese", cr.anamnese, c.place_anamnese),
                                ("clinique", cr.clinique, c.place_clinique)):
        taille = longueur(texte)
        if taille > place:
            doutes.append(Doute(champ, "", f"Trop long : {taille} caractères pour {place} "
                                           "disponibles"))
        for ligne in texte.splitlines():
            if ligne.strip():
                doutes += [Doute(champ, ligne.strip(), r) for r in _raisons_ligne(ligne, champ, p)]
    return tuple(doutes)
