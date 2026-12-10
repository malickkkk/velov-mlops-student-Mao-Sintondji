# velov-mlops

Projet fil rouge du cours **Industrialisation de l'IA dans le Cloud** (M2 Data Engineering / IA).

Objectif métier : prédire, pour chaque station Vélo'v, le nombre de vélos disponibles **dans une heure**,
et servir cette prédiction via une API fiable, conteneurisée, puis déployée (on-premise et cloud).

## Progression par session

Chaque étape du cours correspond à un tag git. Absent ou bloqué : repartez du tag de fin de la session précédente.

| Tag | Contenu |
|---|---|
| `s1-start` | Données simulées, features, entraînement. API à compléter (TP1) |
| `s1-end` | Modèle v0 servi par FastAPI, tests pytest |

```bash
git checkout s1-end          # récupérer l'état de fin de S1
git checkout -b mon-binome   # travailler sur sa propre branche
```

## Démarrage rapide

Prérequis : Python 3.11+ (3.12 recommandé), git. Docker sera nécessaire en S2.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .                     # rend le package velov importable

python -m velov.data                 # génère data/velov_history.csv (simulateur, seed fixe)
python -m velov.train                # entraîne et écrit models/model.joblib + models/metadata.json
python -m velov.train --mlflow       # idem + journalisation MLflow (puis : mlflow ui)
pytest                               # tests
cp -n .env.example .env
python - <<'PY'
import secrets
from pathlib import Path

path = Path(".env")
content = path.read_text()
marker = "API_KEY=\n"
if marker not in content:
    raise SystemExit("Set API_KEY manually if .env already contains a value")
path.write_text(content.replace(marker, f"API_KEY={secrets.token_urlsafe(32)}\n", 1))
PY
set -a; . ./.env; set +a
uvicorn velov.api.main:app --reload  # API sur http://127.0.0.1:8000/docs (--reload : en dev uniquement)
```

L'API exige `API_KEY` pour `/v1/model`, `/v1/predict` et `/v1/predict/batch`.
`/health` et `/ready` restent publics. `/metrics` n'utilise pas la clé API :
il doit rester derrière un contrôle réseau; le proxy de supervision le masque.
Le fichier `.env` est local et ignoré par Git. Ne pas utiliser une valeur de test en production.

Avec Docker Compose, l'API et PostgreSQL démarrent ensemble (Compose lit `.env`) :

```bash
MODEL_VERSION=1.0.0 \
GIT_COMMIT="$(git rev-parse --short HEAD)" \
docker compose up --build
```

### Pipeline Bronze / Silver / Gold (S3)

Le même PostgreSQL héberge aussi le pipeline analytique dbt :

```bash
python -m velov.data --days 90 --stations 20 --out data/velov_history.csv
python scripts/ingest_bronze.py
cd analytics
dbt run --profiles-dir .
dbt test --profiles-dir .
# optionnel : entraîner depuis la Gold après validation Pandera
cd ..
python -m velov.train --gold-database-url postgresql://velov:secret@localhost:5432/velov --out models
```

`scripts/ingest_bronze.py` charge les observations brutes dans
`bronze.velov_history` avec une clé `(station_id, timestamp)` et `ON CONFLICT DO NOTHING`.
Deux exécutions successives ne créent donc aucun doublon. Le modèle Silver
`stg_velov_history` nettoie et filtre les valeurs invalides. Le modèle Gold
`fct_velov_availability` ajoute la cible à H+1, utilisée par l'entraînement.
Les contrats dbt et les tests `not_null`, `relationships` et de capacité vérifient
la qualité de ces deux modèles.

Chaque appel à `/v1/predict` est enregistré dans la table PostgreSQL `predictions`.
L'image API est alors taguée `velov-api:1.0.0-<commit-court>`. Le même numéro de
version et le même commit sont aussi présents dans les labels OCI de l'image.
Pour vérifier une prédiction enregistrée :

```bash
docker compose exec db psql -U velov -d velov -c \
  "SELECT station_id, input_timestamp, target_timestamp, predicted_bikes, model_version
   FROM predictions ORDER BY id DESC LIMIT 10;"
