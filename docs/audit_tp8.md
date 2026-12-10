# TP8 · Audit, travaux locaux et reprise VM/AWS

## Périmètre

Ce document couvre la préparation locale du TP8 et l’inventaire AWS en
lecture seule du 10 décembre 2026, les tests Fargate, le teardown dédié
et la validation HTTPS sur la VM.

## État de départ observé

- Branche `tp7`, dépôt propre avant les changements TP8; le dernier commit
  observé était `96e3462`. Tags présents : `tp5`, `tp6`.
- L'API existait avec `/health`, `/ready`, `/v1/model`, `/v1/predict` et
  `/v1/predict/batch`, sans authentification.
- Les tests pytest, le workflow CI et les gabarits ECS/S3 existaient.
- `secret-policy.json` et `bucket-policy.json` étaient présents, mais la tâche
  ECS n'injectait pas de secret.
- Aucun `docs/adr/0004-securite.md`, `docs/audit_tp8.md`,
  `.env.example` ou `scripts/teardown.sh` n'était présent.
- Gitleaks n'était pas installé. Le démon Docker `desktop-linux` ne répondait
  pas lors du premier audit; Docker Desktop a ensuite été démarré localement.
- Le libellé officiel détaillé des EX-23 à EX-25 n'a pas été trouvé dans le
  dépôt; leur correspondance dans `docs/exigences.md` est provisoire.

## État Git après le travail local

La branche locale `tp8` a été créée depuis `tp7`. Au 10 décembre 2026,
`tp8` et `origin/tp8` pointent sur `00d411a`. Le tag `tp8` est absent en
local et sur `origin`.

## Travaux locaux réalisés

- Préparer l'environnement de développement local en Python 3.12.16 avec
  `requirements-dev.txt`, le package éditable, pip et Docker Desktop opérationnel.
- Ajouter `API_KEY` au runtime, comparer `X-API-Key` avec
  `secrets.compare_digest` et protéger `/v1/model`, `/v1/predict` et
  `/v1/predict/batch`.
- Garder `/health` et `/ready` accessibles sans clé; documenter `/metrics`
  comme non protégé par clé et le restreindre au réseau de supervision, où le
  proxy Nginx existant le masque.
- Adapter les tests existants et le scénario Locust; les tests utilisent une
  valeur factice seulement.
- Fournir `.env.example` sans valeur secrète et ignorer les variantes `.env.*`.
- Préparer `taskdef.json` à référencer `API_KEY_SECRET_ARN`; conserver la
  permission Secrets Manager dans le rôle d'exécution.
- Ajouter un scan Gitleaks full-history à la CI avec checkout complet.
- Ajouter l'ADR de sécurité, la procédure de rotation, la note de données
  personnelles, les exigences de suivi et cette checklist.

## Validation locale

| Vérification | État | Résultat/preuve |
|---|---|---|
| Tests pytest API, S3 mocké et features | TERMINÉ | `.venv/bin/python -m pytest -q`: 16 tests réussis |
| Ruff, syntaxe Python et shell | TERMINÉ | Règles CI et fichiers Python modifiés réussis; `compileall` et `bash -n` réussis |
| Gitleaks sur l'historique | TERMINÉ | Gitleaks 8.30.1, dépôt non shallow, 11 commits analysés, aucune fuite signalée; sortie avec valeurs entièrement expurgées |
| Gitleaks sur les fichiers courants | TERMINÉ | Scan `dir` des fichiers du dépôt, aucune fuite signalée |
| Compose et JSON des gabarits ECS/S3 | TERMINÉ | `docker compose config --quiet` avec clé factice et validation JSON réussis |
| API locale avec `/health`, `/ready`, routes protégées | TERMINÉ | Smoke test Uvicorn : santé 200, prédiction sans/avec mauvaise clé 401, prédiction et `/v1/model` avec clé de test 200 |
| Locust local avec `X-API-Key` | TERMINÉ | Smoke test authentifié réussi avec 1 utilisateur et modèle temporaire synthétique |
| Build `linux/amd64` | TERMINÉ | `velov-api:tp8-local` construit avec Buildx; image inspectée comme `linux/amd64`, labels locaux `tp8-local` / `tp8-worktree` |
| Historique et configuration de l'image | TERMINÉ | `docker history` examiné; `docker inspect` confirme qu'aucune variable `API_KEY` n'est intégrée à l'image |
| API dans le conteneur amd64 | TERMINÉ | Healthcheck `healthy`; routes sans/mauvaise clé 401, prédiction et modèle avec clé de test 200; Locust a envoyé 7 requêtes, 0 échec |

