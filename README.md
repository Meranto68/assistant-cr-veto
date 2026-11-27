# Assistant de compte rendu vétérinaire

Outil qui rédige les champs « Anamnèse » et « Clinique » d'une consultation vétérinaire dans VetoPartner, à partir de ce qui est dit pendant la consultation, avec un compte ChatGPT connecté (sans clé API).

Ce dépôt contient pour l'instant le **lot 1 : le moteur de rédaction**. Il part d'une consultation déjà écrite (qui parle, ce qui est dit, informations de la fiche) et ne touche ni au micro ni à VetoPartner.

- Conception : [docs/superpowers/specs/2026-11-27-compte-rendu-vetopartner-design.md](docs/superpowers/specs/2026-11-27-compte-rendu-vetopartner-design.md)
- Trame du compte rendu : [docs/superpowers/specs/2026-11-27-trame-compte-rendu.md](docs/superpowers/specs/2026-11-27-trame-compte-rendu.md)
- Plan du lot 1 : [docs/superpowers/plans/2026-11-27-lot1-moteur-redaction.md](docs/superpowers/plans/2026-11-27-lot1-moteur-redaction.md)

**Aucune donnée réelle de client ou de patient ne doit être ajoutée à ce dépôt.**

## Installation pour le développement

```bash
python -m venv .venv
. .venv/bin/activate          # sous Windows : .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## Connexion à ChatGPT

Il faut un abonnement ChatGPT **Plus ou Pro** : seuls ces abonnés peuvent utiliser leur abonnement depuis une autre application. Aucune clé API n'est utilisée.

```bash
python -m moteur connexion          # ouvre le navigateur, puis revient tout seul
python -m moteur connexion --coller # Codespaces ou autre machine : coller l'adresse de retour
python -m moteur bonjour            # essai : ChatGPT répond une phrase
python -m moteur modeles            # modèles disponibles pour ce compte
python -m moteur deconnexion        # se déconnecter (--oublier pour changer de compte)
```

Avec `--coller`, la page de fin de connexion ne s'affiche pas (« impossible d'accéder au site ») : c'est normal. Copiez l'adresse complète de cette page et collez-la dans le terminal.

Avant toute utilisation réelle :

- désactiver l'utilisation des échanges pour l'entraînement dans ChatGPT, Paramètres, Gestion des données ;
- **un compte ChatGPT pour une seule personne** : les conditions d'OpenAI interdisent de partager son compte ;
- prévenir les propriétaires et faire valider l'usage par le cabinet et son référent RGPD.

## Rédiger un compte rendu (essai sur consultation écrite)

```bash
python -m moteur rediger exemples/01_otite.json
python -m moteur rediger exemples/03_pieges.json --modele <slug>
```

Le moteur affiche l'Anamnèse et la Clinique (avec le nombre de caractères utilisés sur la place disponible), puis la liste **À VÉRIFIER** : passages signalés par ChatGPT et par les contrôles automatiques (chiffre dit par une autre personne ou par une voix incertaine, chiffre introuvable, poids ou dose, « normal » non dit, ligne qui semble venir du propriétaire, texte trop long). Rien n'est écrit sur le disque. La grille de relecture est dans [docs/essais.md](docs/essais.md).

Format d'une consultation (fichier JSON, voir `exemples/`) :

```json
{
  "fiche": {"espece": "chien", "race": "", "sexe": "", "sterilisation": "", "age": "",
            "dernier_poids": "", "antecedents": "", "informations_visite": "",
            "lignes_facture": []},
  "segments": [{"locuteur": "VETO", "texte": "..."},
               {"locuteur": "AUTRE", "texte": "..."},
               {"locuteur": "INCERTAIN", "texte": "..."}],
  "noms": {"animal": [], "proprietaire": [], "veterinaire": []},
  "place_anamnese": 3000,
  "place_clinique": 3000
}
```

Les noms listés dans `noms`, les numéros d'identification (15 chiffres), les téléphones et les prix sont retirés avant l'envoi. Ce retrait n'est pas garanti : un nom absent de la liste peut passer.

Les jetons de connexion sont rangés dans le dossier de données du poste (`%LOCALAPPDATA%\AssistantCRVeto` sous Windows, chiffrés pour la session ; `~/.local/share/assistant-cr-veto` ailleurs, lisibles par le seul utilisateur), jamais dans le dépôt. La variable `MOTEUR_DONNEES` permet de choisir un autre dossier.
