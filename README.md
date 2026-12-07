# Swim Logger — données brutes Galaxy Watch 4

Appli Wear OS minimale qui enregistre l'accéléromètre (gravité incluse, m/s²), le gyroscope (rad/s), le magnétomètre (µT) et la fréquence cardiaque, à 100 Hz demandés, **sur la montre, sans téléphone**. Un script PC récupère ensuite les séances et les convertit en Parquet.

## 1. Installer l'appli sur la montre (une seule fois)

1. Sur la montre : Paramètres > À propos de la montre > Logiciel > taper 7 fois sur **Version du logiciel**.
2. Paramètres > Options de développement : activer **Débogage ADB** et **Déboguer via Wi-Fi**. Montre et PC sur le même Wi-Fi.
3. Dans *Déboguer via Wi-Fi* > **Associer un nouvel appareil** : la montre affiche une IP:port et un code.
   ```
   adb pair IP:PORT_ASSOCIATION      # saisir le code
   adb connect IP:PORT               # le port affiché sur l'écran Déboguer via Wi-Fi
   ```
   (`adb` se trouve dans `%LOCALAPPDATA%\Android\Sdk\platform-tools`.)
4. Construire et installer :
   ```
   gradlew.bat installDebug
   ```
   ou ouvrir le dossier dans Android Studio et cliquer sur Run.
5. Ouvrir **Swim Logger** sur la montre et accepter les autorisations (capteurs corporels, notifications).

## 2. Enregistrer une séance

1. Lancer d'abord l'exercice Natation de Samsung Health (facultatif, pour la référence).
2. Ouvrir Swim Logger, régler le poignet et le bassin, appuyer sur **START**.
3. Activer le verrouillage eau. L'enregistrement continue écran éteint et appli quittée (notification « Enregistrement en cours »).
4. Après la séance, rouvrir Swim Logger (via l'appli ou la notification) et appuyer sur **STOP**.

Les données sont écrites toutes les 2 s : si l'appli est coupée, seules les 2 dernières secondes sont perdues (`completed: false` dans `meta.json`).

## 3. Récupérer et convertir

```
adb connect IP:PORT
python tools/pull_sessions.py        # nécessite pandas et pyarrow
```

- Bruts : `data/raw/<séance>/acc.csv, gyro.csv, mag.csv, hr.csv, meta.json`
- Parquet : `data/parquet/<séance>.parquet` avec les colonnes `t_ns, t_epoch_ns, ax, ay, az, gx, gy, gz, mx, my, mz` (gyroscope et magnétomètre alignés sur l'horodatage d'accéléromètre le plus proche, à ±15 ms) et `meta.json` dans les métadonnées du fichier ; `<séance>_hr.parquet` pour la fréquence cardiaque.
- `t_epoch_ns` est en heure UTC (epoch), directement comparable à l'export Samsung Health.

Le script affiche pour chaque séance la fréquence réelle et les trous détectés.
