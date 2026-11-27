# Conception : assistant de compte rendu pour VetoPartner

27 novembre 2026 · validée pour la V1 · original : https://claude.ai/artifact/KzktFrEfiyqxqeNWejVDTf

## En bref

L'outil écoute la consultation et prépare les champs « Anamnèse » et « Clinique » de VetoPartner, que le vétérinaire relit avant de valider.

- **Besoin :** un compte rendu complet, avec le moins de manipulations possible.
- **Utilisateurs :** une personne par poste et deux salles de consultation, donc deux PC utilisables en même temps, avec un compte ChatGPT par personne.
- **Solution retenue :** une extension du navigateur et un petit programme sur le PC (le « moteur »), installés par un fichier .exe, avec connexion à un compte ChatGPT, sans clé API.
- **Taille :** c'est un projet, à construire par étapes.

Le contenu du compte rendu est décrit dans la [trame de compte rendu](2026-11-27-trame-compte-rendu.md).

## Objectifs et limites

La première version doit remplir les deux champs en trois gestes : Démarrer, Terminer, puis relire et Valider.

### Objectifs

- Un compte rendu fidèle à ce qui a été dit, selon les règles de la trame.
- Les champs « Anamnèse » et « Clinique » remplis, 3000 caractères maximum chacun.
- Un usage quotidien sans manipulation technique.
- Aucun fichier de consultation qui s'accumule sur le PC.
- Le choix du micro parmi ceux que le PC reconnaît.

### Pas dans la première version

- Micro du téléphone, pédale ou bouton physique.
- Empreinte vocale du vétérinaire.
- Lecture de l'historique de l'animal.
- Rappel d'oubli de facturation et résumé pour le propriétaire.
- Ordinateurs autres que Windows.

### Ce qui serait un échec

- Un texte inventé, ou une dose fausse non signalée.
- Un compte rendu écrit sur la mauvaise fiche.
- Une consultation validée sans relecture du véto.
- Une écoute lancée sans que le véto le sache.
- Plus de temps passé qu'avec la saisie à la main.

## Approches envisagées

L'extension avec un moteur sur le PC est retenue : elle a été validée, et c'est la plus automatique des solutions utilisant le compte IA.

| Approche | Avantage | Inconvénient |
| --- | --- | --- |
| Extension et moteur sur le PC (retenue) | Automatique, audio gardé sur le PC, compte ChatGPT de l'utilisateur | À développer et maintenir, PC assez puissant |
| Copier-coller assisté, avec n'importe quelle IA | Beaucoup plus simple, indépendant de la page VetoPartner | Plus de manipulations à chaque consultation |
| Abonnement à un service existant | Prêt à l'emploi | Payant, et ne passe pas par le compte ChatGPT |

## Déroulement d'une consultation

