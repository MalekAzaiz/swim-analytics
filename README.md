# Motion Logger — données brutes Galaxy Watch 4

Appli Wear OS minimale qui enregistre, à 100 Hz demandés, **sur la montre et sans téléphone** :
l'accéléromètre (gravité incluse, m/s²), le gyroscope (rad/s), le magnétomètre (µT), le vecteur de rotation (quaternion), le baromètre (hPa) et la fréquence cardiaque.
Des scripts PC récupèrent les séances, les convertissent en Parquet et les découpent selon les séances Samsung Health.

## Où sont les données

Hors du dépôt, dans `TRAINING_DATA_DIR` (par défaut `TrainingData` dans ton dossier utilisateur) :

```
TrainingData/
  raw/watch/<séance>/      CSV + meta.json, tels qu'enregistrés sur la montre   → à sauvegarder
  raw/samsung/<export>/    exports Samsung Health décompressés                   → à sauvegarder
  processed/               reconstructible à tout moment depuis raw/             → inutile à sauvegarder
```

`meta.json` contient `format_version`, `session_id` (UUID), `activity` (swim, run, bike, other), le poignet, le bassin (natation), le niveau et la température de la batterie au début et à la fin, et les fréquences mesurées.

## 1. Installer l'appli sur la montre (une seule fois)

1. Sur la montre : Paramètres > À propos de la montre > Logiciel > taper 7 fois sur **Version du logiciel**.
2. Paramètres > Options de développement : activer **Débogage ADB** et **Déboguer via Wi-Fi**. Montre et PC sur le même Wi-Fi.
3. Dans *Déboguer via Wi-Fi* > **Associer un nouvel appareil** : la montre affiche une IP:port et un code.
   ```
   adb pair IP:PORT_ASSOCIATION      # saisir le code (une seule fois)
   adb connect IP:PORT               # le port de l'écran Déboguer via Wi-Fi (il change à chaque activation)
   ```
   (`adb` se trouve dans `%LOCALAPPDATA%\Android\Sdk\platform-tools`.)
4. `gradlew.bat installDebug`, ou ouvrir le dossier dans Android Studio et cliquer sur Run.
5. Ouvrir **Motion Logger** sur la montre et accepter les autorisations.

## 2. Enregistrer une séance

1. Lancer d'abord l'exercice Samsung Health correspondant (facultatif, sert de référence).
2. Ouvrir Motion Logger, choisir l'activité, le poignet et, en natation, la longueur du bassin, puis **START**.
3. Activer le verrouillage eau. L'enregistrement continue écran éteint et appli quittée.
4. Après la séance, rouvrir Motion Logger et appuyer sur **STOP**.

Chaque START crée une nouvelle séance. Les données sont écrites toutes les 2 s : si l'appli est coupée, seules les 2 dernières secondes sont perdues (`completed: false`). Désinstaller l'appli efface les séances encore sur la montre : les récupérer avant.

## 3. Récupérer et convertir

```
adb connect IP:PORT
python tools/pull_sessions.py        # nécessite pandas et pyarrow
```

- `processed/parquet/<séance>.parquet` : `t_ns, t_epoch_ns, ax, ay, az, gx, gy, gz, mx, my, mz, qx, qy, qz, qw` (gyroscope, magnétomètre et rotation alignés sur l'horodatage d'accéléromètre le plus proche, à ±15 ms), avec `meta.json` dans les métadonnées du fichier.
- `<séance>_hr.parquet` (fréquence cardiaque) et `<séance>_baro.parquet` (baromètre).
- `t_epoch_ns` est en heure UTC (epoch), directement comparable à l'export Samsung Health.

Le script affiche pour chaque séance la fréquence réelle et les trous détectés.

## 4. Découper selon la séance Samsung Health

Télécharger l'export (Samsung Health > Paramètres > Télécharger les données personnelles), le décompresser dans `raw/samsung/`, puis :

```
python tools/trim_samsung.py         # prend l'export le plus récent
```

Un export contient tout l'historique : inutile d'en faire un après chaque séance.

Pour chaque séance, le script trouve la séance Samsung de la même activité (natation piscine, course, vélo) qui la chevauche et écrit :
- `processed/trimmed/<séance>.parquet` : uniquement la plage de la séance Samsung, ±10 s (`--margin-s`)
- `processed/trimmed/<séance>_lengths.csv` (natation) : les longueurs Samsung (mouvements, nage, durée, repos) avec une heure de début et de fin estimée

Limite : Samsung ne donne que la durée et le repos de chaque longueur, pas leur heure. Les heures sont estimées en cumulant depuis le début ; après une pause (fréquente en fractionné, où Samsung note souvent 0 s de repos), elles dérivent. Le script le signale.
