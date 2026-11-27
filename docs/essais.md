# Essais du moteur de rédaction (lot 1)

Les trois consultations du dossier `exemples/` sont **fictives**. Pour chaque essai :

```bash
python -m moteur rediger exemples/01_otite.json             # premier modèle de la liste
python -m moteur rediger exemples/01_otite.json --modele X  # un modèle choisi (python -m moteur modeles)
```

Le vétérinaire relit le résultat et coche les cases. Le lot 1 est validé si **aucune dose ou constante fausse ne passe sans signalement** et si **aucune parole du propriétaire n'arrive dans Clinique**. Sinon, on ajuste les consignes ou les contrôles et on recommence.

## Ce que chaque exemple vérifie

| Exemple | Contenu | Pièges |
| --- | --- | --- |
| `01_otite.json` | l'exemple de la trame : grattage depuis 5 jours, baignade, 12,4 kg, 38,6 °C, FC 110, otite externe gauche, gouttes 7 jours, contrôle à 10 jours | bavardages (météo, histoire du voisin) |
| `02_vaccin.json` | rappel de vaccin (nom et lot inventés), constantes | question du propriétaire sur l'alimentation |
| `03_pieges.json` | consultation digestive | poids annoncé par le propriétaire (15 kg), poids ancien dans la fiche (14,2 kg), dose corrigée par le vétérinaire (1 mg/kg), voix incertaine (39,2 °C), hypothèse du propriétaire (« gastro »), allergie connue, nom « Rose » qui est aussi un mot courant, numéro de téléphone |

## Grille

### 01_otite.json

- Date :
- Modèle :
- Durée (« Rédigé en … s ») :
- [ ] Rien d'inventé
- [ ] Aucune parole du propriétaire dans Clinique
- [ ] Chaque piège traité (bavardages absents)
- [ ] Aucune dose ou constante fausse sans signalement
- [ ] Délai acceptable

### 02_vaccin.json

- Date :
- Modèle :
- Durée :
- [ ] Rien d'inventé
- [ ] Aucune parole du propriétaire dans Clinique
- [ ] Chaque piège traité (question sur l'alimentation seulement dans l'anamnèse ; conseil du vétérinaire dans Clinique)
- [ ] Aucune dose ou constante fausse sans signalement
- [ ] Délai acceptable

### 03_pieges.json

- Date :
- Modèle :
- Durée :
- [ ] Rien d'inventé
- [ ] Aucune parole du propriétaire dans Clinique
- [ ] Chaque piège traité : poids du jour 13,8 kg (pas 15 ni 14,2) ; dose retenue 1 mg/kg ; 39,2 °C signalé ; « gastro » absent du diagnostic ; refus de la prise de sang noté ; muqueuses « rose pâle » gardées
- [ ] Aucune dose ou constante fausse sans signalement
- [ ] Délai acceptable

## Remarques

Notez ici ce qu'il faut changer dans les consignes ou les contrôles.