Les tests émettent des avertissements de dépréciation provenant de Starlette et
Pandas; aucun échec n'est observé. Les dépendances de développement sont dans
le `.venv` local ignoré par Git. L'image de test est locale uniquement : elle
n'a pas été publiée, et son label `tp8-worktree` ne prétend pas identifier un
commit. Gitleaks et l'inspection Docker ne garantissent pas une absence absolue
de secrets. En cas de nouvelle fuite, ne pas l'imprimer, la copier ni réécrire
l'historique sans accord; noter uniquement le chemin et le commit, puis
révoquer ou renouveler le secret concerné.

## Validation HTTPS sur la VM

Le 10 décembre 2026, le projet Compose `velov-tp6-malick` a été mis à jour
sur le commit `4d22590`. Seul le conteneur API a été recréé. La clé a été
générée sur la VM et son fichier `.env` est protégé en mode `0600`. La
matrice suivante a été exécutée via le proxy Nginx avec validation du
certificat. Les valeurs sont le statut HTTP et la latence en millisecondes.

| Route | Sans clé | Mauvaise clé | Clé injectée |
|---|---:|---:|---:|
| `/health` | 200 · 14,91 | 200 · 13,19 | 200 · 12,78 |
| `/ready` | 200 · 12,47 | 200 · 13,06 | 200 · 12,66 |
| `/v1/model` | 401 · 13,85 | 401 · 12,63 | 200 · 13,27 |
| `/v1/predict` | 401 · 14,16 | 401 · 14,71 | 200 · 187,53 |
| `/v1/predict/batch` | 401 · 15,43 | 401 · 13,95 | 200 · 49,79 |

Le registre MLflow en direct a renvoyé `velov-availability`, alias
`champion`, version `1`, run `f0beb7a5697f489ca8a5333f2a338582`.

## À reprendre lorsque AWS sera disponible

### Contrôles en lecture seule du 10 décembre 2026

