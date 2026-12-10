# Runbook : API velov-availability

> Template à compléter au fil des sessions. Public cible : une personne d'astreinte
> qui ne connaît pas le projet et doit rétablir le service à 3 h du matin.

## 1. Vue d'ensemble
- Ce que fait le service, en deux phrases : l'API prédit le nombre de vélos disponibles
  dans une heure pour une station Vélo'v. Chaque prédiction peut être persistée dans
  PostgreSQL avec les entrées, la sortie, la version du modèle et les timestamps UTC.
- Schéma d'architecture : `client -> velov-api:8000 -> PostgreSQL:5432`.
- Dépendances : image Docker de l'API, modèle généré dans `/app/models`, PostgreSQL
  et le volume Docker `pgdata`.

## 2. Démarrer / arrêter
Avant le démarrage, configurer `API_KEY` dans le `.env` local (voir le
démarrage rapide du README); Compose refuse une valeur absente ou vide.

```bash
# depuis la racine du dépôt
MODEL_VERSION=1.0.0 \
GIT_COMMIT="$(git rev-parse --short HEAD)" \
docker compose up --build -d

# arrêter les conteneurs en conservant les données
docker compose down

# redémarrer uniquement l'API
docker compose restart api
```

## 3. Vérifier que tout va bien
Les routes métier exigent `API_KEY`. Charger la configuration locale sans
afficher sa valeur :

```bash
set -a
. ./.env
set +a
```

| Vérification | Commande | Résultat attendu |
|---|---|---|
| Le process répond | `curl -s http://<hôte>:8000/health` | `{"status":"ok"}` |
| Le modèle est chargé | `curl -s http://<hôte>:8000/ready` | HTTP 200 + version |
| Une prédiction fonctionne | `curl -X POST http://<hôte>:8000/v1/predict -H "X-API-Key: ${API_KEY}" -H "Content-Type: application/json" -d '{"station_id":3,"timestamp":"2026-10-06T08:00:00+02:00","capacity":20,"bikes_available":12,"temperature":14.5,"is_raining":false}'` | HTTP 200 + `model_version` |
| La prédiction est en base | `docker compose exec db psql -U velov -d velov -c "SELECT COUNT(*) FROM predictions;"` | compteur supérieur à zéro après un appel |

Les logs sont consultables avec `docker compose logs -f api` et
`docker compose logs -f db`.

Sans en-tête ou avec une clé incorrecte, les routes `/v1/model`,
`/v1/predict` et `/v1/predict/batch` répondent 401. Si `API_KEY` n'est pas
configurée côté serveur, ces routes échouent de manière fermée avec 503.
`/health` et `/ready` restent publics. `/metrics` n'est pas protégé par la clé
API; il doit rester restreint au réseau de supervision, et le proxy Nginx de la
stack monitoring le masque.

## 4. Incidents connus
| Symptôme | Cause probable | Diagnostic | Action |
|---|---|---|---|
| `/ready` renvoie 503 | Modèle absent ou empreinte invalide | `docker compose logs api` | Reconstruire l'image avec `docker compose build --no-cache` |
| Le conteneur redémarre en boucle | Erreur de démarrage ou healthcheck en échec | `docker compose ps` puis `docker compose logs api` | Corriger l'erreur affichée puis reconstruire |
| Latence élevée | Base indisponible ou charge importante | `docker compose logs api db` | Vérifier `docker compose ps` et la santé PostgreSQL |
| Requêtes métier en 401 | En-tête absent ou clé incorrecte | Vérifier que le client envoie `X-API-Key`; ne jamais copier la clé dans les logs | Corriger la configuration du client |
| Requêtes métier en 503 | `API_KEY` absente côté serveur | Vérifier la variable dans l'environnement du conteneur, sans afficher sa valeur | Configurer la clé puis redémarrer l'API |

## 5. Déployer une nouvelle version du modèle
1. Construire et démarrer avec une nouvelle version et le SHA du commit :
   `MODEL_VERSION=1.1.0 GIT_COMMIT="$(git rev-parse --short HEAD)" docker compose up --build -d`.
2. Vérifier `/health`, `/ready`, `/v1/predict` et la table `predictions`.
3. Retour arrière (rollback) : relancer avec l'ancienne `MODEL_VERSION`, le commit
   correspondant, puis reconstruire l'image.

## 6. Contacts et escalade
- Consulter les logs de l'API et de PostgreSQL avant toute intervention.
- Conserver le volume `pgdata` lors d'un arrêt normal ; ne pas utiliser
  `docker compose down -v` sauf si la suppression des données est volontaire.

## 7. Benchmark TP5

### Exécuter les mesures

