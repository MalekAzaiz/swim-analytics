# Format des données Motion Logger

Référence des fichiers produits par l'appli, **par version du format**.
Pour savoir quelle version décrit une séance, lire `format_version` dans son `meta.json` ; s'il est absent, c'est la version 1.

Règle : toute modification du contenu ou de la signification d'un fichier crée une nouvelle `format_version`, ajoutée en haut de l'historique ci-dessous, avec ce qui change et comment lire les anciennes séances.

## Version actuelle : 2 (appli 0.3, depuis le 2026-12-07)

Un dossier par séance : `raw/watch/<YYYYMMDD_HHMMSS>/` (heure locale de la montre au START).

### Fichiers CSV

Tous ont `t_ns` en première colonne : horodatage du capteur en nanosecondes, horloge `elapsedRealtimeNanos` de la montre (monotone, ne dépend pas de l'heure réglée).
Conversion en heure UTC : `t_epoch_ns = t_ns - start_elapsed_ns + start_epoch_ms × 10⁶` (valeurs de `meta.json`).

| Fichier | Colonnes | Unité | Fréquence (Watch 4) | Capteur Android |
|---|---|---|---|---|
| `acc.csv` | `t_ns, x, y, z` | m/s², **gravité incluse** | ~100 Hz | `TYPE_ACCELEROMETER` |
| `gyro.csv` | `t_ns, x, y, z` | rad/s | ~100 Hz | `TYPE_GYROSCOPE` |
| `mag.csv` | `t_ns, x, y, z` | µT | ~100 Hz | `TYPE_MAGNETIC_FIELD` |
| `rot.csv` | `t_ns, qx, qy, qz, qw` | quaternion unitaire, repère terrestre | ~100 Hz | `TYPE_ROTATION_VECTOR` |
| `baro.csv` | `t_ns, hpa` | hPa | ~10 Hz (maximum du capteur) | `TYPE_PRESSURE` |
| `hr.csv` | `t_ns, bpm, accuracy` | bpm ; `accuracy` = précision Android (0 à 3) | ~1 Hz | `TYPE_HEART_RATE` |

Axes x, y, z : repère de la montre défini par Android (x vers la droite de l'écran, y vers le haut de l'écran, z sortant de l'écran).
Un capteur absent de la montre ne produit pas de fichier.

### meta.json

| Champ | Signification |
|---|---|
| `format_version` | 2 |
| `session_id` | UUID unique de la séance |
| `app_version` | version de l'appli (`0.3`) |
| `activity` | `swim`, `run`, `bike` ou `other` |
| `wrist` | `left` ou `right` |
| `pool_length_m` | 25 ou 50 en natation, `null` sinon |
| `device_model`, `device_manufacturer`, `android_sdk` | la montre |
| `timezone` | fuseau de la montre (ex. `Europe/Paris`) |
| `start_epoch_ms`, `start_elapsed_ns` | ancrage d'horloge pris au START (voir conversion ci-dessus) |
| `stop_epoch_ms`, `stop_elapsed_ns` | idem au STOP |
| `battery_start_pct`, `battery_end_pct` | batterie en % |
| `battery_start_temp_c`, `battery_end_temp_c` | température de la batterie en °C |
| `requested_rate_hz` | fréquence demandée (100) |
| `units` | unités de chaque fichier |
| `sensors` | pour chaque fichier : nom, fabricant, délai minimal, plage et résolution du capteur |
| `stats` | pour chaque fichier : `samples`, `duration_s`, `measured_rate_hz` |
| `completed` | `true` si arrêtée par STOP ; `false` si l'appli a été coupée (données jusqu'au dernier enregistrement, 2 s max perdues ; `stop_*`, `stats` et `battery_end_*` absents) |

### Fichiers dérivés (scripts PC, `processed/`, reconstructibles)

| Fichier | Contenu |
|---|---|
| `parquet/<séance>.parquet` | `t_ns, t_epoch_ns, ax, ay, az, gx, gy, gz, mx, my, mz, qx, qy, qz, qw` aux horodatages de l'accéléromètre ; les autres capteurs sont pris à l'horodatage le plus proche (±15 ms, sinon vide). `meta.json` est dans les métadonnées du fichier (clé `swimlogger_meta`). |
| `parquet/<séance>_hr.parquet` | `t_ns, t_epoch_ns, bpm, accuracy` |
| `parquet/<séance>_baro.parquet` | `t_ns, t_epoch_ns, hpa` |
| `trimmed/<séance>.parquet` | même chose, limité à la séance Samsung ±10 s ; métadonnée `samsung_workout` (datauuid, début, fin) |
| `trimmed/<séance>_lengths.csv` | natation : `n, start_epoch_ns, end_epoch_ns, duration_s, rest_s, strokes, stroke_type, pool_length_m` (heures **estimées**, voir README) |

## Historique

### Version 2 — appli 0.3 — 2026-12-07
- Ajout de `rot.csv` (vecteur de rotation) et de `baro.csv` (baromètre).
- `meta.json` : ajout de `format_version`, `session_id`, `activity`, `battery_*_temp_c` ; `pool_length_m` vaut `null` hors natation.
- Parquet dérivé : ajout des colonnes `qx, qy, qz, qw` et du fichier `_baro.parquet`.

### Version 1 — appli 0.1 et 0.2 — 2026-12-07
- Fichiers : `acc.csv`, `gyro.csv`, `mag.csv`, `hr.csv`, `meta.json` (mêmes colonnes et unités qu'en v2).
- `meta.json` sans `format_version`, `session_id`, `activity` ni température. `battery_start_pct` et `battery_end_pct` seulement à partir de l'appli 0.2.
- Lecture : considérer `activity = swim` ; pas d'identifiant unique (le nom du dossier en tient lieu).
- Séances concernées : `20261207_145632`, `20261207_171912`.
