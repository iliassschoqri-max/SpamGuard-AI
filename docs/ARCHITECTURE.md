# Architecture — SpamGuard AI v3.2

Ce document décrit les composants, les flux de données et les décisions de conception
du prototype.

## 1. Vue d'ensemble

```text
┌──────────────────────────── Navigateur ────────────────────────────┐
│ React 18 + Vite + Tailwind (SPA)                                   │
│ pages/ : Dashboard, Messages, MessageDetail, History, Imports,     │
│          LinkAnalyzer, Notifications, Settings, Login, Register    │
│ api/client.js : fetch + JWT (localStorage) + gestion 401           │
└───────────────────────────────┬────────────────────────────────────┘
                                │ HTTP JSON / multipart
                                │ dev: proxy Vite ; prod: Nginx /api
┌───────────────────────────────▼────────────────────────────────────┐
│ FastAPI (backend/app)                                              │
│                                                                    │
│  Routers        Services                  ML                       │
│  ─ auth         ─ analysis.py            ─ registry.py            │
│  ─ messages     ─ extraction.py          ─ text_signals.py        │
│  ─ links        ─ imports.py             ─ url_features.py        │
│  ─ history      ─ gmail.py               ─ url_rules.py           │
│  ─ statistics   ─ sms_gateway.py         ─ url_model.py           │
│  ─ notifications                                          │        │
│  ─ model                                                   ▼        │
│  ─ gmail                                         joblib artifacts  │
│  ─ sms_gateway                                   nlp/ + url/       │
│                                                                    │
│  deps.py (DbSession, CurrentUser) · security.py · schemas.py       │
└───────────────────────────────┬────────────────────────────────────┘
                                │ SQLAlchemy 2
                     ┌──────────▼──────────┐
                     │ SQLite (prototype)  │
                     │ 8 tables métier     │
                     └─────────────────────┘

Sources : Gmail OAuth/PubSub · SMS Gateway webhook · Import CSV/JSON/TXT · API/UI
```

## 2. Composants backend

| Fichier | Responsabilité |
| --- | --- |
| `app/main.py` | Création FastAPI, CORS, montage des routers sous `/api`, lifespan (`init_db` + chargement des modèles), `/health`. |
| `app/config.py` | `Settings` Pydantic (`.env` racine + `backend/.env`), chemins d'artefacts, limites d'import. |
| `app/database.py` | Engine SQLAlchemy, `SessionLocal`, `get_db`, `init_db`. |
| `app/models.py` | Tables et relations ORM. |
| `app/schemas.py` | Contrat d'API (requêtes/réponses), validation Pydantic. |
| `app/security.py` | PBKDF2 (mots de passe), JWT HMAC-SHA256, Fernet (secrets), HMAC webhook, SHA-256. |
| `app/deps.py` | Injection `DbSession` et `CurrentUser` (Bearer token). |
| `app/services/analysis.py` | Orchestration : classifie un message, analyse chaque URL, persiste, crée les alertes. |
| `app/services/extraction.py` | Extraction et normalisation des URL (sans visite réseau). |
| `app/services/imports.py` | Parsing CSV/JSON/TXT, validation, déduplication, job de fond. |
| `app/services/gmail.py` | OAuth, échange de tokens, synchronisation, actions de labels. |
| `app/services/sms_gateway.py` | Parsing des payloads fournisseurs, résolution du numéro, vérification HMAC. |
| `app/routers/*` | Exposition HTTP, filtrage, pagination, contrôle d'accès. |

### Routeurs montés

```text
/api/auth          inscription, connexion, profil, OAuth Gmail (start/callback)
/api/gmail         statut, sync, webhook Pub/Sub, déconnexion
/api/sms/gateway   configure, status, disconnect, webhook, simulate
/api/messages      classify, CRUD lecture, actions, import(s)
/api/links         analyze
/api/history       historique unifié
/api/statistics    agrégats du dashboard
/api/model         current, reload
/api/notifications list, read, read-all
```