1. Le véto ouvre la page Prestation ; l'outil lit la fiche.
2. Le véto clique sur Démarrer ; un indicateur d'écoute reste visible.
3. La parole est transcrite au fil de l'eau sur le PC.
4. Le véto clique sur Terminer ; ChatGPT rédige le compte rendu.
5. Les champs sont remplis (ajout à la suite, jamais d'effacement) ; les passages douteux sont listés dans un volet.
6. Le véto relit et clique sur Valider ; le texte et le compte rendu sont effacés du PC.

Rien n'est validé sans le véto : l'outil remplit les champs, sans jamais cliquer sur « Valider ». Un texte déjà saisi n'est pas effacé, le compte rendu est ajouté à la suite.

## Les éléments à construire

| Élément | Rôle |
| --- | --- |
| Extension Chrome et Edge | Lit la fiche, affiche les boutons et l'indicateur d'écoute, remplit les champs, détecte la validation |
| Moteur sur le PC | Écoute, transcrit, distingue le véto (méthode décrite dans la trame), applique le vocabulaire et la trame, parle à ChatGPT, efface |
| Installateur .exe | Installe et désinstalle les deux, crée la tâche de démarrage |

Le vocabulaire réunit les médicaments de la [base publique de l'ANSES](https://www.data.gouv.fr/datasets/5549ff78c751df34c0190c78/), les produits du cabinet, une liste de termes validée par le véto et ses corrections. La transcription n'accepte qu'une courte liste d'amorçage ; la grande base sert surtout à repérer ensuite les mots douteux.

### Choix du micro

La source se choisit dans l'extension parmi les micros reconnus par le PC, avec un court essai. Le choix est gardé sur chaque PC et reste modifiable. Il faut indiquer si le micro est porté par le véto, car la reconnaissance de sa voix en dépend.

| Type de micro | Reconnaissance du véto | Résultat attendu |
| --- | --- | --- |
| Porté par le véto (cravate, casque) | Volume et sens des phrases | Le meilleur, à tester (conseillé) |
| Posé (table, PC, webcam) | Sens des phrases seulement | Moins fiable, plus de passages à vérifier |

## Installation et démarrage automatique

Un seul fichier .exe installe tout, mais Windows et le navigateur peuvent demander des confirmations.

### Ce que fait le .exe

- Il installe le moteur et son modèle de transcription.
- Il crée une tâche planifiée qui lance le moteur à l'ouverture de session Windows et le relance s'il s'arrête.
- Il déclare l'extension à Chrome et à Edge.
- Il fournit une désinstallation qui retire le programme, la tâche, la déclaration de l'extension et les données locales.

La tâche planifiée est préférée à un service Windows : le moteur tourne dans la session de l'utilisateur, avec son micro et sa connexion ChatGPT.

### Ce qui reste à la main, une fois par PC

1. Lancer le .exe avec les droits administrateur.
2. Accepter l'activation de l'extension dans le navigateur.
3. Se connecter à ChatGPT.
4. Choisir le micro et faire un court essai.

### Contraintes à connaître

- Sous Windows, Chrome n'accepte qu'une extension [venant du Chrome Web Store, que l'utilisateur doit activer](https://developer.chrome.com/docs/extensions/how-to/distribute/install-extensions). L'extension doit donc être publiée.
- Elle peut être [non répertoriée](https://developer.chrome.com/docs/webstore/cws-dashboard-distribution) : absente des recherches, installable avec son adresse, mais examinée par Google comme les autres.
- Edge sait [installer une extension du Chrome Web Store par le registre Windows](https://learn.microsoft.com/en-us/microsoft-edge/extensions/developer-guide/alternate-distribution-options). La confirmation demandée par Edge reste à tester.
- Un .exe non signé affiche [« Windows a protégé votre ordinateur »](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) ; il faut choisir « Exécuter quand même ». Le Contrôle intelligent des applications de Windows 11 peut le bloquer. Une signature payante aide avec le temps, sans supprimer l'avertissement d'emblée.

Les mises à jour de l'extension passent par le magasin ; pour le moteur, la première version se met à jour en lançant un nouveau .exe.

## Données, confidentialité et pannes

L'audio reste sur le PC ; seuls le texte, débarrassé des noms connus de la fiche, et le contexte médical partent chez ChatGPT.

| Donnée | Envoyée à ChatGPT | Effacement sur le PC |
| --- | --- | --- |
| Audio | Non | Dès la transcription |
| Texte transcrit et compte rendu | Oui, sans les noms connus | Après l'enregistrement dans VetoPartner, au plus tard après 24 heures |
| Espèce, âge, poids et autres informations de contexte | Oui | Avec le compte rendu |
| Noms, numéro d'identification, vétérinaire | Non | Avec le compte rendu |

Le retrait des noms n'est pas garanti : un nom absent de la fiche peut passer. L'outil ne peut pas effacer ce qui est conservé chez OpenAI.

### À régler avant les vrais clients

- Prévenir les propriétaires de l'écoute.
- Faire valider par le cabinet et le référent RGPD l'usage d'une formule personnelle, sans contrat de sous-traitance.
- Désactiver dans le compte ChatGPT l'utilisation des échanges pour l'entraînement.
- Respecter la règle un compte, une personne : les [conditions d'OpenAI](https://openai.com/policies/eu-terms-of-use/) interdisent de partager son compte. Avec un seul compte au départ, une seule personne utilise l'outil.

### Quand quelque chose échoue

| Situation | Réaction de l'outil |
| --- | --- |
| Micro choisi absent, muet ou débranché | Alerte et choix d'un autre micro, jamais de changement silencieux |
| Internet coupé ou limite ChatGPT atteinte | Le texte attend sur le PC, 24 heures au plus, avec de nouveaux essais automatiques |
| Fiche d'un autre animal ouverte | Remplissage bloqué |
| Champs introuvables | Boutons « Copier » pour coller à la main |
| Moteur arrêté | Relance automatique et message dans l'extension |

## Vérifications, tests et choix

Cinq points sont à vérifier tôt, car un échec changerait le plan.

- [ ] La page Prestation peut être lue et remplie par une extension (supposé acquis pour l'instant).
- [ ] Les deux PC sont sous Windows, assez puissants pour la transcription, avec les droits administrateur.
- [ ] Le Contrôle intelligent des applications ne bloque pas le .exe.
- [ ] La connexion fonctionne avec le compte choisi. Prévoir Plus : l'[aide d'OpenAI](https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites) réserve l'usage de l'abonnement aux formules Plus et Pro.
- [ ] Le code peut être public, sans aucune donnée client : la [connexion prévue](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) vise les logiciels open source.

### Réussite avant usage réel

- Dictée d'une centaine de mots difficiles, avec comptage des erreurs.
- Consultations fictives avec plusieurs voix et du bruit : aucune dose ou constante fausse sans signalement.
- Aucune parole de propriétaire dans « Clinique ».
- Un délai entre Terminer et la relecture jugé acceptable par le véto.

Les seuils chiffrés sont à fixer avec le vétérinaire.

### Choix confirmés

- Windows uniquement, avec Chrome et Edge.
- Démarrer et Terminer restent des clics.
- Les passages douteux sont signalés dans un volet de l'extension, car un champ de texte simple ne permet pas de surligner.
- Le champ « Résumé » n'est pas rempli dans la première version.
- La source du micro se choisit ; un micro-cravate sans fil reste conseillé.

### Laissé au développeur

Le langage, le modèle de transcription, le repérage des champs, la présentation à l'écran et l'échange entre extension et moteur. Cet échange reste sur le PC et n'accepte que l'extension.