```

Pour vérifier le tag et les labels :

```bash
docker image ls 'velov-api'
docker image inspect "velov-api:1.0.0-$(git rev-parse --short HEAD)" \
  --format '{{.Config.Labels}}'
```

Pour vérifier la persistance après redémarrage :

```bash
docker compose down
docker compose up -d
docker compose exec db psql -U velov -d velov -c \
  "SELECT COUNT(*) AS predictions FROM predictions;"
```

Exemple d'appel :

```bash
curl -X POST http://127.0.0.1:8000/v1/predict \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ${API_KEY}" \
  -d '{"station_id": 3, "timestamp": "2026-10-06T08:00:00+02:00", "capacity": 20,
       "bikes_available": 12, "temperature": 14.5, "is_raining": false}'
```

Le `timestamp` doit porter un fuseau (`+02:00`, `Z`...) : sans fuseau, l'API répond 422.
Les instants sont renvoyés et journalisés en UTC (`"target_timestamp": "2026-10-06T07:00:00Z"`).

## TP5 — Performance de l’API

Le test de charge cible `POST /v1/predict` avec l’insertion PostgreSQL activée.
Le SLO exige **au moins 95 % des prédictions réussies en moins de 200 ms** et
**strictement moins de 1 % de requêtes en échec**. Les réponses HTTP non conformes,
les erreurs réseau et les expirations comptent comme des échecs.

Le scénario envoie une prédiction par utilisateur virtuel, attend 0,5 s après
chaque réponse et teste successivement 10, 25, 50, 100 et 150 utilisateurs.
Les deux configurations utilisent la même image et le même modèle
(`HistGradientBoostingRegressor`). Le quota Docker passe de 1 à 2 CPU et le
nombre de processus Uvicorn de 1 à 2. Le protocole, les commandes et la lecture
des chronos sont détaillés dans le [runbook](docs/runbook.md#7-benchmark-tp5).

### Résultats du 8 décembre 2026

Mesures locales sur macOS ARM64 avec Docker Desktop (10 CPU logiques et
7,75 Gio alloués au moteur Linux). Les dix paliers représentent 48 676
requêtes démarrées à charge stable. Tous les paliers ont enregistré 0 % d’erreurs.

| Utilisateurs | p95 1 CPU (ms) | req/s 1 CPU | SLO 1 CPU | p95 2 CPU (ms) | req/s 2 CPU | SLO 2 CPU |
|---:|---:|---:|:---:|---:|---:|:---:|
| 10 | 70,5 | 18,3 | Oui | 67,2 | 18,5 | Oui |
| 25 | 125,7 | 43,5 | Oui | 83,2 | 46,2 | Oui |
| 50 | 298,3 | 70,9 | Non | 124,0 | 89,0 | Oui |
| 100 | 607,3 | 95,8 | Non | 322,0 | 136,7 | Non |
| 150 | 936,1 | 109,5 | Non | 524,5 | 169,0 | Non |

Les paliers conformes vont jusqu’à **25 utilisateurs** avec 1 worker / 1 CPU
et **50 utilisateurs** avec 2 workers / 2 CPU. À 50 utilisateurs, le p95 HTTP
passe de 298,3 à 124,0 ms. L’inférence est le poste interne
le plus lent à ce palier. Le runbook détaille aussi la hausse du temps passé
hors de `_predict` à forte charge.

[Synthèse CSV](benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/summary.csv) · [Graphique de charge](benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/comparison.png) ·
[Chronos par étape](benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/stages.png) · [Résultats bruts](benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/raw)

## TP6 — Exploitation et supervision

La stack a été vérifiée le 8 décembre 2026 dans un projet Docker Desktop
isolé sur macOS ARM64. Le [runbook](docs/runbook.md#8-exploitation-et-supervision-tp6)
décrit la mise en service et les diagnostics à reproduire sur la VM.

| Contrôle | Constat local |
|---|---|
| Proxy HTTPS | Redirection 301, rejet du certificat sans CA (curl 60), HTTP 200 avec la CA et HTTP 404 sur le chemin public des métriques |
| API interne | Aucune publication du port 8000. HTTP 502 via le proxy pendant l’arrêt de l’API |
| Prometheus | Cible `velov-api` à `UP`, seau `le="0.2"`, SLI de 100 % pendant la collecte du replay, alerte `ApiInjoignable` passée à `firing` |
| Grafana | Quatre panneaux provisionnés dans le dossier `Velov` sur un volume neuf |
| Suivi du modèle | 3 360 prédictions scorées par scénario, MAE du modèle de 1,316 vélo en semaine normale et de 1,422 à froid, contre 1,805 pour la persistance |

Les captures de vérification incluent les [tests HTTPS](reports/tp6/verification/proxy.txt),
la [cible Prometheus](reports/tp6/verification/targets.json), le [SLI](reports/tp6/verification/sli.json),
l’[alerte déclenchée](reports/tp6/verification/alerts.json) et le [tableau chargé](reports/tp6/verification/grafana.json).
![Tableau Grafana pendant le replay](reports/tp6/verification/grafana.png)

[Capture de la cible Prometheus](reports/tp6/verification/targets.png) ·
[Capture du rapport de dérive à froid](reports/tp6/verification/evidently-froid.png)

La [model card](docs/model_card.md#8-monitoring-tp6) interprète les rapports Evidently.
La [fiche d’extension](docs/extension.md) décrit le protocole à reprendre sur la VM.

IA déclarée. Codex a aidé à adapter Compose, l’instrumentation, le moniteur
et la documentation à partir du dépôt Vélo’v existant. Les résultats
proviennent de requêtes HTTPS réelles dans Docker, de `promtool`, de pytest
et d’un rapprochement PostgreSQL avec les observations synthétiques à H+1.

Pour le TP8, Copilot a aidé à auditer le dépôt et à préparer l'authentification
par clé API, les tests, les gabarits de secrets et la documentation. Les
résultats locaux et les opérations non vérifiées sur VM/AWS sont distingués
dans [l'audit TP8](docs/audit_tp8.md). Sur ECS, les cinq routes ont donné
les codes attendus avec les trois états de clé. Le champion a été rechargé
depuis S3 après redéploiement et Locust a exécuté 205 prédictions sans échec
via Session Manager. Le service a été ramené à zéro tâche après les tests,
puis les ressources dédiées ont été supprimées. Les contrôles directs et
l’état de l’index de tags sont consignés dans l’audit.

## Exigences du projet

Le service doit respecter les exigences de [docs/exigences.md](docs/exigences.md), de S1 à S9.
Chaque rendu indique celles qu'il couvre et comment le vérifier.


## Structure

```
src/velov/
  data.py          simulateur de données (remplacé par l'open data en S3, même schéma)
  features.py      features partagées entraînement / API (anti training-serving skew)
  train.py         entraînement, baseline, artefact + metadata.json, option MLflow
  api/main.py      FastAPI : /health, /ready, /v1/model, /v1/predict, /v1/predict/batch
  api/schemas.py   contrat d'entrée / sortie (Pydantic)
tests/             pytest (features, API)
docs/              templates : model card, runbook, ADR
exercices/         démo pickle (S1)
```

## Usage de l'IA générative

Chaque activité indique son mode : **sans IA**, **IA déclarée** ou **IA imposée**.
En mode IA déclarée, ajoutez dans la description de vos commits ou de votre rendu :
outil utilisé, ce que vous lui avez demandé, ce que vous avez vérifié ou corrigé.
