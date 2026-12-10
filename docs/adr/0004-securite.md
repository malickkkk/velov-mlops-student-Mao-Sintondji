# ADR 0004 · Sécuriser l'API Vélo'v

- Statut : adopté et vérifié sur ECS Fargate. Validation HTTPS sur la VM en attente. Voir [l’audit TP8](../audit_tp8.md).
- Date : 10 décembre 2026
- Périmètre : authentification des routes métier et gestion des secrets

## Contexte

L'API FastAPI expose les prédictions unitaires et par lot ainsi que les
métadonnées du modèle. Avant le TP8, ces routes ne demandaient pas
d'authentification. Le projet possède déjà des points de santé publics, un
proxy de supervision, des gabarits ECS/S3 et un modèle servi depuis un chemin
local ou téléchargé depuis S3.

## Options étudiées

- **Clé API dans `X-API-Key`** : simple à mettre en œuvre pour un service avec
  un nombre limité de clients connus; nécessite une rotation et une protection
  du secret.
- **OAuth2** : adapté à des identités d'utilisateurs, des autorisations
  déléguées et des jetons à durée de vie limitée; ajoute un fournisseur
  d'identité, l'émission/validation de jetons et une gestion de rôles qui ne
  sont pas nécessaires au périmètre actuel.
- **mTLS** : authentifie les clients au niveau transport; exige la distribution,
  le renouvellement et la révocation de certificats côté clients et proxy.

## Décision

Les routes `/v1/predict`, `/v1/predict/batch` et `/v1/model` exigent une clé
fournie par la variable d'environnement `API_KEY` et l'en-tête `X-API-Key`.
La comparaison utilise `secrets.compare_digest`. Une clé absente ou incorrecte
renvoie 401; si le serveur n'est pas configuré, la route échoue fermée avec 503.
`/health` et `/ready` restent publics pour les contrôles de disponibilité.
`/metrics` n'est pas protégé par la clé API; l'accès doit être restreint au
réseau de supervision et le proxy Nginx public de la stack monitoring le masque.

En local, la clé est fournie au runtime via un fichier `.env` ignoré par Git.
Sur ECS, la définition de tâche référence un secret Secrets Manager par ARN;
la valeur ne figure ni dans le JSON ni dans l'image.

Secrets Manager est retenu plutôt que Systems Manager Parameter Store pour le
stockage du secret et son injection ECS. Parameter Store `SecureString` reste
une alternative valable pour une configuration sensible simple et à moindre
coût; il faudrait reconsidérer ce choix si le coût ou le mode de rotation
devenait prioritaire. Les propriétés exactes de rotation dépendent de la
configuration du secret et ne sont pas présumées ici.

## Conséquences

- Les clients métier doivent envoyer `X-API-Key`; Locust et les exemples locaux
  sont adaptés en conséquence.
- Les tests utilisent une clé factice dédiée et n'incluent aucune clé réelle.
- La clé doit être renouvelée après toute divulgation; redémarrer l'API est
  nécessaire pour appliquer une modification de configuration runtime.
- Les endpoints de santé restent utilisables sans authentification. Les
  métriques ne doivent pas être exposées directement à un réseau non fiable.
- Les rôles ECS doivent séparer l'accès ECR/journaux (rôle d'exécution) de
  l'accès en lecture au modèle S3 (rôle de tâche).

## Réexamen

Reconsidérer OAuth2 si le service doit gérer de nombreux utilisateurs ou des
autorisations par rôle. Reconsidérer mTLS si l'identité des clients doit être
garantie au niveau transport. Reconsidérer Parameter Store si la politique de
rotation, le coût ou les contraintes d'organisation changent. Toute décision
de déploiement cloud reste à valider sur la VM et AWS.