Ordre important dans `messages.py` : les routes statiques (`/classify`, `/import`,
`/imports`, `/import/{id}`) sont déclarées **avant** `/{message_id}` pour éviter les
collisions de routage.

## 3. Modèle de données

```text
User 1───N GmailAccount
User 1───N SMSGatewayConfig
User 1───N Message 1───1 Classification
                 │
                 └───N ExtractedLink 1───N URLPrediction
User 1───N ImportJob 1───N Message (import_id)
User 1───N Notification ──0..1 Message
```

- **User** : email unique, hash de mot de passe, nom.
- **GmailAccount** : tokens chiffrés (Fernet), adresse, `history_id`, expiration du watch.
- **SMSGatewayConfig** : fournisseur, numéro Gateway, secret webhook chiffré, état.
- **Message** : `source_type` (EMAIL/SMS), expéditeur/destinataire/objet/contenu,
  `content_hash` (déduplication), dates, `import_id`, `gmail_message_id`, `is_read`.
- **Classification** : verdict SPAM/HAM, confiance, indicateurs JSON, nom/version du
  modèle, `run_id` MLflow, version du dataset.
- **ExtractedLink** : URL originale, domaine normalisé, niveau de risque, indicateurs.
- **URLPrediction** : verdict PHISHING/LÉGITIME/À VÉRIFIER, confiance, risque, traçabilité.
- **ImportJob** : statut `pending|running|completed|failed`, compteurs, rapport JSON.
- **Notification** : texte privacy-safe, `is_read`, lien optionnel vers le message.

La déduplication s'appuie sur `sha256("SOURCE:contenu normalisé")` ; pour le webhook SMS,
l'`external_id` fournisseur est également vérifié.

## 4. Flux détaillés

### 4.1 Classification d'un message

1. `POST /api/messages/classify` valide la requête (`ClassifyRequest`).
2. `analyze_message` calcule `content_hash`, crée `Message`, flush pour obtenir l'ID.
3. NLP : `get_nlp_model().predict(objet + "\n" + contenu)` → verdict + confiance.
4. `signals_with_labels` ajoute des indicateurs explicatifs (mots-clés, urgence, etc.).
   Si confiance < 0,60, un indicateur `low_confidence` est ajouté.
5. Pour chaque URL extraite : `analyze_url` (modèle + règles) → `ExtractedLink` +
   `URLPrediction`.
6. Notifications : SPAM et/ou lien à risque (HIGH ou PHISHING), sans contenu du message.
7. Commit et retour du détail au client.

Le verdict du lien **ne conditionne jamais** le verdict du message, et inversement.

### 4.2 Import de fichier

1. `POST /api/messages/import` (multipart `file` + `channel`).
2. `create_import` valide extension (`.csv/.json/.txt`), taille et encodage UTF-8.
3. Parsing : colonnes reconnues (`content/text/message`, `sender/from`, `subject`,
   `received_at`, `source_type`…). Les lignes invalides vont dans `report`.
4. `ImportJob` créé (`pending`) ; la réponse `202` renvoie l'ID.
5. `BackgroundTasks` exécute `process_import_job` : `running`, analyse séquentielle,
   déduplication, mise à jour des compteurs, puis `completed` (ou `failed`).
6. Le frontend interroge `GET /messages/imports` toutes les 3 s tant qu'un job est actif.

### 4.3 Gmail

1. `GET /api/auth/gmail` génère un `state` JWT signé et l'URL d'autorisation Google.
2. Google redirige vers `/api/auth/gmail/callback` ; le `state` est vérifié, le code
   échangé, les tokens chiffrés et stockés, le compte marqué connecté.
3. `POST /api/gmail/sync` liste les messages récents (`gmail.readonly`), les normalise et
   appelle `analyze_message`.
4. `POST /api/gmail/webhook` reçoit les notifications Pub/Sub et déclenche une
   synchronisation incrémentale.
