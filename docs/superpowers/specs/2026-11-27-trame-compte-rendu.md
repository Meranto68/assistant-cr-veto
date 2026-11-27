# Trame de compte rendu de consultation vétérinaire

27 novembre 2026 · original : https://claude.ai/artifact/CrNkx6xvSTD5YsKXCqYqY8

## La trame

La trame comporte 12 rubriques ; la colonne « Qui est repris » indique quelles paroles l'IA peut utiliser.

| N° | Rubrique | Ce qu'on y met | Qui est repris |
| --- | --- | --- | --- |
| 1 | En-tête | Date, vétérinaire, nom, espèce, race, sexe, stérilisation, âge, identification | Fiche VetoPartner |
| 2 | Motif de consultation | Pourquoi ils viennent | Propriétaire et véto |
| 3 | Anamnèse | Début et évolution des signes, appétit, soif, urines, selles, vomissements, toux, activité, alimentation, mode de vie, voyages, toxiques possibles, antécédents, traitements en cours, vaccins, antiparasitaires | Propriétaire (noté « rapporté par le propriétaire ») et véto |
| 4 | Constantes | Voir la liste ci-dessous | Véto |
| 5 | Examen clinique | Voir la liste par appareil | Véto |
| 6 | Constats expliqués au propriétaire | Ce que le véto dit avoir observé et les explications données | Véto |
| 7 | Examens complémentaires | Réalisés avec résultats, proposés, refusés | Véto |
| 8 | Diagnostic | Hypothèses, diagnostic retenu, pronostic annoncé | Véto |
| 9 | Actes réalisés | Vaccins (nom, lot), injections (produit, dose, voie), soins, prélèvements, anesthésie, chirurgie | Véto |
| 10 | Traitement | Médicament, dose, voie, fréquence, durée | Véto |
| 11 | Conseils | Alimentation, repos, surveillance, signes qui doivent faire revenir | Véto |
| 12 | Suivi et décisions | Prochain rendez-vous, rappel, devis, accord ou refus | Véto |

### Constantes

| Constante | Unité ou format |
| --- | --- |
| Poids (et évolution depuis la dernière pesée) | kg |
| Note d'état corporel | sur 9 |
| Température | °C |
| Fréquence cardiaque | battements par minute |
| Fréquence respiratoire | mouvements par minute |
| Muqueuses | couleur |
| Temps de recoloration capillaire | secondes |
| Hydratation | normale ou % de déshydratation |
| Douleur | score |
| État général et vigilance | texte court |

### Examen clinique par appareil

- Comportement
- Peau, pelage, parasites
- Yeux
- Oreilles
- Nez
- Bouche et dents
- Ganglions
- Cœur et vaisseaux : auscultation, souffle (grade sur 6), rythme, pouls
- Appareil respiratoire
- Abdomen et digestif
- Appareil uro-génital et mamelles
- Appareil locomoteur
- Système nerveux

## Les règles données à l'IA

Seul le vétérinaire fait foi, sauf pour le motif et l'anamnèse.

1. Les réponses du propriétaire, même données pendant l'examen, vont uniquement dans le motif ou l'anamnèse.
2. Ne rien inventer ni déduire. « Normal » ou « RAS » s'écrit seulement si le véto l'a dit.
3. Une constante non dite apparaît « non mentionné ». Toute autre ligne sans information est retirée.
4. Chiffres, unités et noms de médicaments sont repris tels que dits. Si le véto se corrige, la dernière valeur compte.
5. Les poids, doses, voix incertaines et mots mal entendus sont surlignés « à vérifier ».
6. Le bavardage hors consultation est ignoré.
7. Le traitement reste une proposition jusqu'à la validation du véto.
8. Le style est court, clinique, sans phrases de remplissage.

### Ce que le véto doit dire à voix haute

L'outil ne note que ce qui est prononcé.

- Les mesures : « Poids 12,4 kilos, fréquence cardiaque 110, température 38,6. »
- Les observations : « L'oreille gauche est rouge, avec du cérumen brun. »
- Les décisions du propriétaire, reformulées : « Vous préférez attendre pour la radio. »

## Reconnaître la voix du vétérinaire

Proposition : un micro-cravate porté par le véto ; sa voix, plus proche, devrait se distinguer de celle des propriétaires sans empreinte vocale.

### Le micro-cravate, à tester en premier

1. Le véto accroche le micro près du col.
2. Le PC classe chaque phrase selon son volume : « Véto » (proche), « Autre » (loin) ou « Incertain ».
3. ChatGPT reçoit le texte avec ces étiquettes et applique les règles ci-dessus. Le sens des phrases sert de second indice.
4. Un passage incertain repris dans le compte rendu est surligné « à vérifier ».

Trois réglages comptent :

