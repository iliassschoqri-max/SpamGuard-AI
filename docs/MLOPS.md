# MLOps & reproductibilité — SpamGuard AI

Ce document décrit la génération des données, l'entraînement, le suivi des expériences,
la sélection des champions et le contrat des artefacts consommés par l'API.

## 1. Objectifs

- **Reproductibilité** : mêmes données + mêmes paramètres ⇒ mêmes splits et mêmes
  artefacts (seed fixe, versions de datasets, DVC).
- **Traçabilité** : chaque modèle référence son `run_id` MLflow, la version du dataset,
  son algorithme, sa configuration et ses métriques.
- **Séparation train / validation / test** : sélection sur la validation, **une seule**
  évaluation finale sur le test.
- **Service** : l'API charge des artefacts versionnés et peut les recharger à chaud.

## 2. Arborescence

```text
ml/
├── common/
│   ├── data.py          # chemins, hash, splits stratifiés, métriques binaires
│   └── tracking.py      # helpers MLflow (runs, modèle, alias)
├── data/
│   ├── generate_datasets.py
│   ├── raw/             # datasets bruts (générés)
│   └── processed/
│       ├── nlp/         # train/val/test + dataset_info.json
│       └── url/         # train/val/test + dataset_info.json
├── nlp/
│   ├── prepare.py       # nettoyage, dédup, split
│   └── train.py         # 4 candidats, champion, artefacts, MLflow
├── url/
│   ├── prepare.py
│   └── train.py
└── run_all.py           # enchaîne toutes les étapes
```

Paramètres centralisés dans `params.yaml`, pipeline dans `dvc.yaml`.

## 3. Données

Les datasets sont **synthétiques** et générés localement (aucun téléchargement) :

```powershell
python -m ml.data.generate_datasets
```

| Dataset | Lignes brutes | Lignes après dédup | Train / Val / Test | Version |
| --- | --- | --- | --- | --- |
| NLP (Email + SMS) | 823 | 823 | 575 / 124 / 124 | `08ebac209673` |
| URL | 2474 | 2474 | 1731 / 371 / 372 | `37641ad0f591` |

- **NLP** : 420 SMS / 403 emails, 494 SPAM / 329 HAM.
- **URL** : 1323 PHISHING / 1151 LEGITIMATE, features calculées à partir de la chaîne.

La **version du dataset** est le préfixe (12 caractères) du SHA-256 du fichier brut source
(`ml/common/data.py::dataset_version`). Toute modification des données produit donc une
nouvelle version, propagée dans les métadonnées des modèles.

### Préparation

```powershell
python -m ml.nlp.prepare
python -m ml.url.prepare
```

- NLP : normalisation des espaces, suppression des textes vides, déduplication sur
  `subject + content`, split stratifié 70 / 15 / 15.
- URL : normalisation du schéma, filtrage des labels, suppression des hôtes invalides,
  déduplication sur l'URL, split stratifié.
- La déduplication a lieu **avant** le split pour éviter toute fuite train/test.

## 4. Entraînement

```powershell
python -m ml.nlp.train
python -m ml.url.train
# ou tout enchaîner :
python -m ml.run_all
```

### NLP

Pipeline scikit-learn : `TfidfVectorizer` (1–2 grammes, `max_features=5000`,
`sublinear_tf`, accents normalisés) + classifieur.

Candidats comparés sur la validation :

| Algorithme | Configuration | Val F1 | Val FPR | Latence |
| --- | --- | --- | --- | --- |
| Naive Bayes | `alpha=0.1` | 0.9868 | 0.0408 | 0.673 ms |
| Naive Bayes | `alpha=1.0` | 0.9868 | 0.0408 | 0.729 ms |
| Logistic Regression | `C=1.0`, `max_iter=300` | 0.9868 | 0.0408 | 0.811 ms |
| **Logistic Regression** | **`C=5.0`, `max_iter=500`** | **1.0000** | **0.0000** | **0.742 ms** |

Champion : `spamguard-nlp-classifier`, test F1 = 1.0, précision = 1.0, rappel = 1.0,
FPR = 0.0 (jeu synthétique).

### URL

Features : 21 variables calculées **sans requête réseau** (`url_length`, entropie de
l'hôte, TLD suspect, mots-clés, IP dans l'hôte, `@`, punycode, port, etc.).

Candidats :

