# Assistant de compte rendu vétérinaire

Outil qui rédige les champs « Anamnèse » et « Clinique » d'une consultation vétérinaire dans VetoPartner, à partir de ce qui est dit pendant la consultation, avec un compte ChatGPT connecté (sans clé API).

Trois éléments :

- **le moteur** (`moteur/`), qui tourne sur le PC Windows : micro, transcription sur le PC (faster-whisper), tri vétérinaire / autre personne, retrait des noms, rédaction par ChatGPT, contrôles, file d'attente chiffrée de 24 h ;
- **l'extension Chrome et Edge** (`extension/`) : panneau sur la page VetoPartner (Démarrer, Terminer, À vérifier, remplissage, effacement après « Valider ») et réglages ;
- **l'installateur Windows** (`installateur/`), construit automatiquement par GitHub Actions.

## Installer sur un PC de la clinique

1. Téléchargez `AssistantCRVeto-Setup-….exe` dans les [Releases](https://github.com/Meranto68/assistant-cr-veto/releases) et lancez-le (pas besoin d'être administrateur). Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur *Informations complémentaires* puis *Exécuter quand même*.
2. Suivez l'aide qui s'ouvre à la fin : installer l'extension (mode développeur de Chrome ou Edge), se connecter à ChatGPT, choisir et essayer le micro, puis apprendre la page VetoPartner.

## Documents

- Conception : [docs/superpowers/specs/2026-11-27-compte-rendu-vetopartner-design.md](docs/superpowers/specs/2026-11-27-compte-rendu-vetopartner-design.md)
- Trame du compte rendu : [docs/superpowers/specs/2026-11-27-trame-compte-rendu.md](docs/superpowers/specs/2026-11-27-trame-compte-rendu.md)
- Plans : [lot 1](docs/superpowers/plans/2026-11-27-lot1-moteur-redaction.md), [lots 2 à 4](docs/superpowers/plans/2026-11-27-lots2-4-jusqua-exe.md)

**Aucune donnée réelle de client ou de patient ne doit être ajoutée à ce dépôt.**

## Installation pour le développement

```bash
python -m venv .venv
. .venv/bin/activate          # sous Windows : .venv\Scripts\activate
pip install -e ".[dev]"
pytest
cd tests_extension && npm ci && npm test    # tests de l'extension (Node 22)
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
