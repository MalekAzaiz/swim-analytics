# Swim IMU Logger — design

Date : 2026-12-07

## Intention

Enregistrer les données **brutes** des capteurs d'une Galaxy Watch 4 (Wear OS) pendant des séances de natation de 1 à 2 h, pour analyser chaque mouvement de bras dans un projet séparé (swim-analytics). Samsung Health n'expose que des données agrégées, d'où ce projet.

## Objectifs

- Accéléromètre 3 axes (m/s²) et gyroscope 3 axes (rad/s), **100 Hz visés** (50 Hz minimum acceptable).
- Horodatage par échantillon, en ns, sur l'horloge de la montre, recalable sur l'heure réelle (alignement avec l'export Samsung Health).
- Magnétomètre 3 axes (µT) et fréquence cardiaque (bpm, quand le capteur en publie) en bonus.
- Un fichier par séance + métadonnées : poignet, longueur du bassin, fréquence réelle mesurée, modèle de montre, heure de début/fin.
- Fonctionne **sans téléphone**, pendant 2 h, écran verrouillé (verrouillage eau), sans perte si l'appli est tuée en cours de séance (données déjà écrites conservées).
- Récupération sur PC + conversion Parquet en une commande.

## Non-objectifs

- PPG brut / Samsung Health Sensor SDK (reporté).
- Appli téléphone, synchro cloud, analyse ou visualisation sur la montre.
- Détection automatique des longueurs ou des mouvements (c'est le rôle de swim-analytics).
- Publication sur le Play Store.

## Anti-objectifs (échec même si « ça marche »)

- Séance tronquée silencieusement (service tué, Doze) sans que l'utilisateur le sache.
- Fréquence réelle très inférieure à la demande sans que ce soit visible dans les métadonnées.
- Horodatages impossibles à aligner sur l'export Samsung.

## Contraintes

- Galaxy Watch 4, Wear OS (API 30+), installation par ADB en Wi-Fi depuis Android Studio (déjà installé).
- Stockage : ~100 Mo par séance de 2 h en CSV ; espace libre de la montre suffisant pour plusieurs séances.
- Batterie : 2 h de capteurs à 100 Hz + écriture disque doivent tenir.
- La séance Samsung Health peut tourner en parallèle (les capteurs sont partagés).

## Approches envisagées

| | Approche | Compromis |
|---|---|---|
| **A (retenue)** | Appli Wear OS maison en Kotlin, SensorManager, service au premier plan, fichiers locaux, récupération ADB | Contrôle total (fréquence, horodatage, eau) ; demande Android Studio + mode développeur |
| B | Appli de logging existante | Aucun code, mais 100 Hz stable, verrouillage eau et horodatage non garantis |
| C | A + Samsung Health Sensor SDK (PPG brut) | Signal jugé peu fiable dans l'eau, activation Samsung en plus → plus tard |

Choix de l'utilisateur : **A**, à condition que ça reste simple.

## Décisions prises

### Appli montre
- Un écran : bouton **Démarrer/Arrêter**, chrono, fréquence mesurée en direct, nombre d'échantillons.
- Avant le départ : choix du poignet (gauche/droite) et de la longueur du bassin (25/50 m), mémorisés pour la séance suivante.
- Enregistrement dans un **service au premier plan** (type `health`), avec notification permanente et `WakeLock` partiel pour que la montre continue de mesurer écran éteint.
- Capteurs enregistrés avec `samplingPeriodUs = 10 000` (100 Hz) et `maxReportLatencyUs = 0`.
- Horodatage = `SensorEvent.timestamp` (ns, horloge `elapsedRealtimeNanos`). Au démarrage, on enregistre la paire (`elapsedRealtimeNanos`, `System.currentTimeMillis`) pour convertir vers l'heure réelle.
- Écriture : un CSV par capteur, en flux tamponné, vidé (`flush`) toutes les ~2 s. Tout ce qui est déjà vidé est conservé si l'appli est tuée.
- Dossier par séance : `files/sessions/<YYYYMMDD_HHMMSS>/` avec `acc.csv`, `gyro.csv`, `mag.csv`, `hr.csv`, `meta.json`.
- `meta.json` : modèle de montre, version de l'appli, poignet, longueur du bassin, début/fin (temps réel et `elapsedRealtimeNanos`), fréquences demandées et réelles par capteur, nombre d'échantillons, nom des capteurs, indicateur de fin propre (`completed: true/false`).

### Côté PC
- Script Python `tools/pull_sessions.py` : `adb pull` des nouvelles séances → conversion vers **un fichier Parquet par séance**.
- Parquet de séance : la table principale vient de l'accéléromètre, avec les colonnes `t_ns, ax, ay, az, gx, gy, gz` (+ `mx, my, mz`). Le gyroscope et le magnétomètre sont alignés par plus proche horodatage, ce qui évite de rééchantillonner. Les métadonnées sont stockées dans les métadonnées du fichier Parquet. Une table `hr` séparée contient `t_ns, bpm`. Les CSV bruts sont conservés.
- Une colonne ou métadonnée `t0_epoch_ms` permet de recaler la séance sur l'export Samsung.

## Laissé au builder

- Structure du projet Android (Compose for Wear OS conseillé), versions des dépendances.
- Détails de l'interface (tailles, couleurs).
- Choix de la bibliothèque Python (pandas + pyarrow ou polars).
- Tolérance de l'alignement par plus proche horodatage.

## Validation

- Test à sec : 10 min au poignet, écran éteint. On vérifie la fréquence réelle (≥ 95 Hz attendus), l'absence de trous de plus de 50 ms, et le fait que le Parquet s'ouvre correctement.
- Test de 2 h à sec pour mesurer la consommation de batterie.
- Première séance réelle avec l'export Samsung Health en parallèle, puis une séance étalon (4 × 50 m en comptant ses mouvements).