| Algorithme | Configuration | Val F1 | Latence |
| --- | --- | --- | --- |
| **Random Forest** | **200 arbres, profondeur 20** | **1.0000** | **41.3 ms** |
| Random Forest | 400 arbres, profondeur illimitée | 1.0000 | 66.7 ms |
| XGBoost | 200 arbres, profondeur 4, lr 0.1 | 1.0000 | 1.06 ms |
| XGBoost | 400 arbres, profondeur 6, lr 0.05 | 1.0000 | 1.08 ms |

À métriques identiques, le départage se fait par `(f1, precision, -fpr)` puis par ordre
de candidats : la Random Forest 200/20 est donc championne, bien que XGBoost soit
nettement plus rapide. Pour promouvoir XGBoost, réordonner les candidats ou intégrer la
latence au score dans `ml/url/train.py`.

Seuils de décision : `p(PHISHING) ≥ 0.70` → PHISHING, `≤ 0.30` → LEGITIMATE, sinon
A_VERIFIER. Les métriques binaires comparent PHISHING au reste.

### Reproductibilité

- `random_state = 42` pour les splits et les modèles (`params.yaml`).
- `n_jobs = -1` n'affecte pas les résultats, seulement le temps de calcul.
- DVC suit les dépendances/ sorties de chaque étape :

```powershell
dvc repro        # rejoue uniquement ce qui a changé
dvc dag          # visualise le graphe
```

## 5. MLflow

- Tracking : **SQLite** (`sqlite:///mlflow.db`) car les versions récentes de MLflow
  n'acceptent plus le file store pour le registry.
- Expériences : `spamguard-nlp`, `spamguard-url`.
- Un run par candidat + un run d'évaluation test du champion.
- Modèles enregistrés : `spamguard-nlp-classifier`, `spamguard-url-classifier`.
- Sérialisation `cloudpickle` pour éviter les contrôles de confiance skops sur les
  arbres scikit-learn.
- L'alias `champion` est posé lorsque le registry retourne une version.

```powershell
mlflow ui --backend-store-uri sqlite:///mlflow.db
# puis http://localhost:5000
```

Le suivi est **non bloquant** : si MLflow échoue, l'entraînement continue et les artefacts
sont quand même écrits sur disque.

## 6. Contrat des artefacts

Répertoires : `backend/app/ml/artifacts/nlp/` et `backend/app/ml/artifacts/url/`.

| Fichier | Contenu |
| --- | --- |
| `model.joblib` | Pipeline NLP, ou `{estimator, feature_names}` pour l'URL. |
| `metadata.json` | `name`, `version`, `stage`, `run_id`, `dataset_version`, `labels`, `algorithm`, `config`, `val_metrics`, `test_metrics`, seuils (URL), `trained_at`. |
| `metrics.json` | Version du dataset, tous les candidats et le champion. |

`backend/app/ml/registry.py` charge ces fichiers au démarrage (lifespan) et expose
`model_info()` (utilisé par `/api/statistics` et `/api/model/current`). En cas d'échec de
chargement, un modèle heuristique de secours prend le relais (`stage = "fallback"`).

Après un nouvel entraînement :

```powershell
curl -X POST http://localhost:8000/api/model/reload `
  -H "Authorization: Bearer <token>"
```

## 7. Évaluation et promotion

- La sélection se fait **uniquement sur la validation**.
- Le test n'est utilisé qu'une fois, pour le rapport final.
- Les seuils cibles de `params.yaml` (précision, rappel, F1, FPR, latence) servent
  d'objectifs de validation, pas de garde-fous automatiques dans cette version.
- Piste d'amélioration : ajouter un quality gate (refus de promotion si les seuils ne
  sont pas atteints) et comparer le nouveau champion au champion courant.

## 8. Limites et prochaines étapes

- Les données synthétiques rendent les scores parfaits non représentatifs. Intégrer des
  corpus réels (SMS Spam Collection, PhishTank, URLhaus, OpenPhish) et refaire
  l'évaluation.
- Ajouter une validation croisée et des intervalles de confiance.
- Surveiller la dérive (distribution des features URL, vocabulaire NLP).
- Automatiser la promotion via un pipeline CI/CD (DVC + MLflow Registry + quality gate).
- Versionner les artefacts de manière externe (registre d'objets) plutôt que de les
  committer, pour les gros modèles.
