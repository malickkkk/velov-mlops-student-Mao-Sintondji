# Coûts du déploiement cloud (TP7, EX-22)

Binôme b02 · Stockholm (`eu-north-1`) · Mesures du 8 décembre 2026

Les mesures ci-dessous sont celles du TP7, antérieures à l'ajout de la clé API.
Elles restent des données historiques et ne constituent pas une mesure de
performance de l'API après authentification.

## Mesure

Locust 2.48.0 a envoyé des prédictions unitaires depuis le Mac, avec
10 utilisateurs, un débit de montée de 2 utilisateurs/s, 2 minutes
d’exécution et 0,5 s de pause entre réponses et nouvelles demandes.

```bash
source deploy/env.sh
IP="$(bash scripts/task_ip.sh)"
# Charger VELOV_API_KEY depuis un gestionnaire local sécurisé, sans l'afficher.
: "${VELOV_API_KEY:?Définir VELOV_API_KEY dans l'environnement}"
TP5_REQUESTS_CSV=reports/tp7/cloud_requests.csv .venv/bin/python -m locust \
  -f benchmarks/tp5/locustfile.py --headless -u 10 -r 2 -t 2m \
  --host "http://$IP:8000" --csv reports/tp7/cloud --csv-full-history
```

| Configuration | Requêtes au palier | p95 HTTP | Débit | Erreurs | Prédictions sous 200 ms |
|---|---:|---:|---:|---:|---:|
| Fargate · 0,5 vCPU · HTTP | 1 947 | 145,2 ms | 16,83 req/s | 0 % | 99,28 % |
| VM Proxmox · 1 worker · HTTPS | 1 291 | 666,2 ms | 11,15 req/s | 0 % | 25,10 % |
| Contrôle historique TP5 · Docker Desktop · 1 CPU | 1 110 | 70,5 ms | 18,27 req/s | 0 % | 100 % |

La synthèse exclut la rampe et calcule le p95 par rang sur les réponses
réussies. Les exports Locust couvrent l’exécution entière (1 987 requêtes
Fargate et 1 325 sur la VM). La VM a été rejouée avec le scénario du TP5
via son proxy Nginx et un certificat vérifié. Le chiffre historique du TP5
provient de Docker Desktop sur le Mac, sur un palier d’environ une minute.

Fargate respecte le SLO sur ce palier de 10 utilisateurs. Le p95 dans
`_predict` vaut 39,5 ms sur Fargate et 309,1 ms sur la VM. La persistance
PostgreSQL de la VM atteint 105,8 ms au p95. Fargate fonctionne sans
PostgreSQL dans cette configuration. Le p95 de l’écart mesuré par requête
entre le HTTP et `_predict` atteint 120,7 ms sur Fargate et 448,9 ms sur la
VM. Cet écart inclut le réseau, le proxy éventuel, la validation HTTP et
l’attente avant le handler. Le protocole ne sépare pas l’impact de ces
facteurs ni celui de la persistance.

[Mesures et exports Locust](../reports/tp7/) · [Données de synthèse](../reports/tp7/summary.json)

## Hypothèses et tarifs à Stockholm

Estimations en USD hors taxes et crédits. Les scénarios utilisent une seule
tâche Linux x86 de 0,5 vCPU, 1 Gio et 20 Gio de stockage éphémère inclus. Les
heures sont des hypothèses d’exposition et les requêtes des hypothèses de
trafic. Mesures de stockage : 182 316 960 octets pour l’image ECR d’après
`describe-images` et 3 291 433 octets pour les 11 objets du préfixe S3.
Les conversions utilisent des Go décimaux. Les tarifs sont ceux des
catalogues régionaux consultés le 8 décembre 2026.

| Poste | Tarif | Hypothèse de calcul |
|---|---:|---|
| Fargate CPU | 0,0445 $/vCPU-h | 0,5 vCPU pendant les heures actives |
| Fargate mémoire | 0,0049 $/Go-h | 1 Go pendant les heures actives |
| IPv4 publique | 0,005 $/h | Une IPv4 pendant les heures actives |
| Stockage ECR | 0,10 $/Go-mois | Une image, présente tout le mois |
| Stockage S3 Standard | 0,023 $/Go-mois | Le préfixe du modèle, présent tout le mois |
| Lectures S3 | 0,0004 $/1 000 GET | Deux lectures du modèle par démarrage, un démarrage dans chaque scénario |
| CloudWatch Logs | 0,54 $/Go ingéré et 0,028 $/Go-mois archivé | 200 octets de logs par requête, volume uniforme et rétention de 7 jours |
| Trafic Internet sortant | 0,09 $/Go | 1 000 octets par réponse, tarif brut avant franchise éventuelle |

Sources officielles : [catalogue Fargate régional](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonECS/current/eu-north-1/index.json), [IPv4 publique](https://aws.amazon.com/vpc/pricing/), [ECR](https://aws.amazon.com/ecr/pricing/), [catalogue S3 régional](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/eu-north-1/index.json), [catalogue CloudWatch régional](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonCloudWatch/current/eu-north-1/index.json) et [catalogue du transfert régional](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AWSDataTransfer/current/eu-north-1/index.json).

## Trois scénarios mensuels

| Scénario | Requêtes/mois | Tâche active | Fargate | IPv4 | Stockage, logs et trafic | Total estimé |
|---|---:|---:|---:|---:|---:|---:|
| Faible | 10 000 | 4 h | 0,109 $ | 0,020 $ | 0,020 $ | **0,15 $** |
| Nominal | 100 000 | 40 h | 1,086 $ | 0,200 $ | 0,038 $ | **1,32 $** |
| Continu | 1 000 000 | 730 h | 19,820 $ | 3,650 $ | 0,218 $ | **23,69 $** |

Le calculateur donne **1,09 $/mois pour Fargate seul** à 40 h. Le tableau
ajoute l’IPv4, les artefacts, les journaux et le trafic. Le coût nominal
revient à environ **0,0132 $ pour 1 000 prédictions**. ECR et S3 représentent
environ **0,0183 $/mois** à taille constante, auxquels s’ajoute l’archivage
des journaux encore dans leur période de rétention. [Estimation nominale AWS Pricing Calculator](https://calculator.aws/#/estimate?id=6753ade4fafd7da05c2530456fc92984d4bcff5b)

## Fin du TP7

Le service ECS reste défini. AWS a confirmé **0 tâche désirée, 0 active et
0 en attente**. Les frais de calcul et d’IPv4 de cette tâche cessent après
son arrêt. ECR, S3 et les journaux sont conservés pour le TP8.

Après les tests TP8 du 10 décembre 2026, ECS a confirmé zéro tâche avant
le teardown. Les contrôles directs après suppression confirment l’absence
du stockage ECR et S3, du groupe CloudWatch et du secret dédiés.
Voir [l’inventaire et les preuves](audit_tp8.md#preuve-du-teardown-du-10-décembre-2026).
[État de fin relevé via ECS](../reports/tp7/fargate-stop.json) · [ADR de déploiement](adr/0003-deploiement-cloud.md)
