# Model card : velov-availability

> Template à compléter par le binôme. Mettez-la à jour à chaque nouvelle version du modèle.
> Inspirée de Mitchell et al., "Model Cards for Model Reporting" (2019).

## 1. Identité
- Nom / version :
- Date d'entraînement :
- Responsables (binôme) :
- Emplacement de l'artefact (fichier, registre, image) :

## 2. Usage prévu
- Ce que le modèle prédit :
- Utilisateurs et décisions alimentées :
- Usages hors périmètre (ce qu'il ne faut PAS faire avec ce modèle) :

## 3. Données
- Source, période couverte, volume :
- Découpage entraînement / test (et pourquoi temporel) :
- Limites connues (stations absentes, événements exceptionnels, météo...) :

## 4. Performance
| Métrique | Modèle | Baseline (persistance) | Seuil d'acceptation |
|---|---|---|---|
| MAE (vélos) | | | |

- Performance par segment (heure de pointe, week-end, station) :

## 5. Contrat d'entrée / sortie
- Champs d'entrée, types, bornes :
- Sortie et unité :
- Comportement sur entrée inconnue (nouvelle station...) :

## 6. Risques et limites
- Dérive attendue (saisonnalité, travaux, nouvelles stations) :
- Données personnelles : les données générées par le simulateur du dépôt
  contiennent des identifiants de station, des timestamps, la capacité, la
  disponibilité et des variables météo. Le schéma examiné ne contient ni
  identifiant d'abonné ni donnée de trajet; ces observations synthétiques ne
  décrivent pas des personnes. Cette conclusion ne couvre pas des fichiers
  locaux non suivis, une source externe non documentée ou de futures données.
- Si des données de trajets ou d'abonnés entraient dans le pipeline, suspendre
  l'ingestion jusqu'à l'examen de leur provenance, de la nécessité des champs,
  de la minimisation/pseudonymisation, des accès et de la durée de conservation;
  demander une validation vie privée/juridique adaptée avant tout entraînement.

## 7. Exploitation
- Latence cible :
- Fréquence de réentraînement prévue :
- Lien vers le runbook :

## 8. Monitoring TP6

Modèle servi `1.0.0`, artefact SHA-256 `e0fc0cc3fda4…`.
La référence comprend les 6 720 lignes de test de l’entraînement. Les
semaines rejouées sont générées avec une graine indépendante. La semaine
froide reprend les profils, les stations et les observations de la semaine
normale à sept jours d’écart, avec −18 °C uniquement sur la température
d’entrée. Cette expérience isole la sensibilité du modèle à cette variable.

| Fenêtre | Paires H+1 | MAE modèle | MAE persistance | Ratio | Distance de dérive température |
|---|---:|---:|---:|---:|---:|
| Test d’entraînement | 6 720 | 1,339 | 1,879 | 0,713 | Référence |
| Semaine normale | 3 360 | 1,316 | 1,805 | 0,729 | 0,636 |
| Semaine froide | 3 360 | 1,422 | 1,805 | 0,788 | 4,193 |

Evidently relève une dérive de température dans les deux semaines
(Wasserstein normalisée, seuil 0,10). La simulation courte produit une
météo différente de la fenêtre de référence et le scénario froid accentue
cet écart. Disponibilité, occupation, prédictions et pluie restent sous
leur seuil respectif de 0,10 dans les deux scénarios. La distance des
prédictions augmente de 0,026 à 0,082 lors du froid.

En semaine normale, les stations 20, 17 et 7 ont les plus fortes MAE.
À froid, les stations 17, 15 et 12 passent en tête. La station 17 monte
à 1,962 vélo contre 2,595 en persistance. Les stations 15 et 12 gardent une
marge plus étroite face à la persistance, à 1,771 contre 1,851 et 1,770 contre
1,810. Le ratio global à froid reste inférieur à 1. Le scénario justifie
une surveillance de ces stations, avec réévaluation sur des observations
réelles avant une décision de réentraînement. Le seuil d’alerte fixé à
1 correspond au moment où le modèle perd son avantage global sur la
persistance. L’alerte est indépendante du seuil de dérive.

| Scénario | Rapport par distribution | Mesures | Détail par station |
|---|---|---|---|
| Normal | [Evidently](../reports/tp6/normal/drift.html) | [JSON](../reports/tp6/normal/summary.json) | [CSV](../reports/tp6/normal/stations.csv) |
| Froid | [Evidently](../reports/tp6/froid/drift.html) | [JSON](../reports/tp6/froid/summary.json) | [CSV](../reports/tp6/froid/stations.csv) |
