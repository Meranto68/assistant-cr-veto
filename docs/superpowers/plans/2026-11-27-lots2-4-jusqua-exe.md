# Plan de réalisation V1, lots 2 à 4 : écoute, extension, installateur

27 novembre 2026 · suite du [lot 1](2026-11-27-lot1-moteur-redaction.md) · demande : « faire tous les lots jusqu'à l'exe, sans sous-étapes » (pas de point d'arrêt entre les lots).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Objectif :** un fichier `AssistantCRVeto-Setup.exe` qui installe le moteur sur un PC Windows, le lance à chaque ouverture de session, et une extension Chrome/Edge qui, sur la page VetoPartner, permet Démarrer → Terminer → relire → Valider.

**Spec :** [conception](../specs/2026-11-27-compte-rendu-vetopartner-design.md) et [trame](../specs/2026-11-27-trame-compte-rendu.md).

## Décisions (en plus de la conception)

| Sujet | Décision | Pourquoi |
| --- | --- | --- |
| Extension | chargée « non empaquetée » (mode développeur), identifiant fixé par la clé du manifeste `cdchlbnniajllbbennblcaphjogmkdkg` ; le paquet pour le Chrome Web Store est produit à côté | la publication demande le compte développeur de l'utilisateur et un examen de plusieurs jours ; le test réel ne doit pas attendre |
| Démarrage | raccourci dans le dossier Démarrage de l'utilisateur vers `moteur.exe gardien`, qui relance le moteur s'il s'arrête | pas de droits administrateur ; même effet que la tâche planifiée à l'ouverture de session |
| Installation | par utilisateur (`%LOCALAPPDATA%\Programs\AssistantCRVeto`), désinstallation complète (programme, démarrage, données) | pas d'administrateur ; un poste = une personne |
| Échange extension ↔ moteur | HTTP local `127.0.0.1:47811`, refusé si l'en-tête `Origin` n'est pas `chrome-extension://cdchlbnniajllbbennblcaphjogmkdkg` ou si `Host` n'est pas local | « reste sur le PC et n'accepte que l'extension » |
| Transcription | faster-whisper sur le processeur (int8), modèle `turbo` par défaut, `small` au choix (plus rapide) ; téléchargé à la première utilisation dans le dossier de données | qualité en français ; un .exe de 2 Go serait refusé par GitHub |
| Véto ou autre | niveau sonore de chaque phrase comparé au niveau de référence mesuré à l'essai du micro : ≥ réf − 6 dB → VETO, ≤ réf − 14 dB → AUTRE, sinon INCERTAIN ; micro posé → tout INCERTAIN | méthode de la trame ; plus de passages à vérifier avec un micro posé, comme prévu |
| Page VetoPartner | inconnue : l'extension apprend la page une fois (clic sur Anamnèse, Clinique, nom de l'animal, propriétaire, numéro d'identification ; espèce, race, sexe, âge, poids, vétérinaire facultatifs) ; repli « Copier » | aucune capture disponible |
| Site | injection au clic sur l'icône, puis autorisation du site demandée une fois pour l'injection automatique | adresse de VetoPartner inconnue |
| Attente | si ChatGPT est indisponible ou le quota atteint : texte chiffré (DPAPI) dans `attente/`, nouvel essai toutes les 5 min, effacé après 24 h | conception, « 24 heures au plus » |
| Effacement | après « Valider » détecté sur la page, ou « Effacer » dans le panneau, ou 24 h | conception |
| Vocabulaire | liste de départ livrée (`moteur/donnees/vocabulaire.txt`), plus les lignes de facture de la fiche et la liste du véto (`vocabulaire_perso.txt` dans le dossier de données) ; amorce limitée à ~600 caractères ; mot proche d'un terme connu → doute « mot peut-être mal entendu » (jamais remplacé) | conception |
| Construction | GitHub Actions `windows-latest` : PyInstaller (dossier) + Inno Setup → `AssistantCRVeto-Setup.exe` publié dans une Release ; essai de fumée : le moteur construit démarre et répond | seul accès à Windows |

## Fichiers

| Fichier | Rôle |
| --- | --- |
| `moteur/protection.py` | chiffrement DPAPI (Windows) partagé par le coffre et l'attente |
| `moteur/reglages.py` | réglages du poste (micro, micro porté, niveau de référence, modèle) |
| `moteur/vocabulaire.py`, `moteur/donnees/vocabulaire.txt` | amorce de transcription et mots douteux |
| `moteur/locuteurs.py` | niveau sonore et classement VETO/AUTRE/INCERTAIN |
| `moteur/audio.py` | liste des micros, enregistrement (sounddevice), micro muet ou débranché |
| `moteur/transcription.py` | transcripteur Whisper (chargé à la demande) |
| `moteur/ecoute.py` | écoute d'une consultation : enregistre, transcrit au fil de l'eau, efface l'audio transcrit |
| `moteur/attente.py` | file chiffrée de 24 h |
| `moteur/travaux.py` | consultations en cours : écoute → rédaction → résultat → effacement |
| `moteur/serveur.py` | API locale pour l'extension |
| `moteur/service.py` | `service`, `gardien`, `verifier` |
| `extension/` | manifeste, service d'arrière-plan, panneau sur la page, réglages, `lib/page.js` |
| `installateur/` | `moteur.spec`, `assistant-cr-veto.iss`, `aide.html` |
| `.github/workflows/construire.yml` | construction et publication du .exe |

## API locale (toutes les réponses en JSON, messages en français)

| Méthode | Chemin | Rôle |
| --- | --- | --- |
| GET | `/etat` | version, connexion ChatGPT (email), micro choisi, modèle (absent, téléchargement, prêt), écoute en cours |
| GET | `/micros` | micros reconnus `[{id, nom}]` |
| POST | `/micro` | `{nom, porte}` : choix du micro |
| POST | `/micro/essai` | enregistre 5 s : `{niveau_db, texte}` ; si micro porté, fixe le niveau de référence |
| POST | `/modele` | `{nom: "turbo" ou "small"}` |
| POST | `/connexion`, `/deconnexion` | connexion ChatGPT (ouvre le navigateur) |
| POST | `/consultations` | `{fiche, noms, cle, place_anamnese, place_clinique}` → `{id}` ; démarre l'écoute |
| POST | `/consultations/{id}/terminer` | arrête l'écoute, lance transcription de la fin et rédaction |
| GET | `/consultations/{id}` | `{etat, message, resultat?}` ; `etat` ∈ ecoute, transcription, redaction, attente, pret, erreur |
| GET | `/consultations?cle=…` | consultations prêtes ou en attente pour cette fiche |
| POST | `/consultations/{id}/effacer` | efface tout (après Valider ou à la demande) |

`cle` = empreinte SHA-256 (calculée par l'extension) du numéro d'identification : l'extension refuse de remplir si la fiche ouverte n'a pas la même clé.

## Tâches

1. **Partage et réglages** — `protection.py` (extrait de `coffre.py`), `reglages.py`, `vocabulaire.py` + liste. Tests : aller-retour des réglages, amorce ≤ 600 caractères avec les lignes de facture en premier, mot douteux proposé sans remplacement.
2. **Locuteurs et audio** — `locuteurs.py`, `audio.py` (backend injectable). Tests : classement selon les seuils, micro posé → INCERTAIN, niveau d'un silence, micro muet détecté après 20 s, liste des micros sans doublon.
3. **Transcription et écoute** — `transcription.py` (protocole + Whisper paresseux), `ecoute.py`. Tests avec un faux transcripteur : découpe sur un silence, segments étiquetés par niveau, audio effacé après transcription, fin transcrite à Terminer, alerte micro.
4. **Attente et travaux** — `attente.py`, `travaux.py`. Tests : résultat prêt, quota → attente puis nouvel essai réussi, expiration 24 h, effacement, rien en clair sur disque.
5. **Serveur et service** — `serveur.py`, `service.py`, commandes. Tests : origine refusée (403), Host refusé, parcours complet avec faux moteur, erreurs en français.
6. **Extension** — manifeste, arrière-plan, panneau, réglages, apprentissage de la page, remplissage (ajout à la suite, événements `input`/`change`), Copier, détection de Valider, clé de fiche. Tests Node (`node --test`, jsdom) sur `lib/page.js`.
7. **Installateur et construction** — spec PyInstaller, script Inno Setup, aide, workflow ; Release avec le .exe ; essai de fumée dans la CI.

Chaque tâche : tests d'abord, suite complète verte, commit.
