# Exigences du système velov-availability

Ce document est le contrat du projet fil rouge, de S1 à S9. Chaque session ajoute des briques ;
ces exigences, elles, ne changent pas. Elles servent de grille à chaque rendu de TP et à la soutenance.

Une exigence est **vérifiable** : pour chacune, il existe une commande, un test ou une revue
qui dit oui ou non.

| ID | Exigence | Comment on la vérifie | Vérifiable dès |
|---|---|---|---|
| EX-01 | Une entrée invalide renvoie une erreur 4xx, jamais un 500 | Tests de contrat : bornes, champ inconnu, champ manquant, timestamp sans fuseau → 422 | S1 |
| EX-02 | `/ready` reflète la capacité réelle à prédire | `/ready` répond 503 si le modèle est absent ou son empreinte invalide ; le HEALTHCHECK de l'image interroge `/ready` | S1, S2 |
| EX-03 | Chaque prédiction indique la version du modèle qui l'a produite | Champ `model_version` dans chaque réponse | S1 |
| EX-04 | Le service démarre depuis un clone propre en suivant la procédure documentée | Un autre binôme suit le README sans aide : en Python (S1), avec `docker compose up` (S2) | S1, S2 |
| EX-05 | Le modèle justifie sa complexité face à la baseline de persistance | MAE du modèle inférieure à celle de la persistance sur le test temporel, lue dans `metadata.json` ; seuil automatisé en CI en S4 | S1, S4 |
| EX-06 | Aucun secret dans le dépôt ni dans l'image | `.env` absent de git ; rien dans `docker history` ni `docker inspect` ; scan automatisé à partir de S4 | S2 |
| EX-07 | Les erreurs importantes sont observables dans les logs | Modèle non chargé, base indisponible : la cause est lisible dans les logs (terminal uvicorn en S1, `docker compose logs` en S2) | S1, S2 |
| EX-08 | Chaque prédiction est traçable | Entrées, sortie, version du modèle et horodatage UTC journalisés en base | S2 |
| EX-09 | Un autre binôme peut exploiter le service avec le README et le runbook | Revue croisée : démarrer, vérifier la santé, arrêter, diagnostiquer `/ready` en 503 | S2, S9 |
| EX-22 | Estimer et documenter les coûts du déploiement cloud | Rapport des hypothèses et mesures dans `docs/couts.md` | TERMINÉ pour les mesures TP7 historiques; à réévaluer si l'architecture change |
| EX-23* | Aucun secret réel dans le dépôt ou l'image | Gitleaks sur tout l'historique, chemins suivis et historique Docker | TERMINÉ pour les contrôles exécutés : aucun résultat Gitleaks sur les 11 commits et fichiers courants; build amd64 et historique inspectés sans clé API intégrée |
| EX-24* | Protéger les routes métier par clé API sans bloquer les contrôles de santé | Tests 401/200 sur les routes métier et accès anonyme à `/health` et `/ready` | Matrice réussie en local et sur ECS, benchmark AWS sans échec. Validation HTTPS sur la VM en attente. Voir [l’audit TP8](audit_tp8.md). |
| EX-25* | Limiter les permissions cloud et protéger les modèles/clefs | Revue des politiques, simulation IAM, vérification de l'injection Secrets Manager et du transport TLS | Lecture réelle S3, injection ECS et politique TLS du bucket vérifiées. Refus d’écriture et de suppression observés dans le simulateur. Voir [l’audit TP8](audit_tp8.md). |

## Conventions associées

- **Horodatage** : les instants sont échangés et stockés en UTC, avec fuseau explicite (ISO 8601).
  Les features calendaires sont calculées en heure locale (Europe/Paris).
- **Versions** : une image est identifiée par la version du modèle et le SHA court du commit, jamais par `latest`.

## Suivi

Chaque rendu indique, dans son README, les exigences couvertes et la preuve associée (test, commande, capture).
Les sessions suivantes ajoutent des moyens de vérification (CI, monitoring, scan), pas de nouvelles exigences
sans qu'elles soient inscrites ici.

`*` Le dépôt ne contient pas le libellé officiel détaillé des EX-23 à EX-25.
Leur formulation ci-dessus est un rapprochement provisoire avec le sujet TP8
fourni par le binôme; elle doit être comparée à l'énoncé du cours avant le rendu.
