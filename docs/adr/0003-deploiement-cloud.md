# ADR 0003 · Déployer l’API Vélo’v sur ECS Fargate

- Statut : accepté pour le TP7
- Date : 8 décembre 2026
- Périmètre : prédictions unitaires HTTP de disponibilité à H+1

## Décision

Exécuter l’image Docker x86 de l’API sur une tâche Fargate à Stockholm
(0,5 vCPU et 1 Gio), avec un modèle versionné sur S3 et des journaux
CloudWatch. Le rôle d’exécution couvre ECR et les journaux. Le rôle de
tâche lit uniquement les objets modèles. Le port 8000 est limité au
poste de test. L’état de prédiction PostgreSQL reste propre à la VM
dans cette expérimentation.

## Conséquences observées

Sous 10 utilisateurs Locust, Fargate donne un p95 HTTP de 145,2 ms,
un débit de 16,83 requêtes/s et 0 % d’erreurs. Ce palier respecte le SLO
de 95 % sous 200 ms et de moins de 1 % d’erreurs. Le scénario nominal
est estimé à 1,32 USD par mois pour 40 heures et 100 000 prédictions.
L’adresse publique peut changer à chaque relance et une tâche seule
interrompt le service lors d’un arrêt. La fin du TP remet le nombre de
tâches à zéro.

## Options examinées

- **Lambda**. Le modèle de facturation par exécution devient intéressant pour
  des appels rares avec de longues périodes d’inactivité. Il faut mesurer le
  démarrage à froid avec le chargement du modèle S3 et adapter l’entrée HTTP.
- **Batch horaire**. Une tâche planifiée peut produire toutes les prédictions
  d’une heure et écrire les résultats sur S3. Ce modèle convient aux
  consommateurs qui peuvent lire des résultats préparés à l’avance.
- **Fargate**. Conserve le point d’entrée Uvicorn, le format HTTP et l’image du
  projet. Une tâche reste facturée durant les périodes actives même sans
  requêtes.

## Réexamen

Comparer avec Lambda si les requêtes deviennent sporadiques et si ses
démarrages à froid satisfont le même SLO. Réévaluer le batch si le besoin
métier devient une mise à jour par heure. Refaire une mesure équivalente
avec PostgreSQL avant de décider de déplacer la charge persistée de la VM.

[Mesures et coûts](../couts.md)
