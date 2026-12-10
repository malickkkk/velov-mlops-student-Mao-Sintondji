# TP8 · Audit, travaux locaux et reprise VM/AWS

## Périmètre

Travail réalisé uniquement dans le dépôt local `velov-mlops-student-Mao-Sintondji`.
Aucune commande AWS n'a été exécutée, aucune ressource cloud n'a été créée ou
supprimée, et aucune tentative de connexion à la VM n'a été faite.
Les opérations non vérifiables sont marquées comme telles.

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

La branche locale `tp8` a été créée depuis `tp7`. Aucun commit, push ni tag
`tp8` n'a été créé; les modifications restent à relire et valider.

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

## À reprendre lorsque la VM sera disponible

1. Déployer l'API avec une nouvelle `API_KEY` présente uniquement dans le `.env`
   protégé de la VM.
2. Vérifier `/health` et `/ready` sans clé.
3. Vérifier 401 sans clé et avec une mauvaise clé, puis 200 avec la bonne clé
   sur les trois routes métier via HTTPS.
4. Adapter le scénario Locust et refaire une mesure avec authentification.
5. Vérifier que les journaux n'incluent pas la valeur de la clé.

## À reprendre lorsque AWS sera disponible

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

Les simulations IAM et vérifications AWS ci-dessus sont des actions à effectuer
ultérieurement par les responsables du compte. Elles n'ont pas été lancées ici.

## Teardown : différé

Aucun `scripts/teardown.sh` n'existe dans le dépôt. Aucun teardown n'a été
effectué. Avant toute suppression, les deux membres du binôme devront :

1. inventorier les ressources et vérifier propriétaire, région, tags et état;
2. distinguer les ressources TP7/TP8 des ressources partagées ou d'autres TPs;
3. examiner chaque commande et produire un mode simulation (`--dry-run`) qui
   n'effectue aucune suppression;
4. vérifier ensemble le plan et ses identifiants avant confirmation;
5. supprimer uniquement les ressources confirmées, dans un ordre explicite;
6. vérifier ensuite l'absence des ressources ciblées et conserver les preuves.

Ne pas considérer le TP8 comme terminé avant les validations VM/AWS prévues par
le cours et l'accord humain sur le teardown.