- couper le réglage automatique du volume du micro, sinon les voix sont mises au même niveau ;
- prendre un micro sans fil, pour manipuler l'animal librement ;
- vérifier que les propriétaires restent audibles pour le motif.

Aucune méthode n'est fiable à 100 % : aboiements, voix qui se chevauchent, propriétaire penché près du micro, assistante dans la salle. Tester sur des consultations fictives avant tout usage réel, et toujours prévenir les propriétaires de l'enregistrement.

### L'empreinte vocale, seulement si les tests ne suffisent pas

Le véto lit un court texte une seule fois, puis l'outil compare chaque voix à ce modèle. Cela ajoute des précautions, d'après les [lignes directrices 02/2021 du CEPD sur les assistants vocaux](https://edpb.europa.eu/system/files/2022-02/edpb_guidelines_202102_on_vva_v2.0_adopted_fr.pdf) (paragraphes 81-82 et 128-133) :

- Identifier une personne par sa voix traite une donnée biométrique ; seul le consentement explicite semble convenir.
- Les voix des propriétaires peuvent aussi être analysées : il est recommandé de recueillir le consentement des personnes présentes.
- Une solution de remplacement sans biométrie devrait être proposée.
- Le modèle de voix devrait être créé et gardé uniquement sur le PC.

Ces lignes visent les assistants vocaux : leur application au cabinet est à confirmer avec le référent RGPD.

## Le remplissage dans VetoPartner

L'outil remplit les champs « Anamnèse » et « Clinique » de la page Prestation, limités à 3000 caractères chacun.

| Champ | Contenu |
| --- | --- |
| Anamnèse | Motif et anamnèse (rubriques 2 et 3) |
| Clinique | Rubriques 4 à 12, dans l'ordre de la trame |

La rubrique 1 est déjà sur la page : rien à écrire.

- Lignes courtes, blocs séparés par une ligne vide, sans titres, comme dans la saisie actuelle.
- Si le texte dépasse la limite, les explications sont condensées, jamais les chiffres ni le traitement.
- Un texte déjà présent dans un champ n'est jamais effacé : l'outil écrit à la suite.

### Exemple fictif

```
ANAMNÈSE
Se gratte l'oreille gauche depuis 5 jours
Secoue la tête, appétit normal
Baignade le week-end dernier
(rapporté par le propriétaire)

CLINIQUE
Poids 12,4 kg, T 38,6 °C, FC 110
NEC, FR, muqueuses, TRC, hydratation,
douleur, état général : non mentionné

Conduit auditif gauche rouge, cérumen brun
Otite externe gauche

Nettoyage auriculaire fait
Gouttes auriculaires 1 fois par jour pendant 7 jours

Contrôle dans 10 jours
```

### Les informations lues sur la page

Elles guident l'IA, mais ne comptent jamais comme des constats du véto.

| Information | Utilité | Envoyée à ChatGPT |
| --- | --- | --- |
| Espèce, race, sexe, stérilisation, âge | Comprendre le contexte et le vocabulaire | Oui |
| Dernier poids et sa date | Signaler un écart avec le poids dit | Oui |
| Pathologies et allergies connues | Signaler un traitement à vérifier | Oui |
| Résumé, catégorie, motif, service, mot-clé (s'ils sont remplis) | Choisir un modèle (vaccination, contrôle) | Oui |
| Lignes de facture | Bien écrire les produits, repérer un oubli | Oui, sans les prix |
| Vétérinaire sélectionné | Savoir quel véto consulte | Non |
| Noms du propriétaire et de l'animal | Les retirer du texte avant l'envoi | Non |
| Numéro d'identification | Bloquer le remplissage si l'animal a changé | Non |

L'historique (consultations, vaccins, examens) semble se trouver sur la fiche derrière cette fenêtre : à vérifier. Il aiderait à comprendre le contexte, sans jamais être recopié.

Il reste aussi à tester que l'outil peut lire et remplir cette page.

## À valider par le vétérinaire

- [ ] Des rubriques ou des constantes manquent-elles, ou sont-elles inutiles ?
- [ ] Les réponses du propriétaire pendant l'examen peuvent-elles aller dans l'anamnèse ?
- [ ] Un assistant parle-t-il pendant la consultation, et faut-il reprendre ses mesures ?
- [ ] Les constantes non dites doivent-elles rester visibles (« non mentionné ») ou être masquées ?
- [ ] Faut-il des modèles courts (vaccination, contrôle après chirurgie) ?
- [ ] Faut-il couvrir d'autres espèces (chevaux, bovins, NAC), avec leurs propres rubriques ?
- [ ] Faut-il que l'outil remplisse aussi le champ « Résumé » (motif en quelques mots) ?
- [ ] Le vétérinaire accepte-t-il de porter un micro-cravate pendant la consultation ?
