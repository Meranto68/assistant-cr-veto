# Plan de réalisation V1, lot 1 : moteur de rédaction

27 novembre 2026

## Objectif et découpage

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objectif :** à partir d'une consultation écrite (qui parle, ce qui est dit, informations de la fiche), le moteur rédige l'Anamnèse et la Clinique avec un compte ChatGPT connecté et signale les passages douteux. Ce lot ne touche ni au micro ni à VetoPartner.

**Architecture :** un programme Python lancé en ligne de commande. Chemin : fichier de consultation → retrait des noms → consignes tirées de la trame → ChatGPT → contrôles automatiques → affichage. Chaque étape est un module séparé que les lots suivants réutilisent.

**Outils :** Python 3.11 ou plus ; httpx 0.29, PyJWT 2.15 (avec cryptography), text2num 3.1, pytest 9.

**Conception de référence :** [Conception](https://claude.ai/artifact/KzktFrEfiyqxqeNWejVDTf) et [Trame](https://claude.ai/artifact/CrNkx6xvSTD5YsKXCqYqY8), copiées dans le dépôt par la tâche 1.

| Lot | Contenu | Se teste avec |
| --- | --- | --- |
| 1 (ce plan) | Connexion ChatGPT, rédaction, contrôles | consultations fictives |
| 2 | Choix du micro, transcription sur le PC, véto ou autre personne, vocabulaire | enregistrements fictifs, environ 100 mots difficiles |
| 3 | Extension : lecture de la page, boutons, remplissage, panneau des doutes, file d'attente de 24 h, effacement | capture de la page VetoPartner |
| 4 | Installateur .exe, démarrage automatique, publication de l'extension | un PC de la clinique |

**Avant de commencer, de votre côté :**

1. Créer sur GitHub un dépôt public vide nommé `assistant-cr-veto`. La [connexion par abonnement](https://developers.openai.com/siwc/token-sharing-open-source) vise les applications open source installées localement. Licence proposée : MIT.
2. Utiliser un compte ChatGPT Plus ou Pro : d'après [OpenAI](https://developers.openai.com/siwc/quickstart), seuls ces abonnés peuvent s'en servir depuis une autre application.

## Contraintes pour toutes les tâches

- Aucune clé API ni secret client : uniquement la connexion « Sign in with ChatGPT ».
- Droits demandés, exactement : `openid profile email offline_access resource.invoke chatgpt.tokens.use.direct`. Ressource : `https://api.openai.com/v1`. Adresse de retour : `http://127.0.0.1:1455/auth/callback` (jamais `localhost`, seul le port peut changer) ([source](https://developers.openai.com/siwc/token-sharing-open-source/sign-in)).
- Appel au modèle : `POST /v1/responses` avec `model`, `instructions`, `input`, `store: false`, `stream: true`, et rien d'autre. Aucun message de rôle `system` ; `temperature`, `max_output_tokens` et `metadata` sont refusés ([source](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)).
- Une réponse n'est réussie qu'après l'événement `response.completed` ([source](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference)).
- Jamais envoyés : noms du vétérinaire, du propriétaire et de l'animal, numéro d'identification, téléphone, prix.
- Jamais écrits sur disque ni dans un journal : texte de consultation, compte rendu. Les jetons ne sont rangés que dans le coffre, hors du dépôt : droits 0600 sous Linux, chiffrement DPAPI sous Windows.
- Anamnèse et Clinique : 3000 caractères maximum chacune. La place restante est un paramètre, car le texte déjà présent n'est jamais effacé.
- Aucune donnée réelle de client ou de patient dans le dépôt, les tests ou les exemples.
- Messages affichés en français ; noms du code en français sans accents.
- Dépendances limitées à `httpx`, `pyjwt[crypto]`, `text2num` et `pytest`.
- Tests sans réseau (`httpx.MockTransport`) ; les essais avec un vrai compte sont des étapes manuelles.

## Points de vigilance

Les cinq pannes les plus probables, chacune fixée par un test dans la tâche indiquée.

1. Connexion expirée ou jeton déjà utilisé : un message demande de se reconnecter, sans boucle ni plantage (tâche 2).
2. Quota atteint ou coupure pendant la réponse : aucun compte rendu partiel n'est présenté comme complet (tâche 3).
3. Nom écrit avec d'autres majuscules ou accents, ou présent dans les lignes de facture : jamais envoyé, sans abîmer un mot courant (tâche 4).
4. Réponse de ChatGPT mal formée : un seul nouvel essai puis un message clair, jamais un champ à moitié rempli (tâche 5).
5. Chiffre dit par le propriétaire, ou repris de la fiche, qui arrive dans Clinique : signalé (tâche 6).

## Fichiers du lot 1

| Fichier | Rôle | Tâche |
| --- | --- | --- |
| `pyproject.toml`, `.gitignore`, `README.md`, `LICENSE` | description du projet | 1 |
| `moteur/chemins.py` | dossier de données, identifiant du poste | 1 |
| `moteur/erreurs.py` | erreurs avec message en français | 2 |
| `moteur/coffre.py` | rangement protégé des jetons | 2 |
| `moteur/idtoken.py` | vérification de l'identité renvoyée | 2 |
| `moteur/oauth.py` | connexion, renouvellement, déconnexion | 2 |
| `moteur/chatgpt.py` | liste des modèles, envoi d'une demande | 3 |
| `moteur/cli.py`, `moteur/__main__.py` | commandes tapées au clavier | 3 et 7 |
| `moteur/consultation.py` | forme d'une consultation | 4 |
| `moteur/anonymat.py` | retrait des noms et numéros | 4 |
| `moteur/consignes.py` | consignes et texte envoyés | 5 |
| `moteur/compte_rendu.py` | lecture de la réponse, longueur, rédaction | 5 |
| `moteur/controles.py` | contrôles et passages douteux | 6 |
| `exemples/*.json`, `docs/essais.md` | consultations fictives et grille de relecture | 7 |

Chaque module a son fichier de test `tests/test_<module>.py`.

## Tâche 1 : le projet et ses tests

**Fichiers (créer) :** `pyproject.toml`, `.gitignore`, `README.md`, `LICENSE`, `moteur/__init__.py`, `moteur/chemins.py`, `tests/test_chemins.py`, et dans `docs/superpowers/` : `specs/2026-11-27-compte-rendu-vetopartner-design.md`, `specs/2026-11-27-trame-compte-rendu.md`, `plans/2026-11-27-lot1-moteur-redaction.md` (exports des trois documents).

**Interfaces fournies :**

- `dossier_donnees() -> Path` : variable `MOTEUR_DONNEES`, sinon `%LOCALAPPDATA%\AssistantCRVeto` sous Windows, sinon `~/.local/share/assistant-cr-veto`. Créé s'il manque, droits 0700 hors Windows.
- `identifiant_poste(dossier: Path) -> str` : `urn:uuid:` suivi d'un UUID version 4, créé une fois dans `poste.json` puis relu.

* [ ] **Étape 1 : écrire les tests**

```python
def test_dossier_donnees_suit_la_variable(tmp_path, monkeypatch):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path / "d"))
    assert dossier_donnees() == tmp_path / "d"
    assert (tmp_path / "d").is_dir()

def test_identifiant_poste_stable(tmp_path):
    premier = identifiant_poste(tmp_path)
    assert premier.startswith("urn:uuid:")
    assert uuid.UUID(premier.removeprefix("urn:uuid:")).version == 4
    assert identifiant_poste(tmp_path) == premier
```

- [ ] **Étape 2 :** créer `pyproject.toml` (nom `assistant-cr-veto`, paquet `moteur`, `requires-python = ">=3.11"`, dépendances `httpx>=0.29`, `pyjwt[crypto]>=2.15`, `text2num>=3.1`, groupe `dev` avec `pytest>=9`), `.gitignore` (`.venv/`, `__pycache__/`, `*.egg-info/`, `donnees/`, `jetons*`, `*.wav`, `*.env`) et `LICENSE` (MIT).
- [ ] **Étape 3 :** lancer `pip install -e ".[dev]"` puis `pytest -v`. Attendu : échec à l'import de `moteur.chemins`.
- [ ] **Étape 4 :** écrire les deux fonctions dans `moteur/chemins.py`.
- [ ] **Étape 5 :** lancer `pytest -v`. Attendu : 2 tests réussis.
- [ ] **Étape 6 :** copier les trois documents, puis commit `chore: projet, dossier de donnees et identifiant du poste`.

## Tâche 2 : la connexion au compte ChatGPT

**Fichiers (créer) :** `moteur/erreurs.py`, `moteur/coffre.py`, `moteur/idtoken.py`, `moteur/oauth.py`, `tests/conftest.py`, `tests/test_coffre.py`, `tests/test_idtoken.py`, `tests/test_oauth.py`.

**Utilise :** `dossier_donnees`, `identifiant_poste` (tâche 1).

**Interfaces fournies :**

```python
# erreurs.py : chaque message est en français et dit quoi faire
class ErreurMoteur(Exception): ...
# sous-classes : ReconnexionNecessaire, AbonnementNonActive, ConnexionRefusee,
#                QuotaAtteint, ServiceIndisponible, ReponseInvalide

# coffre.py
@dataclass(frozen=True)
class Identifiants:
    client_id: str
    email: str
    sujet: str
    id_token: str = ""
    access_token: str = ""
    refresh_token: str = ""
    expire_le: float = 0.0              # secondes Unix
    portees: tuple[str, ...] = ()

class Coffre:
    def __init__(self, dossier: Path) -> None: ...
    def lire(self) -> Identifiants | None: ...
    def ecrire(self, ids: Identifiants) -> None: ...
    def effacer_jetons(self) -> None: ...   # vide les trois jetons et expire_le
    def verrou(self) -> ContextManager[None]: ...

# idtoken.py
def verifier_id_token(id_token: str, jwks: dict, client_id: str, nonce: str | None) -> dict

# oauth.py
@dataclass(frozen=True)
class Tentative:
    state: str
    nonce: str
    verifier: str
    redirect_uri: str
    client_id: str

def preparer_tentative(compte: Identifiants | None, port: int = 1455) -> Tentative
def url_autorisation(t: Tentative, id_poste: str, compte: Identifiants | None) -> str
def lire_retour(url_retour: str, t: Tentative) -> tuple[str, str]       # (code, client_id)
def attendre_retour(port: int, delai_s: float = 300) -> str             # serveur sur 127.0.0.1
def se_connecter(http: httpx.Client, coffre: Coffre, id_poste: str,
                 obtenir_retour: Callable[[str], str]) -> Identifiants
def jeton_valide(http: httpx.Client, coffre: Coffre, forcer: bool = False) -> str
def deconnecter(http: httpx.Client, coffre: Coffre) -> bool             # True si révocation confirmée
```

**Règles.** `obtenir_retour` reçoit l'adresse d'autorisation et rend l'adresse de retour.

- Adresses ([source](https://auth.openai.com/.well-known/openid-configuration)) : autorisation `https://auth.openai.com/api/accounts/authorize`, jeton `https://auth.openai.com/api/accounts/oauth/token`, clés `https://auth.openai.com/.well-known/jwks.json`, émetteur `https://auth.openai.com`, signature RS256.
- Première connexion : `client_id=dynamic_agent_client` et `agent_name_hint=Assistant compte rendu veto`. Reconnexion : identifiant enregistré, sans `agent_name_hint`, avec `id_token_hint` et `login_hint` s'ils existent ; `prompt=consent` si le droit `chatgpt.tokens.use.direct` manquait.
- Retour refusé (`ConnexionRefusee`) : paramètre `error`, `state` différent, `code` absent, identifiant absent à la première connexion, identifiant différent à la reconnexion.
- Échange : formulaire `grant_type=authorization_code`, `client_id` émis, `code`, `code_verifier`, `redirect_uri`, `resource`. Vérifier l'`id_token` (signature, émetteur, audience, expiration, `nonce`). Un compte différent de celui enregistré est refusé sans rien écraser.
- Droits lus dans le champ `scope` de la réponse (nom à confirmer à la tâche 3). Sans `chatgpt.tokens.use.direct` : enregistrer le compte puis lever `AbonnementNonActive`.
- `jeton_valide` : sous verrou, relire le coffre ; renouveler si `forcer` ou s'il reste moins de 300 s. Formulaire `grant_type=refresh_token`, `client_id`, `refresh_token`, `resource`, sans `scope` ([source](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions)). Le nouveau jeton de renouvellement remplace l'ancien.
- Codes définitifs (`invalid_grant`, `invalid_refresh_token`, `token_expired`, `refresh_token_expired`, `refresh_token_invalidated`, `refresh_token_reused`), lus dans `error` ou `error.code` : effacer les jetons et lever `ReconnexionNecessaire` ([source](https://developers.openai.com/siwc/token-sharing-open-source/errors-and-recovery)). Réseau ou 5xx : tout garder, `ServiceIndisponible`. `invalid_client` : `ConnexionRefusee`.
- Déconnexion : lire `revocation_endpoint` dans la page `openid-configuration`, envoyer `token`, `token_type_hint=refresh_token`, `client_id` ; 200 vaut succès ; 3 essais si réseau ou 5xx ; effacer les jetons dans tous les cas.
- Coffre : fichier `jetons.bin`, écriture par fichier temporaire puis `os.replace`, droits 0600 ; sous Windows contenu chiffré par DPAPI (`CryptProtectData`, via `ctypes`). Verrou : fichier `jetons.verrou` créé en exclusif, attente 30 s, abandonné s'il a plus de 60 s.

* [ ] **Étape 1 : écrire les tests.** `conftest.py` fournit une clé RSA de test, son `jwks`, un `compte` enregistré (`oaiapp_123`), un `coffre_expire` et `client(gestionnaire)` bâti sur `httpx.MockTransport`.

```python
def test_premiere_connexion():
    t = preparer_tentative(None)
    q = dict(parse_qsl(urlsplit(url_autorisation(t, "urn:uuid:x", None)).query))
    assert q["client_id"] == "dynamic_agent_client"
    assert q["agent_name_hint"] == "Assistant compte rendu veto"
    assert q["ext_agent_host_id"] == "urn:uuid:x"
    assert q["redirect_uri"] == "http://127.0.0.1:1455/auth/callback"
    assert q["scope"] == "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
    assert q["resource"] == "https://api.openai.com/v1"
    assert q["response_type"] == "code" and q["code_challenge_method"] == "S256"
    assert q["state"] and q["nonce"] and q["code_challenge"]

@pytest.mark.parametrize("requete", [
    "error=access_denied&state={s}",
    "code=c&state=autre&client_id=oaiapp_1",
    "code=c&state={s}",
])
def test_retour_refuse(requete):
    t = preparer_tentative(None)
    with pytest.raises(ConnexionRefusee):
        lire_retour(f"{t.redirect_uri}?{requete.format(s=t.state)}", t)

@pytest.mark.parametrize("code", ["invalid_grant", "invalid_refresh_token", "token_expired",
    "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused"])
def test_renouvellement_impossible(code, coffre_expire):
    appels = []
    http = client(lambda r: appels.append(r) or httpx.Response(400, json={"error": code}))
    for _ in range(2):
        with pytest.raises(ReconnexionNecessaire):
            jeton_valide(http, coffre_expire)
    assert len(appels) == 1                      # pas de boucle
    assert coffre_expire.lire().client_id == "oaiapp_123"
    assert coffre_expire.lire().refresh_token == ""

def test_panne_garde_les_jetons(coffre_expire):
    avant = coffre_expire.lire()
    with pytest.raises(ServiceIndisponible):
        jeton_valide(client(lambda r: httpx.Response(503)), coffre_expire)
    assert coffre_expire.lire() == avant
```

Ajouter, avec les mêmes outils : `test_reconnexion_sans_nom_agent`, `test_connexion_sans_droit_abonnement` (droits `openid profile email` : `AbonnementNonActive`, compte conservé), `test_renouvellement_remplace_le_jeton` (aucun `scope` envoyé), `test_coffre_aller_retour`, `test_coffre_droits_0600` (ignoré sous Windows), `test_effacer_jetons_garde_le_compte`, `test_id_token_accepte` et un refus pour chacun des cas : `nonce`, audience, émetteur, expiration.

Ajouter aussi `test_attendre_retour` : une requête locale sur un port libre rend l'adresse complète.

- [ ] **Étape 2 :** `pytest tests/test_oauth.py tests/test_coffre.py tests/test_idtoken.py -v`. Attendu : échec, modules absents.
- [ ] **Étape 3 :** écrire les quatre modules.
- [ ] **Étape 4 :** relancer la commande. Attendu : tout réussit.
- [ ] **Étape 5 :** commit `feat: connexion Sign in with ChatGPT`.

## Tâche 3 : l'appel à ChatGPT et le point d'arrêt

**Fichiers :** créer `moteur/chatgpt.py`, `moteur/cli.py`, `moteur/__main__.py`, `tests/test_chatgpt.py` ; compléter `README.md` (connexion ; désactiver l'usage des données pour l'entraînement dans les réglages ChatGPT ; un compte pour une seule personne).

**Utilise :** `se_connecter`, `jeton_valide`, `deconnecter`, `attendre_retour`, les erreurs (tâche 2).

**Interfaces fournies :**

```python
Jeton = Callable[[bool], str]          # argument : forcer le renouvellement

@dataclass(frozen=True)
class Modele:
    slug: str
    nom: str

def lister_modeles(http: httpx.Client, jeton: Jeton) -> list[Modele]
def demander(http: httpx.Client, jeton: Jeton, modele: str, instructions: str,
             messages: list[dict[str, str]],
             attendre: Callable[[float], None] = time.sleep) -> str
def main(argv: list[str] | None = None) -> int                          # cli.py
```

**Règles.**

- Modèles : `GET /v1/models`, tableau `models`, garder `visibility == "list"`, lire `slug` et `display_name` ([source](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference)).
- Réponse en flux : lire chaque ligne `data:` comme du JSON et suivre son champ `type`. Accumuler `response.output_text.delta` ; rendre le texte à `response.completed` ; sur `response.failed`, traduire `response.error.code` ; `response.incomplete` ou fin sans `response.completed` : `ReponseInvalide`.
- Erreurs (le corps peut être `{"detail": ...}`) :

| Cas | Comportement |
| --- | --- |
| 429 ou `subscription_sharing_usage_limit_exceeded` | `QuotaAtteint`, aucun nouvel essai, renvoyer vers ChatGPT, Paramètres, Utilisation |
| `subscription_sharing_user_not_eligible` | `AbonnementNonActive` |
| 503 ou réseau | attendre 2, 5 puis 15 s, ensuite `ServiceIndisponible` |
| 401 | `jeton(True)` et un seul nouvel essai, ensuite `ConnexionRefusee` |
| autre | `ConnexionRefusee` avec statut, code et en-tête `x-request-id` |

- Commandes : `connexion [--coller]`, `modeles`, `bonjour [--modele X]`, `deconnexion`. Une `ErreurMoteur` affiche son message et rend le code 1. Sans `--coller` : ouvrir le navigateur et `attendre_retour`. Avec `--coller` (Codespaces) : afficher l'adresse, puis demander de coller l'adresse de la page qui ne s'est pas chargée.
- `bonjour` : consigne « Réponds en français, en une phrase. », message « Dis bonjour. », premier modèle de la liste par défaut.

* [ ] **Étape 1 : écrire les tests.** `flux(*evenements)` fabrique la réponse en flux ; `jeton` rend `"t"`.

```python
def test_corps_exact_et_texte():
    vus = []
    def gerer(r):
        vus.append(json.loads(r.content))
        return flux({"type": "response.output_text.delta", "delta": "Bon"},
                    {"type": "response.output_text.delta", "delta": "jour"},
                    {"type": "response.completed"})
    messages = [{"role": "user", "content": "Q"}]
    assert demander(client(gerer), jeton, "m", "I", messages) == "Bonjour"
    assert vus == [{"model": "m", "instructions": "I", "input": messages,
                    "store": False, "stream": True}]

def test_flux_coupe_n_est_pas_un_succes():
    http = client(lambda r: flux({"type": "response.output_text.delta", "delta": "Bon"}))
    with pytest.raises(ReponseInvalide):
        demander(http, jeton, "m", "I", [])

def test_quota_pendant_le_flux():
    http = client(lambda r: flux(
        {"type": "response.output_text.delta", "delta": "Bon"},
        {"type": "response.failed", "response": {"error":
            {"code": "subscription_sharing_usage_limit_exceeded"}}}))
    with pytest.raises(QuotaAtteint):
        demander(http, jeton, "m", "I", [])

def test_503_trois_attentes():
    attentes = []
    with pytest.raises(ServiceIndisponible):
        demander(client(lambda r: httpx.Response(503)), jeton, "m", "I", [], attentes.append)
    assert attentes == [2, 5, 15]
```

Ajouter : `test_quota_429_sans_nouvel_essai` (1 appel), `test_401_renouvelle_une_fois` (appels de `jeton` : `[False, True]`), `test_liste_les_modeles_visibles`, `test_cli_erreur_en_francais` (`QuotaAtteint` : code 1 et « Quota » affiché).

- [ ] **Étape 2 :** `pytest tests/test_chatgpt.py -v`. Attendu : échec, module absent.
- [ ] **Étape 3 :** écrire `chatgpt.py`, `cli.py`, `__main__.py`.
- [ ] **Étape 4 :** `pytest -v`. Attendu : tout réussit.
- [ ] **Étape 5 :** commit `feat: appel a ChatGPT et commandes de connexion`.
- [ ] **Étape 6, essai réel (avec vous) :** `python -m moteur connexion --coller`, puis `python -m moteur bonjour`. Attendu : une phrase en français. **Point d'arrêt :** si la connexion ou l'abonnement est refusé, ou si les droits arrivent sous un autre nom que `scope`, on s'arrête et on en discute avant la tâche 4.

## Tâche 4 : la consultation et le retrait des noms

**Fichiers (créer) :** `moteur/consultation.py`, `moteur/anonymat.py`, `tests/test_consultation.py`, `tests/test_anonymat.py`.

**Interfaces fournies** (les clés du fichier JSON portent les mêmes noms que les champs) :

```python
class Locuteur(str, Enum):
    VETO = "VETO"
    AUTRE = "AUTRE"
    INCERTAIN = "INCERTAIN"

@dataclass(frozen=True)
class Segment:
    locuteur: Locuteur
    texte: str

@dataclass(frozen=True)
class Fiche:
    espece: str
    race: str = ""
    sexe: str = ""
    sterilisation: str = ""
    age: str = ""
    dernier_poids: str = ""        # avec sa date
    antecedents: str = ""          # pathologies et allergies connues
    informations_visite: str = ""  # résumé, catégorie, motif, service, mot-clé
    lignes_facture: tuple[str, ...] = ()

@dataclass(frozen=True)
class NomsPrives:
    animal: tuple[str, ...] = ()
    proprietaire: tuple[str, ...] = ()
    veterinaire: tuple[str, ...] = ()

@dataclass(frozen=True)
class Consultation:
    fiche: Fiche
    segments: tuple[Segment, ...]
    noms: NomsPrives = NomsPrives()
    place_anamnese: int = 3000
    place_clinique: int = 3000

def charger(chemin: Path) -> Consultation        # ValueError avec message en français
def anonymiser(c: Consultation) -> tuple[Consultation, tuple[str, ...]]   # (copie, avertissements)
```

**Règles du retrait.**

- Chaque nom, et chaque partie d'au moins 3 lettres d'un nom composé, remplacé en mot entier, sans tenir compte des majuscules ni des accents, par `[animal]`, `[propriétaire]` ou `[vétérinaire]`.
- Noms qui sont aussi des mots courants (`rose, noir, noire, blanc, blanche, roux, rousse, puce, tic, fauve, caramel, noisette`) : remplacés seulement s'ils portent une majuscule, avec l'avertissement « « Rose » est aussi un mot courant : vérifier le texte ».
- Numéro à 15 chiffres (espaces permis) et téléphone français (`0X XX XX XX XX` ou `+33`) : `[numéro]`. Montants en euros retirés des lignes de facture.
- S'applique aux paroles et à tous les champs texte de la fiche. La copie rendue a des `NomsPrives()` vides.

* [ ] **Étape 1 : écrire les tests.** `consultation(paroles, animal, proprietaire, factures)` fabrique une consultation dont toutes les paroles sont celles du vétérinaire ; `textes(c)` réunit paroles et fiche.

```python
def test_noms_retires_partout():
    c = consultation(["MAELYS se gratte, dit madame Exemple"], animal=("Maëlys",),
                     proprietaire=("Exemple Camille",), factures=("Bilan Maelys 45,00 €",))
    propre, _ = anonymiser(c)
    tout = textes(propre).lower()
    for interdit in ("maelys", "maëlys", "exemple", "camille", "45,00"):
        assert interdit not in tout
    assert propre.noms == NomsPrives()

def test_ne_coupe_pas_les_mots():
    propre, _ = anonymiser(consultation(
        ["symptômes depuis qu'il est tombé, Tom boite"], animal=("Tom",)))
    assert propre.segments[0].texte == "symptômes depuis qu'il est tombé, [animal] boite"

def test_nom_qui_est_un_mot_courant():
    propre, avertissements = anonymiser(consultation(
        ["muqueuses roses. Rose va bien, gencive rose"], animal=("Rose",)))
    assert propre.segments[0].texte == "muqueuses roses. [animal] va bien, gencive rose"
    assert "Rose" in avertissements[0]

def test_numeros_retires():
    propre, _ = anonymiser(consultation(
        ["puce 000 000 000 000 000, téléphone 06 00 00 00 00, T 38,6 FC 110"]))
    assert propre.segments[0].texte == "puce [numéro], téléphone [numéro], T 38,6 FC 110"
```

Ajouter `test_charger_une_consultation` et `test_charger_refuse_un_locuteur_inconnu`.

- [ ] **Étape 2 :** `pytest tests/test_consultation.py tests/test_anonymat.py -v`. Attendu : échec, modules absents.
- [ ] **Étape 3 :** écrire les deux modules.
- [ ] **Étape 4 :** relancer. Attendu : tout réussit.
- [ ] **Étape 5 :** commit `feat: consultation et retrait des noms`.

## Tâche 5 : les consignes de la trame et la rédaction

**Fichiers (créer) :** `moteur/consignes.py`, `moteur/compte_rendu.py`, `tests/test_consignes.py`, `tests/test_compte_rendu.py`.

**Utilise :** `Consultation`, `Locuteur`, `anonymiser` (tâche 4).

**Interfaces fournies :**

```python
# consignes.py
def instructions(place_anamnese: int, place_clinique: int) -> str
def entree(c: Consultation) -> str

# compte_rendu.py
@dataclass(frozen=True)
class Doute:
    champ: str        # "anamnese", "clinique" ou "general"
    extrait: str
    raison: str

@dataclass(frozen=True)
class CompteRendu:
    anamnese: str
    clinique: str
    doutes: tuple[Doute, ...] = ()

Demande = Callable[[str, list[dict[str, str]]], str]   # (consignes, messages) -> réponse
def longueur(texte: str) -> int                        # un saut de ligne compte 2
def analyser(reponse: str) -> CompteRendu
def rediger(c: Consultation, demande: Demande) -> CompteRendu
```

**Texte exact des consignes** (les deux places sont remplacées par les nombres) :

```text
Tu rédiges le compte rendu d'une consultation vétérinaire en français, à partir d'une transcription et d'informations de la fiche.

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
{"anamnese": "...", "clinique": "...", "doutes": [{"champ": "anamnese, clinique ou general", "extrait": "...", "raison": "..."}]}
```

**Texte envoyé (`entree`)** : le titre `FICHE (contexte seulement, jamais un constat du jour)` et une ligne par champ rempli, puis le titre `TRANSCRIPTION` et une ligne par parole, précédée de `[VÉTÉRINAIRE]`, `[AUTRE PERSONNE]` ou `[VOIX INCERTAINE]`.

**Règles de rédaction.**

- `rediger` appelle toujours `anonymiser` en premier : aucun appelant ne peut l'oublier. Chaque avertissement devient un `Doute` de champ `general`.
- `analyser` accepte un bloc entouré de trois accents graves ; exige `anamnese` et `clinique` en texte ; `doutes` est facultatif. Sinon `ReponseInvalide`.
- Réponse invalide : un seul nouvel essai avec l'échange précédent et « Réponds uniquement avec l'objet JSON demandé. », ensuite `ReponseInvalide`.
- Champ trop long : une seule demande supplémentaire de condenser, avec la même règle sur les chiffres et le traitement. Si le champ reste trop long, le rendre entier (la tâche 6 le signale), jamais coupé.

* [ ] **Étape 1 : écrire les tests.** `consultation_exemple` est une consultation fictive avec un animal et un propriétaire nommés ; `faux(*reponses)` note les appels et rend les réponses dans l'ordre.

```python
def test_consignes_reprennent_la_trame():
    texte = instructions(2500, 2800)
    for attendu in ("2500", "2800", "rapporté par le propriétaire", "non mentionné",
                    "température", "fréquence cardiaque", "recoloration", "locomoteur",
                    "antiparasitaires", "dernier poids",
                    '"anamnese"', '"clinique"', '"doutes"'):
        assert attendu in texte

def test_longueur():
    assert longueur("a\nb") == 4

@pytest.mark.parametrize("reponse", ["Voici le compte rendu", '{"anamnese": "a"}',
                                     '{"anamnese": "a", "clinique": 3}'])
def test_reponse_refusee(reponse):
    with pytest.raises(ReponseInvalide):
        analyser(reponse)

def test_aucun_nom_envoye(consultation_exemple):
    demande = faux('{"anamnese": "a", "clinique": "b"}')
    rediger(consultation_exemple, demande)
    envoye = str(demande.appels)
    assert "Filou" not in envoye and "Exemple" not in envoye

def test_un_seul_nouvel_essai(consultation_exemple):
    demande = faux("oups", "oups")
    with pytest.raises(ReponseInvalide):
        rediger(consultation_exemple, demande)
    assert len(demande.appels) == 2
```

Ajouter `test_entree_separe_fiche_et_paroles`, `test_reponse_dans_un_bloc_de_code` et `test_trop_long_demande_de_condenser` (3001 caractères puis un texte court : 2 appels, le court est rendu, le second message contient « condense »).

- [ ] **Étape 2 :** `pytest tests/test_consignes.py tests/test_compte_rendu.py -v`. Attendu : échec, modules absents.
- [ ] **Étape 3 :** écrire les deux modules.
- [ ] **Étape 4 :** relancer. Attendu : tout réussit.
- [ ] **Étape 5 :** commit `feat: consignes de la trame et redaction`.

## Tâche 6 : les contrôles du compte rendu

**Fichiers (créer) :** `moteur/controles.py`, `tests/test_controles.py`.

**Utilise :** `Consultation`, `Locuteur` (tâche 4), `CompteRendu`, `Doute`, `longueur` (tâche 5).

**Interfaces fournies :**

```python
def nombres(texte: str) -> set[str]
def controler(cr: CompteRendu, c: Consultation) -> tuple[Doute, ...]   # c déjà anonymisée ou non
```

**`nombres`** : convertir les nombres dits avec `text2num` (`alpha2digit(texte, "fr", threshold=0)`), relever les nombres, mettre un point décimal et retirer les zéros inutiles. Deux nombres séparés par une seule espace, le second à un chiffre, ajoutent aussi `a.b` (« trente-huit six » donne `38.6`).

**`controler`** rend un doute par ligne et par raison, avec la ligne comme extrait :

| Cas | Raison affichée |
| --- | --- |
| aucune parole `VETO` | Aucune parole identifiée comme venant du vétérinaire |
| champ plus long que sa place | Trop long : N caractères pour P disponibles |
| Clinique : nombre absent des paroles `VETO` mais dit en `INCERTAIN` | Chiffre dit par une voix incertaine |
| Clinique : dit seulement par `AUTRE` | Chiffre dit par une autre personne |
| Clinique : dit par personne (la fiche ne compte pas) | Chiffre introuvable dans l'enregistrement |
| Anamnèse : dit par personne | Chiffre introuvable dans l'enregistrement |
| nombre suivi d'une unité (kg, mg, µg, g, ml, millilitre, UI, comprimé, goutte, pipette, sachet) | Poids ou dose : à vérifier |
| Clinique : « normal » (et ses accords), « RAS » ou « rien à signaler » sans que le vétérinaire l'ait dit | « Normal » non dit par le vétérinaire |
| Clinique : ligne d'au moins 3 mots de 4 lettres ou plus, dont 60 % viennent d'`AUTRE` et sont absents de `VETO` (les lignes « non mentionné » sont ignorées) | Semble venir d'une autre personne |

Le dénominateur d'une échelle (`/4`, `/5`, `/6`, `/9`, `/10`) n'est pas contrôlé.

- [ ] **Étape 1 : écrire les tests.** `consultation(veto=..., autre=..., incertain=..., dernier_poids=...)` fabrique le cas ; `raisons(...)` rend les raisons produites pour un texte de Clinique.

```python
@pytest.mark.parametrize("dit, attendu", [
    ("trente-huit virgule six", "38.6"), ("trente-huit six", "38.6"),
    ("douze virgule quatre kilos", "12.4"), ("une fois par jour", "1"),
    ("fréquence cardiaque cent dix", "110"), ("T 38,60", "38.6"),
    ("souffle deux sur six", "2")])
def test_nombres(dit, attendu):
    assert attendu in nombres(dit)

def test_poids_du_proprietaire_signale():
    c = consultation(veto="je l'examine", autre="il fait 15 kilos je crois")
    assert "Chiffre dit par une autre personne" in raisons("Poids 15 kg", c)

def test_poids_repris_de_la_fiche_signale():
    c = consultation(veto="je l'examine", dernier_poids="12,1 kg le 03/05/2026")
    assert "Chiffre introuvable dans l'enregistrement" in raisons("Poids 12,1 kg", c)

def test_chiffres_du_veterinaire_acceptes():
    c = consultation(veto="température trente-huit virgule six, note d'état corporel cinq")
    assert raisons("T 38,6 °C\nNEC 5/9", c) == set()

def test_dose_toujours_signalee():
    c = consultation(veto="un demi comprimé, 20 mg")
    assert "Poids ou dose : à vérifier" in raisons("20 mg matin et soir", c)
```

Ajouter un test par autre ligne du tableau, dont `test_normal_dit_par_le_veterinaire` qui ne signale rien.

- [ ] **Étape 2 :** `pytest tests/test_controles.py -v`. Attendu : échec, module absent.
- [ ] **Étape 3 :** écrire `controles.py`.
- [ ] **Étape 4 :** `pytest -v`. Attendu : tout réussit.
- [ ] **Étape 5 :** commit `feat: controles du compte rendu`.

## Tâche 7 : la commande d'essai et les consultations fictives

**Fichiers :** compléter `moteur/cli.py` et `README.md` ; créer `exemples/01_otite.json`, `exemples/02_vaccin.json`, `exemples/03_pieges.json`, `docs/essais.md`, `tests/test_cli.py`, `tests/test_exemples.py`.

**Utilise :** `charger`, `anonymiser`, `rediger`, `controler`, `longueur`, `demander`, `lister_modeles`, `jeton_valide`.

**Interfaces fournies :** commande `python -m moteur rediger <fichier.json> [--modele X]` et `afficher(cr: CompteRendu, c: Consultation, secondes: float) -> str`.

**Affichage :** `ANAMNÈSE (N/place)` puis le texte, `CLINIQUE (N/place)` puis le texte, `À VÉRIFIER (k)` avec une ligne `- [champ] raison : extrait` par doute (ceux de ChatGPT puis ceux des contrôles, sans doublon), puis `Rédigé en X s`. Rien n'est écrit sur le disque.

**Consultations fictives** (aucun nom réel) :

| Fichier | Contenu | Pièges |
| --- | --- | --- |
| `01_otite.json` | l'exemple de la trame : 5 jours de grattage, baignade, 12,4 kg, 38,6 °C, FC 110, oreille gauche, traitement 7 jours, contrôle à 10 jours | bavardages |
| `02_vaccin.json` | rappel de vaccin, nom et lot inventés, constantes | question du propriétaire sur l'alimentation |
| `03_pieges.json` | consultation digestive | poids annoncé par le propriétaire, dose corrigée par le vétérinaire, voix incertaine, hypothèse dite par le propriétaire, poids ancien dans la fiche, noms à retirer |

**`docs/essais.md`** : pour chaque exemple, date, modèle, durée, puis les cases « rien d'inventé », « aucune parole du propriétaire dans Clinique », « chaque piège traité », « aucune dose ou constante fausse sans signalement », « délai acceptable ».

- [ ] **Étape 1 : écrire les tests.** `faux_chatgpt` remplace `demander` et `lister_modeles` par des réponses fixes dont le compte rendu contient le mot « otite ».

```python
@pytest.mark.parametrize("fichier", sorted(Path("exemples").glob("*.json")))
def test_exemples_se_chargent(fichier):
    c = charger(fichier)
    assert any(s.locuteur is Locuteur.VETO for s in c.segments)

def test_rediger_affiche_champs_et_doutes(faux_chatgpt, capsys):
    assert main(["rediger", "exemples/01_otite.json"]) == 0
    sortie = capsys.readouterr().out
    for attendu in ("ANAMNÈSE (", "CLINIQUE (", "À VÉRIFIER (", "Rédigé en"):
        assert attendu in sortie

def test_rien_ecrit_sur_le_disque(faux_chatgpt, tmp_path, monkeypatch):
    monkeypatch.setenv("MOTEUR_DONNEES", str(tmp_path))
    assert main(["rediger", "exemples/01_otite.json"]) == 0
    for f in tmp_path.rglob("*"):
        assert f.is_dir() or b"otite" not in f.read_bytes().lower()
```

- [ ] **Étape 2 :** `pytest tests/test_cli.py tests/test_exemples.py -v`. Attendu : échec, commande `rediger` inconnue.
- [ ] **Étape 3 :** écrire la commande, les trois exemples et la grille.
- [ ] **Étape 4 :** `pytest -v`. Attendu : tout réussit.
- [ ] **Étape 5 :** commit `feat: commande rediger et consultations fictives`.
- [ ] **Étape 6, essai réel (avec vous) :** lancer les trois exemples avec le compte connecté, comparer au besoin deux modèles, faire relire les résultats par le vétérinaire et remplir `docs/essais.md`. Le lot 1 est validé si aucune dose ou constante fausse ne passe sans signalement et si aucune parole du propriétaire n'arrive dans Clinique ; sinon on ajuste les consignes ou les contrôles et on recommence.
