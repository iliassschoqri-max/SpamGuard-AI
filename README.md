# SpamGuard AI v3.2

**Plateforme intelligente de détection des spams, SMS suspects et liens de phishing.**

SpamGuard AI combine un classifieur NLP (SPAM / HAM) et un modèle Machine Learning
indépendant pour les URL (PHISHING / LÉGITIME / À VÉRIFIER). Le projet couvre toute la
chaîne : collecte et import de messages, connexion Gmail OAuth, webhook SMS Gateway,
API FastAPI, interface React, pipelines MLOps reproductibles (DVC + MLflow), tests et
déploiement Docker.

> Projet académique (module DAAI). Les jeux de données fournis sont **synthétiques** :
> les scores parfaits ci-dessous illustrent la chaîne MLOps, pas une performance en
> production.

---

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Architecture](#architecture)
- [Stack technique](#stack-technique)
- [Démarrage rapide](#démarrage-rapide)
- [Variables d'environnement](#variables-denvironnement)
- [Pipelines Machine Learning](#pipelines-machine-learning)
- [Tests et qualité](#tests-et-qualité)
- [Déploiement Docker](#déploiement-docker)
- [Structure du dépôt](#structure-du-dépôt)
- [API](#api)
- [Sécurité et vie privée](#sécurité-et-vie-privée)
- [Limites connues](#limites-connues)
- [Documentation](#documentation)

---

## Fonctionnalités

- **Deux verdicts indépendants** : le message (SPAM/HAM) et chaque lien qu'il contient
  (PHISHING/LÉGITIME/À VÉRIFIER) sont évalués séparément, avec leurs propres modèles,
  versions et indicateurs.
- **Tableau de bord** : volumes Email/SMS, tendance 7 jours, répartition des verdicts,
  alertes, modèles actifs.
- **Messages** : liste filtrable (canal, verdict, risque, recherche), détail complet,
  actions manuelles (lu/non lu, archivage, spam, inbox, corbeille) appliquées à Gmail.
- **Import de fichiers** : CSV / JSON / TXT, validation UTF-8, limite de taille et de
  lignes, déduplication, traitement en arrière-plan et rapport détaillé.
- **Gmail OAuth 2.0** : connexion, synchronisation, webhook Pub/Sub, déconnexion.
- **SMS Gateway** : configuration d'un numéro, webhook signé HMAC SHA-256, déduplication,
  simulation hors-ligne.
- **Analyseur de liens** : 21 features URL, règles de sécurité complémentaires
  (domaines ressemblants, raccourcisseurs, IP privées, etc.), aucune requête réseau.
- **MLOps** : datasets versionnés (DVC), suivi des runs (MLflow), sélection du champion,
  artefacts avec métadonnées, rechargement à chaud (`POST /api/model/reload`).
- **Sécurité** : JWT HMAC-SHA256, mots de passe PBKDF2-HMAC-SHA256, secrets chiffrés
  (Fernet), CORS, validation stricte, notifications sans contenu sensible.
- **Qualité** : 10 tests API de bout en bout, build frontend, CI GitHub Actions, images
  Docker multi-stage.

---

## Architecture

```text
┌──────────────────────┐        /api        ┌─────────────────────────────┐
│  React + Tailwind    │ ─────────────────▶ │        FastAPI (v3.2)       │
│  Vite SPA (5173)     │                    │  Auth · Messages · Gmail    │
└──────────────────────┘                    │  SMS · Links · Stats ...    │
                                            └───────┬────────────┬────────┘
                                                    │            │
                                     ┌──────────────▼───┐   ┌────▼─────────────────┐
                                     │ SQLite / SQLAlchemy│   │  ML inference        │
                                     │ Users, Messages,  │   │  NLP (TF-IDF + LR)   │
                                     │ Classifications…  │   │  URL (RF/XGBoost)    │
                                     └───────────────────┘   └────┬─────────────────┘
                                                                  │ joblib
                                                     ┌────────────▼────────────┐
                                                     │ backend/app/ml/artifacts │
                                                     │ nlp/ + url/ (metadata)   │
                                                     └────────────▲────────────┘
                                                                  │
                                            ┌─────────────────────┴──────────────┐
                                            │  MLOps: ml/ (prepare, train),       │
                                            │  DVC (dvc.yaml) + MLflow (sqlite)   │
                                            └────────────────────────────────────┘

Entrées : Gmail OAuth/PubSub · SMS Gateway webhook signé · Import CSV/JSON/TXT · Saisie manuelle
```

Flux principal d'un message :

1. Le message est normalisé et dédupliqué (`content_hash`).
2. Le texte (`objet + contenu`) est classifié par le modèle NLP champion.
3. Chaque URL extraite est analysée par le modèle URL + les règles.
4. Classification, liens, prédictions et indicateurs sont persistés.
5. Une notification privacy-safe est créée si SPAM et/ou lien à risque.
6. Aucune action (archivage/suppression) n'est exécutée automatiquement.

---

## Stack technique

| Couche | Technologies |
| --- | --- |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, Uvicorn |
| Base de données | SQLite (dev/CI) — URL SQLAlchemy interchangeable (PostgreSQL conseillé en prod) |
| NLP | scikit-learn (TF-IDF + Logistic Regression / Naive Bayes) |
| URL | scikit-learn Random Forest, XGBoost, 21 features + règles |
| Frontend | React 18, React Router 6, Vite 5, Tailwind CSS 3 |
| MLOps | DVC, MLflow (tracking SQLite), joblib |
| Sécurité | JWT HMAC-SHA256, PBKDF2-HMAC-SHA256, Fernet, HMAC webhook |
| Qualité / Ops | pytest, GitHub Actions, Docker, Nginx |

---

## Démarrage rapide

### Prérequis

- Python **3.12** (les wheels XGBoost/scikit-learn sont validées sur 3.12)
- Node.js **20+** et npm
- Git
- Optionnel : Docker Desktop

### 1. Environnement et dépendances backend

Depuis la racine du dépôt :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Windows PowerShell
# source .venv/bin/activate            # macOS / Linux

python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

> `requirements.txt` inclut aussi MLflow et DVC pour entraîner et versionner les modèles.
> Pour uniquement servir l'API, vous pouvez installer le sous-ensemble FastAPI + sklearn.

### 2. Configuration

```powershell
Copy-Item .env.example .env
```

Éditez `.env` : générez au minimum `SECRET_KEY`, `JWT_SECRET` et `ENCRYPTION_KEY`
(voir la section [Variables d'environnement](#variables-denvironnement)).
Sans configuration Gmail, l'application reste pleinement utilisable (import + SMS).

### 3. Lancer l'API

```powershell
Set-Location backend
python -m uvicorn app.main:app --reload --port 8000
```

- API : <http://localhost:8000>
- Swagger : <http://localhost:8000/api/docs>
- Santé : <http://localhost:8000/health>

### 4. Lancer le frontend

Dans un second terminal :

```powershell
Set-Location frontend
npm install
npm run dev
```

Ouvrez <http://localhost:5173>, créez un compte puis explorez les pages. Le proxy Vite
redirige `/api` vers `http://localhost:8000`.

### 5. Premier parcours conseillé

1. **Paramètres → Simuler un SMS** avec un texte promotionnel contenant une URL.
2. Ouvrez le message depuis **Tableau de bord** ou **Messages**.
3. Testez **Analyseur de liens** avec `http://paypa1-secure-login.xyz/verify-account`.
4. Importez un fichier CSV via **Import de fichiers**.
5. Consultez les notifications, l'historique et les modèles actifs.

Exemple de CSV :

```csv
content,sender,subject,source_type
"Vous avez gagné un iPhone, cliquez ici http://promo.xyz/win",+212600000000,Gagnant,SMS
"Réunion déplacée à 15h en salle B",chef@example.com,Planning,EMAIL
```

> Une colonne `source_type`/`canal` dans le fichier a priorité sur le canal sélectionné.

---

## Variables d'environnement

Le backend lit `.env` à la racine **et** dans `backend/` (voir `backend/app/config.py`).
Toutes les clés sont documentées dans `.env.example`. L'essentiel :

| Variable | Rôle | Défaut dev |
| --- | --- | --- |
| `SECRET_KEY` | Clé applicative | valeur de dev à changer |
| `JWT_SECRET` | Signature des JWT | valeur de dev à changer |
| `ENCRYPTION_KEY` | Clé Fernet pour secrets stockés | valeur de dev à changer |
| `DATABASE_URL` | URL SQLAlchemy | `sqlite:///backend/spamguard.db` |
| `CORS_ORIGINS` | Origines frontend autorisées | `http://localhost:5173,…` |
| `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` | OAuth Gmail (optionnel) | vide |
| `GMAIL_REDIRECT_URI` | Callback OAuth | `http://localhost:8000/api/auth/gmail/callback` |
| `SMS_WEBHOOK_SECRET` | Secret HMAC du webhook SMS | valeur de dev à changer |
| `SMS_SIGNATURE_HEADER` | En-tête de signature | `x-spamguard-signature` |
| `MLFLOW_TRACKING_URI` | Store MLflow | `sqlite:///mlflow.db` |
| `MAX_IMPORT_SIZE_MB` / `MAX_IMPORT_ROWS` | Limites d'import | 10 Mo / 5000 |

Génération de secrets :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Le frontend utilise `VITE_API_URL` (défaut `/api`, voir `frontend/.env.example`).

---

## Pipelines Machine Learning

Tout est reproductible depuis la racine du dépôt.

```powershell
# Pipeline complet : génération -> préparation -> entraînement NLP + URL
python -m ml.run_all

# Ou via DVC (rejoue uniquement les étapes modifiées)
dvc repro

# Suivi des expériences
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

Étapes détaillées :

```powershell
python -m ml.data.generate_datasets   # datasets synthétiques bruts
python -m ml.nlp.prepare              # split train/val/test + dataset_version
python -m ml.url.prepare
python -m ml.nlp.train                # 4 candidats, champion, MLflow, artefacts
python -m ml.url.train
```

Après un entraînement, l'API recharge les champions avec :

```powershell
curl -X POST http://localhost:8000/api/model/reload -H "Authorization: Bearer <token>"
```

ou depuis **Paramètres → Modèles actifs → Recharger**.

### Résultats actuels (données synthétiques)

| Modèle | Champion | Dataset | Test F1 | Test FPR | Latence |
| --- | --- | --- | --- | --- | --- |
| NLP SPAM/HAM | LogisticRegression `C=5.0` | `08ebac209673` (823 lignes) | 1.000 | 0.000 | ~0.74 ms |
| URL phishing | RandomForest `200/20` | `37641ad0f591` (2474 lignes) | 1.000 | 0.000 | ~39 ms |

Chaque artefact (`model.joblib` + `metadata.json` + `metrics.json`) contient le nom,
la version, le `run_id` MLflow, la version du dataset, les métriques et la configuration.
Une classification `LEGITIMATE` signifie « aucun signal de phishing détecté », pas une
garantie de sécurité.

---

## Tests et qualité

```powershell
Set-Location backend
python -m pytest
# 10 passed

Set-Location ..\frontend
npm run build
```

La suite couvre : santé/modèles, inscription/connexion/JWT, classification et
statistiques, actions, analyse d'URL, imports (succès, doublons, formats invalides),
SMS Gateway (configuration, webhook signé, doublon, signature invalide, simulation),
notifications et statut Gmail non configuré.

La CI GitHub Actions (`.github/workflows/ci.yml`) exécute pytest sur Python 3.12 et
le build Vite sur Node 20.

---

## Déploiement Docker

```powershell
Copy-Item .env.example .env
# éditez les secrets dans .env
docker compose up --build
```

- Frontend : <http://localhost:8080>
- API : <http://localhost:8000/api/docs>
- Données persistantes : volume Docker `spamguard-data` (`/data` dans le conteneur).

Images :

- `backend/Dockerfile` : Python 3.12 slim, utilisateur non-root, healthcheck.
- `frontend/Dockerfile` : build Vite multi-stage servi par Nginx, proxy `/api` vers le
  service `backend`.

> En production : utilisez PostgreSQL, un reverse proxy TLS, des secrets robustes et un
> worker externe (Celery/RQ) pour les imports volumineux.

---

## Structure du dépôt

```text
SpamGuard-AI/
├── backend/
│   ├── app/
│   │   ├── main.py              # application FastAPI + lifespan
│   │   ├── config.py            # settings Pydantic
│   │   ├── database.py          # engine / session / init_db
│   │   ├── models.py            # tables ORM
│   │   ├── schemas.py           # contrat API Pydantic
│   │   ├── security.py          # hash, JWT HMAC, Fernet, HMAC webhook
│   │   ├── deps.py              # session DB + utilisateur courant
│   │   ├── routers/             # auth, messages, links, history, stats, ...
│   │   ├── services/            # analyse, extraction, imports, gmail, sms
│   │   └── ml/                  # inférence + artefacts (nlp/, url/)
│   ├── tests/                   # tests API de bout en bout
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── pages/               # Dashboard, Messages, Imports, Links, Settings…
│   │   ├── components/          # Layout, Badge, charts, etc.
│   │   ├── context/             # AuthContext
│   │   ├── api/client.js        # client HTTP + gestion du token
│   │   └── lib/format.js
│   ├── Dockerfile / nginx.conf
│   └── package.json
├── ml/
│   ├── common/                  # chemins, splits, métriques, tracking MLflow
│   ├── data/                    # génération + datasets bruts/transformés
│   ├── nlp/                     # prepare + train
│   ├── url/                     # prepare + train
│   └── run_all.py
├── docs/                        # architecture, MLOps, SMS, guide utilisateur
├── .github/workflows/ci.yml
├── docker-compose.yml
├── dvc.yaml / params.yaml
└── .env.example
```

---

## API

Préfixe : `/api`. Documentation interactive : `/api/docs`.

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/auth/register` | Créer un compte, retourne un JWT |
| POST | `/auth/login` | Connexion |
| GET | `/auth/me` | Profil courant |
| GET | `/auth/gmail` | Démarrer OAuth Gmail (URL d'autorisation) |
| GET | `/auth/gmail/callback` | Callback OAuth |
| GET | `/gmail/status` | Statut de connexion Gmail |
| POST | `/gmail/sync` | Synchroniser la boîte |
| POST | `/gmail/disconnect` | Déconnecter |
| POST | `/messages/classify` | Classifier un message (NLP + liens) |
| GET | `/messages` | Lister/filtrer/paginer les messages |
| GET | `/messages/{id}` | Détail + classification + liens |
| POST | `/messages/{id}/actions` | lu, non lu, archive, spam, inbox, trash |
| POST | `/messages/import` | Importer un fichier (multipart) |
| GET | `/messages/imports` | Lister les imports |
| GET | `/messages/import/{id}` | Statut/rapport d'un import |
| POST | `/links/analyze` | Analyser une URL (sans la visiter) |
| GET | `/history` | Historique unifié Email + SMS |
| GET | `/statistics` | Statistiques du tableau de bord |
| GET | `/model/current` | Modèles champions + métriques |
| POST | `/model/reload` | Recharger les artefacts |
| GET | `/notifications` | Lister les alertes |
| POST | `/notifications/{id}/read` | Marquer une alerte comme lue |
| POST | `/notifications/read-all` | Tout marquer comme lu |
| POST | `/sms/gateway/configure` | Configurer le numéro Gateway |
| GET | `/sms/gateway/status` | Statut + URL du webhook |
| DELETE | `/sms/gateway/disconnect` | Désactiver |
| POST | `/sms/gateway/webhook` | Webhook entrant signé (HMAC) |
| POST | `/sms/gateway/simulate` | Simulation de SMS |

---

## Sécurité et vie privée

- JWT signés HMAC-SHA256 (implémentation standard library), expiration configurable.
- Mots de passe hashés en PBKDF2-HMAC-SHA256 avec sel aléatoire.
- Secrets Gmail/webhook chiffrés au repos avec Fernet.
- Webhooks SMS authentifiés par HMAC SHA-256 sur le corps brut, comparaison à temps
  constant, déduplication par identifiant externe et empreinte du contenu.
- L'analyseur d'URL **ne visite jamais** les liens : features calculées localement,
  garde-fous contre les hôtes privés (SSRF).
- Aucune action Gmail automatique : chaque archivage/suppression exige un clic explicite.
- Notifications sans contenu du message (uniquement verdict et niveau de confiance).
- Validation stricte des entrées, limites de taille/lignes d'import, CORS restreint.

Ne committez jamais `.env`. Les valeurs par défaut de `config.py` sont **uniquement**
pour le développement.

---

## Limites connues

- Datasets **synthétiques** → les scores de 1.0 ne reflètent pas la performance réelle.
  Remplacez-les par des corpus publics (SMS Spam Collection, PhishTank, URLhaus…) avant
  toute évaluation sérieuse.
- SQLite et `BackgroundTasks` intégrés conviennent à la démo ; pour la charge, utiliser
  PostgreSQL et une file de tâches externe.
- Gmail nécessite un projet Google Cloud, OAuth configuré et, pour Pub/Sub, un topic et
  une souscription.
- Le champion URL est une Random Forest (départage à métriques égales) alors que XGBoost
  est ~40× plus rapide ; la promotion peut être ajustée dans `ml/url/train.py`.
- Pas de rafraîchissement automatique du token Gmail dans cette version prototype.

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [MLOps & reproductibilité](docs/MLOPS.md)
- [Intégration SMS Gateway](docs/SMS_GATEWAY.md)
- [Guide utilisateur](docs/USER_GUIDE.md)

---

**SpamGuard AI v3.2** — Module DAAI · FastAPI · React · scikit-learn · MLflow · DVC.
