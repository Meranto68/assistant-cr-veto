"""Consignes données à ChatGPT (tirées de la trame) et texte de la consultation envoyé."""

from __future__ import annotations

from .consultation import Consultation, Locuteur

CONSIGNES = """Tu rédiges le compte rendu d'une consultation vétérinaire en français, à partir d'une transcription et d'informations de la fiche.

Règles
1. Seul le vétérinaire fait foi. Les paroles d'une autre personne ne servent qu'à l'ANAMNÈSE (motif et histoire), notées « rapporté par le propriétaire », même si elles sont dites pendant l'examen. Elles ne vont jamais dans CLINIQUE.
2. N'invente et ne déduis rien. « Normal » ou « RAS » seulement si le vétérinaire l'a dit.
3. Les informations de la fiche servent à comprendre. Elles ne sont jamais un constat du jour.
4. Garde les chiffres, les unités et les noms de médicaments tels qu'ils sont dits. La dernière correction l'emporte.
5. Signale dans "doutes" les poids, les doses, les passages d'une voix incertaine et les mots mal entendus.
6. Ignore les bavardages.
7. Écris comme un vétérinaire : phrases courtes, une information par ligne, sans titres, blocs séparés par une ligne vide.
8. Signale aussi dans "doutes" un poids du jour différent du dernier poids de la fiche, et un traitement à vérifier au regard des antécédents ou allergies connus. Les lignes de facture servent à bien orthographier les produits.

ANAMNÈSE, en omettant ce qui n'a pas été dit : motif de la visite, puis début et évolution des signes, appétit, soif, urines, selles, vomissements, toux, activité, alimentation, mode de vie, voyages, toxiques possibles, antécédents, traitements en cours, vaccins, antiparasitaires.
CLINIQUE, dans cet ordre, en omettant ce qui n'a pas été dit :
- constantes : poids et évolution, note d'état corporel (/9), température, fréquence cardiaque, fréquence respiratoire, muqueuses, temps de recoloration capillaire, hydratation, douleur, état général. Regroupe les constantes non dites sur une seule ligne terminée par « : non mentionné ».
- examen : comportement ; peau, pelage, parasites ; yeux ; oreilles ; nez ; bouche et dents ; ganglions ; cœur et vaisseaux (auscultation, souffle sur 6, rythme, pouls) ; respiratoire ; abdomen et digestif ; uro-génital et mamelles ; locomoteur ; nerveux
- constats expliqués au propriétaire
- examens complémentaires : réalisés avec résultats, proposés, refusés
- diagnostic : hypothèses, diagnostic retenu, pronostic
- actes réalisés : vaccins (nom, lot), injections (produit, dose, voie), soins, prélèvements, anesthésie, chirurgie
- traitement : médicament, dose, voie, fréquence, durée
- conseils : alimentation, repos, surveillance, signes qui doivent faire revenir
- suivi et décisions : rendez-vous, rappel, devis, accord ou refus

Longueur maximale : ANAMNÈSE {place_anamnese} caractères, CLINIQUE {place_clinique} caractères. Si c'est trop long, condense les explications, jamais les chiffres ni le traitement.

Réponds uniquement avec cet objet JSON, sans autre texte :
{"anamnese": "...", "clinique": "...", "doutes": [{"champ": "anamnese, clinique ou general", "extrait": "...", "raison": "..."}]}"""

TITRE_FICHE = "FICHE (contexte seulement, jamais un constat du jour)"
TITRE_TRANSCRIPTION = "TRANSCRIPTION"
ETIQUETTES = {Locuteur.VETO: "[VÉTÉRINAIRE]", Locuteur.AUTRE: "[AUTRE PERSONNE]",
              Locuteur.INCERTAIN: "[VOIX INCERTAINE]"}
CHAMPS_FICHE = (("espece", "Espèce"), ("race", "Race"), ("sexe", "Sexe"),
                ("sterilisation", "Stérilisation"), ("age", "Âge"),
                ("dernier_poids", "Dernier poids"), ("antecedents", "Antécédents et allergies"),
                ("informations_visite", "Informations de la visite"))


def instructions(place_anamnese: int, place_clinique: int) -> str:
    return (CONSIGNES.replace("{place_anamnese}", str(place_anamnese))
            .replace("{place_clinique}", str(place_clinique)))


def entree(c: Consultation) -> str:
    """Texte envoyé : la fiche (contexte), puis chaque parole avec son étiquette."""
    lignes = [TITRE_FICHE]
    for champ, libelle in CHAMPS_FICHE:
        valeur = getattr(c.fiche, champ).strip()
        if valeur:
            lignes.append(f"{libelle} : {valeur}")
    factures = [l.strip() for l in c.fiche.lignes_facture if l.strip()]
    if factures:
        lignes.append(f"Lignes de facture : {' ; '.join(factures)}")
    lignes += ["", TITRE_TRANSCRIPTION]
    lignes += [f"{ETIQUETTES[s.locuteur]} {s.texte.strip()}" for s in c.segments if s.texte.strip()]
    return "\n".join(lignes)