Ouvrir un terminal avec accès à Docker Desktop local. Vérifier les CPU
et la mémoire alloués au moteur Docker. Deux CPU au minimum sont nécessaires
pour la seconde configuration. Garder de la marge pour PostgreSQL et Locust.

```bash
docker context show
docker info --format '{{.OSType}} {{.NCPU}} CPU {{.MemTotal}} octets'
python3 -m venv .venv
.venv/bin/python -m pip install 'locust>=2.31,<3' 'matplotlib>=3.8,<4'
bash scripts/run_tp5_benchmarks.sh
```

Le script accepte un contexte local explicite via `TP5_DOCKER_CONTEXT`
(`desktop-linux` dans la session macOS mesurée) et des ports libres via
`API_HOST_PORT` et `DB_HOST_PORT` (18080 et 15432 par défaut).
Il attribue un nom Compose et un répertoire de résultats uniques à chaque
exécution. Il démarre l’API et PostgreSQL, initialise la table, valide
`/ready` et échauffe le chemin de prédiction avec 20 appels. Les conteneurs
de ce projet sont arrêtés à la fin et le volume de données est conservé.

| Fichier dans `benchmarks/tp5/results/run-*/` | Contenu |
|---|---|
| `environment.txt`, `model.json` | Contexte d’exécution, image, quota, commande Uvicorn, métadonnées et empreinte de l’artefact |
| `raw/*_requests.csv` | Une ligne par requête avec latence HTTP, indicateur de palier, erreur éventuelle et temps par étape |
| `raw/*_stats*.csv`, `raw/*.log` | Statistiques Locust sur l’exécution entière, montée en charge comprise |
| `resources/*.tsv` | CPU et RSS du processus Locust, CPU et mémoire des conteneurs API et PostgreSQL |
| `summary.csv`, `summary.json`, `comparison.png`, `stages.png` | Résultats des paliers stables, comparaison des configurations et p95 des étapes internes |

### Lire les mesures

Le scénario ajoute 10 utilisateurs par seconde, puis garde chaque palier
environ une minute. La synthèse retient les requêtes démarrées une fois le
palier atteint. Elle calcule le débit sur la période observée du palier
jusqu’à la dernière requête terminée. Les quantiles de latence portent sur
les réponses réussies. Le taux d’erreur porte sur toutes les tentatives du
palier. Le calcul du SLO compte directement les succès sous 200 ms pour
éviter l’ambiguïté d’un p95 arrondi.

Les chronos du serveur mesurent la construction du DataFrame, les features
(calendrier de Lyon et occupation), l’inférence, la construction de la
réponse et la persistance PostgreSQL. `total_ms` couvre `_predict`.
La latence Locust couvre aussi le réseau, la validation HTTP, l’attente
avant l’exécution du handler et la sérialisation. Les p95 de ces durées
correspondent potentiellement à des requêtes différentes. Pour estimer ce qui
se passe hors de `_predict`, calculer l’écart requête par requête avant d’en
prendre le percentile. Si la latence augmente, confronter cet écart et les
temps des étapes aux relevés CPU de l’API, de PostgreSQL et de Locust.

Les quotas Docker limitent le temps CPU disponible. OpenMP et OpenBLAS sont
limités à un thread chacun dans les deux configurations afin de réduire le
parallélisme interne du modèle sous quota. Chaque insertion est atomique
en autocommit. Chaque worker garde sa connexion et un verrou transactionnel
PostgreSQL sérialise la création initiale de la table entre les workers.

### Diagnostic du 8 décembre 2026

