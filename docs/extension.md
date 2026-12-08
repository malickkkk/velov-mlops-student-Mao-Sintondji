# Extension · Vérifier une alerte de dérive avant réentraînement · niveau 1

## La question

Une semaine froide dégrade-t-elle suffisamment la disponibilité prédite
à H+1 pour que la persistance devienne préférable ?

## La mesure

Rejouer les mêmes stations et créneaux sur une semaine normale et une
semaine froide. Comparer les distances de dérive et le ratio
`MAE modèle / MAE persistance`, globalement et par station. Provoquer aussi une
baisse prolongée du SLI sur un jeu de règles Prometheus de test. Vérifier la
production du rapport, l’état de l’alerte et le temps de détection. La
référence est la semaine normale avec le modèle servi et ses prédictions
sur la fenêtre de test utilisée à l’entraînement.

## Où ça tourne

En local, Docker Desktop et le replay synthétique vérifient les
rapports et les alertes. Sur la VM en S7 ou S8, utiliser les observations
horaires disponibles et un travail quotidien en lecture seule. La première
séance valide les accès et la seconde vérifie un incident de bout en bout.

## Qui fait quoi

- A prépare les semaines, l’accès en lecture seule et la mesure d’erreur.
- B vérifie les alertes et compare les segments avec A.

## Si ça ne marche pas

Livrer les rapports locaux des deux scénarios et les tests Prometheus. La
notification et le passage quotidien restent des validations de la VM.