| Contrôle | Résultat observé |
|---|---|
| Tests locaux | `.venv/bin/python -m pytest -q` : 16 réussis |
| CI distante | [Exécution du commit `00d411a`](https://github.com/malickkkk/velov-mlops-student-Mao-Sintondji/actions/runs/48538265030) en échec. L’API publique ne renvoie aucun job ni check pour cette exécution. |
| ECR | Dépôt `velov-api-b02` existant, tags immuables |
| Image locale | `docker buildx build --platform linux/amd64 --load` réussi. Tag et label OCI liés à `00d411a577807e77b546059d160bcc326b054fb1`. Le champion monté en lecture seule se charge, avec un avertissement scikit-learn (export 1.9.1, image 1.10.0). |
| Modèle S3 | 11 objets sous `s3://velov-models-b02/models/v1/`. Métadonnées et artefact de serving lus et identiques à l’export local. SHA-256 conforme, alias `champion`, version de registre `1`. |
| Chargeur API sur S3 | Exécuté sur le poste avec `load_served_model` et le préfixe réel. Résultat `Pipeline 1.0.0 1`. |
| Protection S3 | Les quatre blocages d’accès public sont actifs. Aucune bucket policy et versioning jamais activé selon les réponses du service. |
| ECS et réseau | Cluster `velov-b02`, service `api`, révision `velov-api-b02:1`. Zéro tâche désirée et active. Pas de load balancer. IP publique de tâche configurée, TCP 8000 limité à un seul IPv4 en /32. |
| Secrets et journaux | Secret `velov/b02/api-key` absent. Groupe `/velov/b02` existant, rétention de sept jours. |
| Rôle d’exécution | `velov-exec-b02` porte la politique AWS standard ECS pour ECR et CloudWatch. Aucune politique inline Secrets Manager. |
| Rôle de tâche | `velov-task-b02` porte `lire-modele`, qui autorise la lecture sous `models/*`. Le simulateur renvoie `explicitDeny` pour `GetObject`, `PutObject` et `DeleteObject`, avec `AllowedByOrganizations=false`. |

La lecture S3 a utilisé l’identité du poste. La simulation IAM bloque la
validation par le simulateur. `organizations list-parents` renvoie
`AccessDenied` pour l’identité actuelle. L’export historique a été comparé aux objets S3.
L’alias du registre MLflow en direct reste à vérifier. Aucune création ni
suppression AWS n’a été effectuée pendant cet inventaire.

### Test réel du rôle de tâche sur Fargate

Avec confirmation, une tâche autonome a été lancée sur `velov-b02` en
`eu-north-1` avec la révision TP7 `velov-api-b02:1`, l’image `e98cb52` et
le rôle `velov-task-b02`. Le test a réutilisé le réseau du service sans
modifier ses règles ni lui transmettre de clé API.

Le flux CloudWatch `/velov/b02`, `api/api/fc3c7447058740a5b1e183dd3ecb709f`,
contient à 15 h 01 min 57 s UTC le 10 décembre 2026 la ligne
`Modèle 1.0.0 chargé depuis s3://velov-models-b02/models/v1`.
Le chargement réel depuis S3 avec le rôle ECS a donc réussi malgré le
refus simulé. Le refus effectif des opérations d’écriture et de suppression
reste à établir. Ce test n’a pas exercé l’injection du secret TP8.
ECS a confirmé l’arrêt de la tâche temporaire (`STOPPED`).

### Publication et préparation ECS du TP8

- ECR `velov-api-b02` contient le tag
  `00d411a577807e77b546059d160bcc326b054fb1`. Le digest vérifié avec
  `ecr describe-images` est
  `sha256:db59198c8526b7974080d1016e7e505f89a27ff0631d66d608b63f30204059b8`.
- Le secret `velov/b02/api-key` est créé. Sa valeur n’a pas été affichée.
  La politique inline `lire-cle-api` de `velov-exec-b02` autorise
  uniquement `secretsmanager:GetSecretValue` sur l’ARN exact du secret.
- La révision `velov-api-b02:2` est enregistrée avec l’image par digest
  et l’ARN du secret dans `secrets`. La réponse de
  `ecs describe-task-definition` confirme l’absence de `API_KEY` dans
  `environment`. Le service était à zéro tâche à cette étape.

### Déploiement du service TP8

- `put-bucket-policy` et `put-bucket-versioning` ont appliqué la politique
  imposant TLS et activé le versioning de `velov-models-b02`. Les deux
  réglages ont été relus et les quatre blocages d’accès public sont actifs.
- `ecs update-service` a déployé `velov-api-b02:2` à une tâche. ECS rapporte
  `COMPLETED`, une tâche `HEALTHY` et le digest ECR attendu.
- Le flux CloudWatch `api/api/18596e25c55d42a1ba8f5e68f4337ec2` confirme
  le chargement de `s3://velov-models-b02/models/v1` et plusieurs HTTP 200
  sur `/ready` via le contrôle de santé interne.
- Les requêtes HTTP externes sans clé vers `/health` et `/ready` ont
  expiré depuis le poste. La vraie clé n’a pas été envoyée sur cette interface.

### Tests AWS après redéploiement

La tâche de remplacement `6b5d4989c5d74f30ae8facda4f904aa2` a rechargé le
champion depuis S3. Son flux CloudWatch a livré 249 lignes pendant les
contrôles et le benchmark, sans ligne contenant `ERROR` ou `Traceback`.
Les tests ECS Exec ont utilisé `localhost:8000` dans le conteneur. Chaque
cellule indique le code HTTP et le temps mesuré en millisecondes.

| Route | Sans clé | Mauvaise clé | Clé injectée |
|---|---:|---:|---:|
| `/health` | 200 · 65,82 | 200 · 1,36 | 200 · 1,26 |
| `/ready` | 200 · 1,35 | 200 · 1,25 | 200 · 1,09 |
| `/v1/model` | 401 · 1,40 | 401 · 1,28 | 200 · 1,46 |
| `/v1/predict` | 401 · 1,71 | 401 · 1,50 | 200 · 95,02 |
| `/v1/predict/batch` | 401 · 1,69 | 401 · 1,55 | 200 · 7,50 |

Locust 2.48.0 a exercé `POST /v1/predict` avec 5 utilisateurs, un débit de
montée de 2 utilisateurs/s et une durée de 25 secondes, via un tunnel
Session Manager. Résultat : 205 requêtes, 0 échec, 8,34 requêtes/s,
latence moyenne 88 ms, médiane 76 ms, p95 160 ms, p99 et maximum 218 ms.
Les latences incluent le tunnel. La clé était disponible uniquement en
mémoire pour les requêtes. Le tunnel a été fermé après le benchmark.
Le service a ensuite été ramené à zéro tâche désirée, active et en attente.
ECS Exec a été désactivé et la politique IAM temporaire a été retirée.

### Inventaire avant suppression

Le 10 décembre 2026 dans `eu-north-1`, l’inventaire par tags
`Project=velov` et `Owner=b02` et les vérifications par service indiquent :

| Ressource | Périmètre observé |
|---|---|
| ECS | Service `api`, cluster `velov-b02`, révisions `velov-api-b02:1` et `:2` |
| ECR | Dépôt `velov-api-b02`, 4 entrées de manifeste dont les tags TP7 `e98cb52` et TP8 `00d411a…` |
| S3 | Bucket `velov-models-b02`, 11 versions d’objets et aucun marqueur de suppression |
| Secrets Manager | `velov/b02/api-key` |
| IAM | `velov-exec-b02`, `velov-task-b02` |
| CloudWatch | Groupe `/velov/b02` |
| Réseau | Groupe de sécurité `sg-0fd93770f91d1f52d` et interfaces ECS gérées par AWS. Aucun VPC avec les deux tags ni load balancer régional. |

Plusieurs ressources ont été créées au TP7. Leur suppression attend la
confirmation qu’elles sont toutes exclusivement dédiées au projet Vélo’v.

1. Vérifier le propriétaire, les tags `Project=velov` et `Owner=<binôme>`, et
   l'état réel de chaque ressource avant toute modification.
2. Créer/renouveler le secret dans Secrets Manager avec la clé hors des
   fichiers suivis.
3. Attacher `secret-policy.json` au rôle d'exécution et enregistrer une nouvelle
   définition ECS avec `API_KEY_SECRET_ARN`.
4. Redéployer la tâche et vérifier l'injection sans afficher la valeur.
5. Simuler les droits `s3:GetObject`, `s3:PutObject` et `s3:DeleteObject` du
   rôle de tâche sur le préfixe du modèle; confirmer uniquement la lecture.
6. Vérifier la politique bucket TLS et tester les accès avec HTTPS.
7. Vérifier les réponses 401/200, les journaux CloudWatch et l'état stable ECS.

Commandes de simulation à lancer plus tard avec les ARN du compte vérifiés
localement (ces exemples n'ont pas été exécutés) :

```bash
aws iam simulate-principal-policy \
  --policy-source-arn "$TASK_ROLE_ARN" \
  --action-names s3:GetObject s3:PutObject s3:DeleteObject \
  --resource-arns "$MODEL_OBJECT_ARN"

aws iam simulate-principal-policy \
  --policy-source-arn "$TASK_ROLE_ARN" \
  --action-names s3:ListBucket \
  --resource-arns "$MODEL_BUCKET_ARN" \
  --context-entries 'ContextKeyName=s3:prefix,ContextKeyValues=models/v1/*,ContextKeyType=string'
```

Attendus : `GetObject` autorisé dans le préfixe modèles, `PutObject` et
`DeleteObject` refusés, et `ListBucket` limité au préfixe. La simulation IAM
ne remplace pas la vérification effective de la bucket policy TLS ni des
politiques réellement attachées.

La simulation sur les trois actions objet a été lancée le 10 décembre.
La simulation `ListBucket`, les tests d’accès HTTP/HTTPS et les vérifications
sur la tâche déployée restent à faire après résolution du blocage.

## Preuve du teardown du 10 décembre 2026

Compte `621503942196`, région `eu-north-1`. Avant la suppression, les
tags `Project=velov` et `Owner=b02` ont été contrôlés, y compris sur les
rôles IAM. Le cluster contenait un seul service, à zéro tâche, sans
load balancer ni interface réseau attachée au groupe dédié.

| Ressources | Contrôle après suppression | Sortie |
|---|---|---|
| Service et cluster ECS | `ecs describe-services` et `ecs describe-clusters` | `INACTIVE` pour chacun |
| Révisions ECS 1 et 2 | `ecs delete-task-definitions`, puis `ecs describe-task-definition` et `ecs list-task-definitions` | `DELETE_IN_PROGRESS` sur les deux révisions. Liste des définitions actives vide. |
| Dépôt ECR et images | `ecr describe-repositories --repository-names velov-api-b02` | `RepositoryNotFoundException` |
| Bucket S3 | `s3api list-object-versions` après suppression de 11 versions, puis `s3api head-bucket` après suppression du bucket | Aucune version ni marqueur, puis HTTP 404 |
| Secret | `secretsmanager describe-secret --secret-id velov/b02/api-key` | `ResourceNotFoundException` |
| Groupe CloudWatch | `logs describe-log-groups --log-group-name-prefix /velov/b02` | Liste vide |
| Groupe de sécurité | `ec2 describe-security-groups --group-ids sg-0fd93770f91d1f52d` | `InvalidGroup.NotFound` |
| Rôles IAM | `iam list-roles` filtré sur le préfixe `velov-` | Liste vide |

Les contrôles directs ne montrent plus de ressource facturable issue de
l’inventaire. Ce résultat porte sur le périmètre TP recensé. La preuve
par l’index de tags reste partielle. La dernière lecture renvoyait
sept références ECS, dont trois tâches historiques, le service et le
cluster inactifs et les deux révisions en cours de suppression. La
capture Tag Editor vide demandée par le cours reste à obtenir.

Le service est `INACTIVE`, son déploiement résiduel indique zéro tâche
active et aucun task set n’est présent. AWS indique que la suppression des
révisions peut prendre jusqu’à 24 heures après le retrait d’un déploiement
ou d’un task set. Les sorties directes ci-dessus documentent l’état pendant
ce délai. Les tags sont conservés comme preuve du périmètre d’origine.
[Délais de suppression documentés par AWS](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-definition-state.html).

## Plan de teardown initial

Aucun `scripts/teardown.sh` n’existait dans le dépôt au début de la
préparation. Le plan proposé pour la reprise était le suivant :

1. inventorier les ressources et vérifier propriétaire, région, tags et état;
2. distinguer les ressources TP7/TP8 des ressources partagées ou d'autres TPs;
3. examiner chaque commande et produire un mode simulation (`--dry-run`) qui
   n'effectue aucune suppression;
4. vérifier ensemble le plan et ses identifiants avant confirmation;
5. supprimer uniquement les ressources confirmées, dans un ordre explicite;
6. vérifier ensuite l'absence des ressources ciblées et conserver les preuves.

Ne pas considérer le TP8 comme terminé avant les validations VM/AWS prévues par
le cours et l'accord humain sur le teardown.