Le [tableau des dix mesures](../README.md#résultats-du-8-décembre-2026)
indique les paliers compatibles avec le SLO. Les données ont été collectées
sur Docker Desktop macOS ARM64. Les deux configurations utilisent le même
artefact du modèle provenant du simulateur et de l’entraînement du dépôt.

Les durées ci-dessous sont les p95 en millisecondes, calculés séparément sur
chaque étape, puis sur l’écart entre la latence HTTP et `total_ms` par requête.

| Configuration | Utilisateurs | DataFrame | Features | Inférence | Réponse | PostgreSQL | Hors de `_predict` |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 worker(s) / 1 CPU | 50 | 0,33 | 1,64 | 192,49 | 0,08 | 82,47 | 187,82 |
| 2 worker(s) / 2 CPU | 50 | 0,42 | 2,10 | 90,97 | 0,09 | 13,09 | 40,05 |
| 1 worker(s) / 1 CPU | 150 | 0,23 | 1,12 | 202,78 | 0,06 | 183,34 | 777,49 |
| 2 worker(s) / 2 CPU | 150 | 0,25 | 1,50 | 230,72 | 0,07 | 185,54 | 374,27 |

- **À 50 utilisateurs**, l’inférence domine les étapes instrumentées.
  Son p95 passe de 192,5 à 91,0 ms
  avec 2 workers / 2 CPU. PostgreSQL passe de 82,5
  à 13,1 ms. La configuration parallèle remet le
  palier dans le SLO avec 99,80 % des prédictions réussies
  sous 200 ms.
- **À 150 utilisateurs**, le p95 HTTP atteint 936,1 ms avec 1 CPU et
  524,5 ms avec 2 CPU. Le temps hors de `_predict` représente un
  poste important, avec un p95 de 777,5 et
  374,3 ms respectivement. Cette mesure regroupe
  l’attente avant le handler et les autres coûts HTTP. L’attribution précise
  de cet écart demande des chronos supplémentaires autour du handler.
- **Ressources à 150 utilisateurs**. Le CPU de l’API atteint 95,2 %
  avec 1 CPU et 134,8 % avec 2 CPU dans les relevés Docker. La mémoire
  de l’API culmine respectivement à 152,9 et 319,6 Mio, en
  cohérence avec le chargement du modèle dans chaque worker. Le processus Locust
  atteint 9,3 % et 17,1 % de CPU sur ces deux paliers.

La comparaison porte sur la configuration complète, car le quota et le nombre
de workers varient ensemble. Le débit dépend aussi de la latence avec ce
scénario à attente fixe. Les résultats décrivent une exécution par palier, sur
une charge synthétique de prédictions unitaires et avec une persistance locale.

[Relevés de ressources](../benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/resources) · [Métadonnées du modèle](../benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/model.json) ·
[Environnement de mesure](../benchmarks/tp5/results/run-20261208T115057Z-g4GCUM/environment.txt)

Depuis l'ajout de l'authentification, le scénario Locust lit la clé depuis
`VELOV_API_KEY` (ou `API_KEY`) et l'envoie dans `X-API-Key`. Ne pas passer de
clé en argument de commande ni la committer. Les mesures TP5/TP7 archivées
avant l'authentification sont historiques et ne mesurent pas son éventuel
surcoût.

## 8. Exploitation et supervision (TP6)

### Démarrer la stack

Utiliser Docker Compose avec la prise en charge de `!override`. Créer le
certificat pour le nom ou l’adresse IPv4 utilisé côté client. Le script
protège la clé et conserve un certificat existant.

```bash
bash scripts/make_cert.sh 127.0.0.1
# Dans .env, renseigner POSTGRES_PASSWORD et GRAFANA_ADMIN_PASSWORD.
# Pour un essai local, ajouter PROXY_BIND=127.0.0.1.
dc=(docker compose -f docker-compose.yml -f compose.monitoring.yaml)
"${dc[@]}" up -d --wait --build db api nginx prometheus grafana
"${dc[@]}" ps
```

Nginx publie HTTP et HTTPS (80 et 443 par défaut). Le port 8000 de l’API
reste interne. PostgreSQL, Prometheus et Grafana sont liés à la boucle locale.
Sur une VM, consulter leurs interfaces au moyen d’un tunnel SSH vers cette
VM et ouvrir HTTPS avec le certificat distribué par un canal de confiance.
Cette stack de supervision fixe un seul worker pour que les compteurs
Prometheus en mémoire représentent un processus unique. Le Compose de
base reste utilisable séparément avec les profils CPU du TP5.

### Vérifier le proxy et les alertes

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1/health
curl -s https://127.0.0.1/ready
curl --cacert certs/velov.crt https://127.0.0.1/ready
curl --cacert certs/velov.crt -i https://127.0.0.1/metrics
"${dc[@]}" exec -T prometheus promtool check rules /etc/prometheus/alerts.yml
"${dc[@]}" cp docker/prometheus/alerts.test.yml prometheus:/tmp/alerts.test.yml
"${dc[@]}" exec -T prometheus promtool test rules /tmp/alerts.test.yml
```

Les résultats attendus sont 301, le code curl 60 sans CA, HTTP 200 avec la
CA et HTTP 404 sur le chemin public des métriques. Dans un projet de test
isolé, arrêter uniquement l’API donne HTTP 502 via le proxy et l’alerte
`ApiInjoignable` passe à `firing` après au moins 15 secondes. Redémarrer
l’API et vérifier son retour à `UP` sur Prometheus.

La validation locale a utilisé le projet Compose `velov-tp6-local` avec
les ports 18086 (HTTP), 18446 (HTTPS), 15436 (PostgreSQL), 19096
(Prometheus) et 13006 (Grafana), tous liés à la boucle locale.

La métrique `velov:latence_sli:ratio_rate5m` divise les requêtes `POST
/v1/predict` terminées en 200 ms ou moins par toutes les requêtes mesurées
de cette route. Elle utilise le seau exact `le="0.2"` côté serveur, avec
une fenêtre de cinq minutes. Le TP5 mesurait la latence HTTP côté client.
Après une période sans trafic, l’absence de valeur exploitable signifie
qu’aucune prédiction récente ne permet le calcul.

| Alerte | Condition | Diagnostic |
|---|---|---|
| `ApiInjoignable` | `up == 0` pendant 15 s | Vérifier `compose ps`, les logs API et la cible Prometheus |
| `LatenceHorsSLO` | SLI inférieur à 95 % pendant 5 min | Vérifier le débit et les étapes d’inférence et d’écriture PostgreSQL |
| `Erreurs5xx` | Part des 5xx supérieure ou égale à 1 % pendant 5 min | Vérifier les logs, la disponibilité du modèle et la connexion PostgreSQL |

Dans Grafana, ouvrir **Velov → Vélo’v · Exploitation**. Les panneaux de
débit, de 5xx, de SLI et de version du modèle sont provisionnés depuis
`docker/grafana/`. Le tableau réapparaît avec un volume Grafana neuf.

### Rejouer et diagnostiquer la dérive

Le dossier local `data/tp6/` contient les fichiers de travail. Utiliser
l’artefact et le CSV exacts de l’API pour retrouver la fenêtre de test par
`test_days`. Chaque nouvel artefact servi doit avoir sa propre version car
PostgreSQL identifie l’artefact historique par la version enregistrée.

```bash
.venv/bin/python -m pip install -r requirements-monitoring.txt
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mkdir -p data/tp6/models
"${dc[@]}" cp api:/app/models/model.joblib data/tp6/models/model.joblib
"${dc[@]}" cp api:/app/models/metadata.json data/tp6/models/metadata.json
"${dc[@]}" cp api:/app/data/velov_history.csv data/tp6/reference.csv
.venv/bin/python scripts/prepare_tp6_weeks.py --reference data/tp6/reference.csv --out data/tp6
# Définir DATABASE_URL pour la base locale. Adapter les ports si nécessaire.
for scenario in normal froid; do
  .venv/bin/python -m velov.replay --url https://127.0.0.1 --cacert certs/velov.crt \
    --data "data/tp6/$scenario-replay.csv"
  .venv/bin/python -m velov.monitor --data data/tp6/reference.csv \
    --model-dir data/tp6/models --observations "data/tp6/$scenario-observations.csv" \
    --out "reports/tp6/$scenario"
done
```

Exécuter le rapport de la semaine normale avant le replay froid. Pour
réexaminer une semaine antérieure, passer son début UTC à `--week-start`.
Le moniteur prend la dernière prédiction de chaque station et heure. La MAE
associe la prévision à l’observation portant l’instant cible exact. Le
compteur `scored` permet de distinguer la couverture des observations de
l’erreur du modèle. Le rapport Evidently compare les distributions. Le
ratio de MAE déclenche une alerte à partir de 1, avec un code de sortie 1.
Vérifier `summary.json` et les erreurs par station avant toute décision de
réentraînement.

## 9. Incident : clé API divulguée

### Symptôme

Un accès inattendu, une clé copiée dans un ticket ou un journal, ou une valeur
réelle de `API_KEY` trouvée dans le dépôt. Ne jamais recopier la clé dans le
rapport d'incident.

### Diagnostic

- Déterminer le périmètre et la période de divulgation sans afficher la valeur.
- Vérifier les journaux d'accès disponibles et les changements récents de
  configuration.
- Si la clé apparaît dans Git, noter le chemin et le commit, révoquer la clé et
  traiter l'historique selon la procédure de l'équipe; ne pas le réécrire sans
  accord.

### Action et vérification sur la VM

1. Générer une nouvelle clé hors dépôt et remplacer `API_KEY` dans le `.env`
   protégé de la VM.
2. Redémarrer ou redéployer l'API avec la procédure existante.
3. Vérifier que l'ancienne clé reçoit 401 et que la nouvelle reçoit 200 pour
   une route métier; `/health` et `/ready` doivent rester accessibles.
4. Vérifier les journaux sans y inscrire les clés.

### Action et vérification sur AWS (procédure non exécutée)

1. Remplacer la valeur du secret associé dans Secrets Manager.
2. Déclencher un nouveau déploiement ECS afin que la tâche relise le secret.
3. Vérifier l'état stable du service et les journaux CloudWatch, puis les
   réponses 401 avec l'ancienne clé et 200 avec la nouvelle.

Cette procédure AWS est préparatoire et n'a pas été validée sur les ressources
réelles. Escalader au responsable de la VM ou du compte cloud en cas d'accès
inconnu, d'échec de rotation ou de doute sur l'étendue de la divulgation.
