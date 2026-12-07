# Feuille de route

## En attente

- **Détection des séances fractionnées** : en attente d'un export contenant une vraie séance de fractionné, avec des pauses déclenchées depuis la montre.
  À faire ensuite : vérifier comment les répétitions apparaissent dans les données (champ `interval`, `resting_time`), puis :
  - classer chaque séance en Continu / Fractionné ;
  - ajouter un filtre de type sur les courbes de progression ;
  - ajouter des KPIs propres aux fractionnés : allure des répétitions, régularité entre répétitions, mouvements par longueur, récupération ;
  - ajouter une vue répétition par répétition dans l'onglet Détail.
  - recaler la FC sur l'horloge de séance (`live_data_internal.elapsed_time`) plutôt que sur le premier relevé : écart de 1 à 3 s aujourd'hui (négligeable en continu), mais les pauses des fractionnés pourraient décaler la dérive allure/FC.

## Idées (non planifiées)

- Allure seuil (CSS) à partir d'un test 400 m + 200 m, pour calculer les allures d'entraînement. Écartée pour l'instant : demande un test dédié.
- Lecture et fusion de plusieurs sources à la fois (plusieurs montres) : prendre l'export le plus récent par source, puis dédoublonner les séances.
- Sources Apple Health et fichiers FIT (Garmin, Coros, Suunto) : le terrain est prêt (voir README, « Ajouter une source »).
- Effort ressenti (note de 1 à 10 par séance) pour une charge interne.
- Données brutes de l'accéléromètre via une app Wear OS dédiée : l'export Samsung ne les contient pas.

## Fait

Voir [DECISIONS.md](DECISIONS.md) et l'historique git.