5. Les actions (archive/spam/inbox/trash) ne sont appliquées qu'après un clic utilisateur
   via `POST /api/messages/{id}/actions`.

### 4.4 SMS Gateway

1. L'utilisateur configure un numéro (`/sms/gateway/configure`) et un secret webhook.
2. Le fournisseur poste un JSON sur `/api/sms/gateway/webhook`.
3. Le backend identifie le compte via le numéro destinataire, vérifie la signature
   HMAC-SHA256 du corps brut, déduplique, puis analyse le SMS comme un message.
4. `POST /api/sms/gateway/simulate` permet un test hors-ligne authentifié.

Voir [SMS_GATEWAY.md](SMS_GATEWAY.md).

## 5. Machine Learning à l'exécution

- `registry.py` charge paresseusement les artefacts (`joblib`) et expose
  `get_nlp_model`, `get_url_model`, `reload_models`, `model_info`.
- En cas d'artefact absent/illisible, un classifieur heuristique de secours est utilisé
  (`stage = "fallback"`), ce qui évite un démarrage en échec.
- `url_model.py` encapsule XGBoost pour convertir les labels texte en entiers et
  inversement.
- Les seuils URL sont `high_threshold = 0.70` et `low_threshold = 0.30` :
  probabilité ≥ 0,70 → PHISHING ; ≤ 0,30 → LEGITIMATE ; sinon A_VERIFIER.
- `POST /api/model/reload` recharge les champions sans redémarrer l'API.

Détails d'entraînement et de reproductibilité : [MLOPS.md](MLOPS.md).

## 6. Sécurité

- **Authentification** : JWT HMAC-SHA256 signé avec `JWT_SECRET`, claim `sub` = user id,
  expiration configurable ; dépendance `CurrentUser` sur toutes les routes privées.
- **Mots de passe** : PBKDF2-HMAC-SHA256, sel aléatoire, comparaison à temps constant.
- **Secrets** : tokens Gmail et secret webhook SMS chiffrés via Fernet
  (`ENCRYPTION_KEY`).
- **Webhook SMS** : HMAC-SHA256 hexadécimal sur le corps brut, en-tête configurable,
  vérification à temps constant, rejet 401.
- **URL** : aucune requête sortante ; `is_private_host` et garde-fous SSRF.
- **Entrées** : bornes Pydantic (longueurs, énumérations), limites d'import, validation
  d'extension et d'encodage.
- **CORS** : liste explicite d'origines.
- **Actions** : jamais automatiques ; confirmation UI pour les actions destructrices.
- **Vie privée** : les notifications ne contiennent pas le texte des messages.

## 7. Décisions de conception

| Décision | Raison |
| --- | --- |
| JWT/PBKDF2 en stdlib plutôt que `python-jose`/`passlib` | Moins de dépendances fragiles, comportement explicite et testable. |
| SQLite | Simplicité de démo/CI ; l'URL SQLAlchemy permet PostgreSQL sans changer le code. |
| Deux modèles séparés | Exigence : verdict message et verdict lien indépendants. |
| `content_hash` | Déduplication déterministe entre imports, Gmail et SMS. |
| `BackgroundTasks` | Import asynchrone sans infrastructure externe pour le prototype. |
| Artefacts committés | L'API doit démarrer sans réentraînement ; les runs restent dans MLflow. |
| Règles + ML pour l'URL | Explicabilité et robustesse face aux cas hors distribution. |

## 8. Limites et évolutions

- Passer à PostgreSQL + Alembic pour les migrations.
- Externaliser les imports (Celery/RQ + Redis) et les webhooks longs.
- Ajouter le rafraîchissement automatique des tokens Gmail.
- Mettre en place un rate limiting (webhooks, auth, imports).
- Observabilité : logs structurés, métriques Prometheus, traces.
- Tests de charge et tests de sécurité (fuzzing des parseurs d'import/webhook).
