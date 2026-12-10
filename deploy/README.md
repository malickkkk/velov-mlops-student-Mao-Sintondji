# Déploiement AWS (S7, TP7 et TP8)

Gabarits importés depuis `prof/s7-prep` (`c364301`) sur la branche `tp7`
issue de notre tag `tp6`. Les commandes ci-dessous décrivent la suite
du TP. L’API accepte `MODEL_URI=s3://<bucket>/<préfixe>` et conserve
`MODEL_DIR` pour le chargement local. Elle télécharge les métadonnées et
l’artefact référencé, puis vérifie son SHA-256 avant de le charger.
Le chargement S3 a été vérifié avec l’image amd64 publiée à l’étape 1.

Gabarits fournis : chaque `${VARIABLE}` est remplacée au moment de l'utiliser, jamais dans le
fichier commité (il ne doit contenir ni identifiant de compte ni clé).

| Fichier | Rôle |
|---|---|
| `env.sh.example` | variables du binôme, à copier en `deploy/env.sh` (ignoré par git) |
| `ecs/trust.json` | qui peut endosser les rôles : le service `ecs-tasks.amazonaws.com` |
| `ecs/task-policy.json` | rôle de tâche : lire `models/` dans votre bucket, rien d'autre |
| `ecs/taskdef.json` | définition de tâche Fargate : 0,5 vCPU / 1 Go, deux rôles, `MODEL_URI`, `API_KEY` depuis Secrets Manager, journaux |
| `ecs/secret-policy.json` | TP8 : rôle d'exécution, lecture des secrets `velov/<B>/*` |
| `s3/bucket-policy.json` | TP8 : refuse tout accès au bucket hors TLS |

## Rendre un gabarit

`envsubst` n'existe pas dans Git Bash ni sur macOS sans gettext, et laisse passer une variable
vide. Le script du dépôt échoue au contraire si une variable manque :

```bash
. deploy/env.sh
python scripts/render.py deploy/ecs/taskdef.json > /tmp/td.json
aws ecs register-task-definition --cli-input-json file:///tmp/td.json
```

## Région

Un compte créé avec « Sign up for AWS (new) » a une région imposée (Europe : `eu-north-1`) et
aucune autre n'est utilisable. Mettre cette région dans `deploy/env.sh` ; toutes les commandes du
TP la reprennent. Un compte « advanced » garde `eu-west-3`.

## Étape 2 · Exporter le champion

Le registre dédié `velov-tp7-mlflow-b02` tourne sur la VM, avec une interface
liée à `127.0.0.1:15007`. Le registre précédent avait zéro version.
L’artefact Vélo’v déjà testé sur la VM au TP6 a donc été enregistré dans le
nouveau registre. Le script de validation du projet a accepté sa MAE, son
avantage sur la persistance et sa traçabilité. La version **1** de
`velov-availability` porte l’alias **champion**. La version applicative du
modèle reste `1.0.0`.

Depuis un terminal avec MLflow installé et accès au serveur dédié, le script
d’export récupère le paquet du run et le format natif du registre. Il
contrôle l’empreinte du modèle avant d’écrire le dossier de sortie.

```bash
PYTHONPATH=src python scripts/export_champion.py --out models/tp7-cloud/champion
```

Le préfixe de publication est `s3://velov-models-b02/models/v1/`. Il
contient le fichier `MLmodel`, le modèle natif MLflow et les fichiers
`model.joblib` et `metadata.json` que l’API utilise. Le préfixe est privé.
Sur le poste, `deploy/env.sh` renseigne `MODEL_VERSION` et `MODEL_URI` après
la vérification du chargement. La définition ECS reconstruit le même
préfixe depuis `B` et `MODEL_VERSION`.

Vérification depuis le Mac avec le tag d’image `e98cb52` et le préfixe
ci-dessus. `/ready` a répondu HTTP 200, `/v1/model` a renvoyé
`registry.version=1` avec l’alias `champion` et une requête pour la station 3
a produit une prédiction de 11,33 vélos à H+1. Ces résultats sont historiques,
antérieurs à l'authentification TP8.

## Étape 3 · Service ECS Fargate

Le service `api` du cluster `velov-b02` tourne dans la région
`eu-north-1`. La définition `velov-api-b02:1` utilise l’image du TP7, le
préfixe S3 du champion et une tâche x86 de 0,5 vCPU et 1 Gio. Le rôle
`velov-exec-b02` accède à ECR et aux journaux. Le rôle `velov-task-b02`
lit les modèles du bucket. Les journaux `/velov/b02` sont conservés sept jours.

Le groupe de sécurité limite TCP 8000 à l’adresse IPv4 publique du poste
de test, en `/32`. L’adresse publique de la tâche peut changer lors d’un
redémarrage. Pour la retrouver depuis le poste autorisé :

```bash
source deploy/env.sh
IP="$(bash scripts/task_ip.sh)"
curl --fail "http://$IP:8000/ready"
curl --fail -H "X-API-Key: ${VELOV_API_KEY:?Charger la clé dans l'environnement local sécurisé}" \
  "http://$IP:8000/v1/model"
```

Ne pas placer la clé dans `deploy/env.sh`, une ligne de commande AWS ou un
fichier suivi par Git. Cette commande est une procédure future; elle n'a pas
été exécutée dans le travail local TP8.

Validation depuis le Mac : déploiement ECS stabilisé à une tâche,
`/ready` et `/v1/model` en HTTP 200, champion v1 confirmé, prédiction de
11,33 vélos à H+1 pour la station 3 et flux CloudWatch présent. La tâche
Fargate fonctionne avec la persistance PostgreSQL désactivée. Cette
différence compte pour la comparaison avec le benchmark du TP5.

## Fin de séance et teardown

- Fin du TP7 : `aws ecs update-service --cluster velov-$B --service api --desired-count 0`.
- Le nettoyage complet des ressources est prévu à la fin du TP8.
- `./scripts/task_ip.sh` donne l'IP publique de la tâche en cours.

### Préparation TP8 : clé API

La définition de tâche référence `API_KEY_SECRET_ARN` dans son champ `secrets`;
elle ne contient pas la valeur de la clé. Le rôle d'exécution doit recevoir la
politique `ecs/secret-policy.json`. `deploy/env.sh.example` ne contient qu'un
emplacement vide pour l'ARN à configurer localement. Ces fichiers sont des
gabarits : l'injection n'a pas été testée sur AWS. Une fois la VM et AWS
accessibles, vérifier l'injection, les réponses 401/200 et la procédure de
rotation sans écrire la clé dans les journaux.
