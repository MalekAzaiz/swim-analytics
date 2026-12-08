# 0001 — Architecture des données : capteurs de la montre, Samsung et frontière acquisition/analyse, séances en blocs

- **Statut** : Acceptée
- **Date** : 2026-12-08
- **Périmètre** : ce dépôt, qui regroupe depuis le 2026-12-08 l'acquisition (`acquisition/` : application Wear OS « Motion Logger » et scripts PC, ancien dépôt `acquire_data_watch` importé avec son historique) et l'analyse (`src/swim_analytics/`)

## Contexte

Jusqu'ici, l'analyse ne lit qu'une source : l'export Samsung Health, qui donne une ligne par longueur (durée, nombre de mouvements, type de nage, repos) — `src/swim_analytics/sources/samsung.py`.

Depuis le 2026-12-07, l'application Motion Logger (`acquisition/`) enregistre les capteurs de la même montre (Galaxy Watch, SM-R870) pendant la séance. Le format est décrit et versionné dans `acquisition/docs/DATA_FORMAT.md` (version actuelle : 2) : accéléromètre, gyroscope, magnétomètre et vecteur de rotation à ~100 Hz, baromètre à ~10 Hz, fréquence cardiaque à ~1 Hz, et `meta.json` (ancrage d'horloge, poignet, longueur du bassin, `session_id`, `activity`).

Faits établis sur la séance du 2026-12-07 (`$TRAINING_DATA_DIR/raw/watch/20261207_171912`, fractionné 500 m + 10 × 100 m + 650 m), comparée à l'export Samsung `samsunghealth_…_20261207192746`. Cette séance est **en format 1** (appli 0.1) : accéléromètre, gyroscope, magnétomètre et fréquence cardiaque seulement, sans baromètre ni vecteur de rotation. Les mesures viennent d'une exploration ponctuelle, non versionnée :

- **Mouvements** : un pic du gyroscope (axe y, filtré passe-bas 3 Hz, seuil 5 rad/s) par cycle du bras portant la montre. Total détecté : **1 233** contre **1 231** pour Samsung (0,2 %). Un « mouvement » Samsung est donc un cycle complet du bras de la montre.
- **Pauses** : les 13 pauses de la montre correspondent aux creux d'activité du gyroscope. Samsung ne les note pas dans les longueurs (`resting_time` = 0 et `interval` = 1 partout) ; elles n'apparaissent que dans `live_data_internal.json`, comme écart entre l'heure réelle (`start_time`) et le temps d'exercice (`elapsed_time`).
- **Heures des longueurs** : Samsung ne donne que des durées. Les estimer en cumulant depuis le début de séance dérive après chaque pause (limite déjà notée dans `acquisition/tools/trim_samsung.py`). Même en tenant compte des pauses, l'heure d'une fin de longueur reste incertaine d'environ 10 s : avec ces frontières, les comptages de mouvements par longueur ne concordent à ±1 que pour ~80 % des longueurs.
- **Volume** : 54 Mo de CSV pour 68 min d'enregistrement (format 1), soit ~50 Mo/h, mesuré sur une seule séance.

Le code d'acquisition range déjà ses données hors du dépôt, dans `$TRAINING_DATA_DIR` (par défaut `~/TrainingData`) : `raw/watch/`, `raw/samsung/`, `processed/` (`acquisition/tools/pull_sessions.py`). Ses scripts PC font aussi un travail propre à la natation et à Samsung (`acquisition/tools/trim_samsung.py` : découpage sur la séance Samsung, heures estimées des longueurs), qui recouvre ce que l'analyse doit faire.

Les deux parties vivaient dans deux dépôts séparés ; chaque sujet commun (format, découpage, `trim_samsung.py`) imposait des allers-retours. Elles sont regroupées dans ce dépôt (`git subtree`, historique conservé, adresses e-mail des commits remplacées par l'adresse noreply avant import) ; l'ancien dépôt `acquire_data_watch` (local, jamais publié) n'est plus utilisé.

## Décision

**Les capteurs de la montre deviennent, indicateur par indicateur, la source principale de l'analyse ; Samsung devient la référence de validation et la solution de repli ; `acquisition/` enregistre et convertit, `src/swim_analytics/` interprète.**

### 1. Rôle des sources

| Source | Rôle |
|---|---|
| Capteurs Motion Logger (`raw/watch/`) | Source principale **visée** : longueurs, virages, mouvements, pauses et répétitions sont à terme calculés à partir des capteurs. L'application est lancée à chaque séance. |
| Samsung Health (`raw/samsung/`) | (0) Source des KPIs actuels tant que l'indicateur équivalent n'a pas été validé à partir des capteurs. (a) Référence pour valider nos algorithmes, séance par séance (nombre de longueurs, mouvements, distance). (b) Repli : une séance sans enregistrement Motion Logger est analysée comme aujourd'hui, à partir des longueurs Samsung. (c) Contexte : la note saisie dans Samsung Health est le seul endroit où l'on décrit la séance (type, ressenti). |

**Transition** : chaque indicateur passe aux capteurs seulement une fois validé contre Samsung sur de vraies séances ; les indicateurs nouveaux (que Samsung ne donne pas) s'ajoutent au dashboard dès leur validation. Samsung ne devient un simple repli qu'au critère fixé dans les Points ouverts.

Pendant la nage, aucune saisie sur la montre (boutons, annotations) : avec le verrouillage eau, ce n'est pas réaliste. Les pauses sont détectées dans les capteurs.

### 2. Dossier de données commun

Un seul dossier, hors du dépôt git, désigné par la variable d'environnement **`TRAINING_DATA_DIR`** (défaut `~/TrainingData`), lu par l'acquisition et l'analyse :

```
$TRAINING_DATA_DIR/
  raw/watch/<YYYYMMDD_HHMMSS>/    enregistrements Motion Logger (CSV + meta.json), écrits par pull_sessions.py
  raw/samsung/<export>/           exports Samsung Health dézippés
  processed/                      tout le reste : Parquet, tables dérivées, base DuckDB
```

- `raw/` est écrit une fois puis **jamais modifié** (seule exception : `raw/notes/`, traductions validées des notes, §5) ; c'est **la seule partie sauvegardée**.
- `processed/` est **reconstructible à tout moment** à partir de `raw/` ; il n'est pas synchronisé (pas de OneDrive sur une base DuckDB ouverte).
- **Chaque partie n'écrit, ne supprime et ne reconstruit que son propre sous-dossier de `processed/`** : `processed/parquet/` pour l'acquisition ; `processed/swim/` pour l'analyse. Aucune ne touche aux fichiers de l'autre. Jusqu'à la migration de `trim_samsung.py` (§3), `processed/trimmed/` appartient encore à l'acquisition.
- Les données de démo synthétiques ne sont jamais écrites dans `raw/`.
- Aucune donnée dans le dépôt : ni `data/` ni `acquisition/data/`.
- Sans `TRAINING_DATA_DIR` ni données, le dashboard continue d'afficher la démo synthétique (cas de Streamlit Community Cloud).

### 3. Frontière entre acquisition et analyse

| Étape | Partie | Remarque |
|---|---|---|
| Enregistrer les capteurs sur la montre | `acquisition/` | application Motion Logger |
| Rapatrier `raw/watch/` | `acquisition/` | `acquisition/tools/pull_sessions.py` |
| Convertir en Parquet (`processed/parquet/`) | `acquisition/` | générique, tous sports, sans rien interpréter |
| Lire les exports Samsung | `src/swim_analytics/` | `sources/samsung.py` |
| Associer un enregistrement à sa séance Samsung (même activité, recouvrement des horaires ; un enregistrement commencé quelques minutes avant la séance est normal) | `src/swim_analytics/` | repris de `acquisition/tools/trim_samsung.py` |
| Placer les longueurs Samsung dans le temps, pauses comprises (`live_data_internal.json`) | `src/swim_analytics/` | corrige la dérive après pause |
| Détecter mouvements, virages, longueurs, pauses, répétitions dans les capteurs | `src/swim_analytics/` | |
| Valider contre Samsung, KPIs, dashboard, `swim-bilan` | `src/swim_analytics/` | |

`acquisition/tools/trim_samsung.py` **migre vers l'analyse**, dans cet ordre : (1) son travail est repris et validé dans `src/swim_analytics/` ; (2) il est retiré d'`acquisition/`, et `processed/trimmed/` (`<séance>.parquet`, `<séance>_lengths.csv`) cesse d'être une sortie de l'acquisition. Les sorties équivalentes de l'analyse vont dans son propre sous-dossier de `processed/`.

### 4. Contrat entre acquisition et analyse

- Le contrat est **`acquisition/docs/DATA_FORMAT.md`**, versionné par `format_version` (absent = version 1). Toute modification du contenu ou du sens d'un fichier crée une nouvelle version, selon la règle de ce document ; le changement de format et l'adaptation de l'analyse vont dans le même commit.
- L'analyse lit **les fichiers Parquet de `processed/parquet/`** (et `meta.json`, stocké dans leurs métadonnées), pas les CSV.
- L'analyse déclare les versions de format qu'elle sait lire (aujourd'hui 1 et 2 : des séances existent dans les deux) et refuse explicitement une version inconnue, au lieu de la lire de travers : l'enregistrement est ignoré avec un avertissement, et la séance est analysée à partir de Samsung si l'export existe (repli du §1).

### 5. Séances : blocs prévus et blocs réalisés

Une séance est découpée en **blocs** ; les KPIs sont calculés par bloc et comparés **uniquement entre blocs de même clé**, jamais séance entière contre séance entière. Clé de comparaison : (forme : fractionné ou continu ; distance d'une répétition, ou du bloc s'il est continu ; ensemble des modificateurs). Ainsi `8x100` se compare à `10x100`, pas à `4x50` ni à `400`.

**Prévu : la note de la séance Samsung** (champ `com.samsung.health.exercise.comment` du CSV d'exercice), **en syntaxe fixe**. Un bloc par `/`, forme `[N x] distance [modificateurs…] [@départ] [comptages]`, casse et accents ignorés :

```
400 ech / 8x100 @1'45 / 4x50 jambes / 200 pull plaquettes / 200 souple
```

- Distances en mètres. `NxD` = fractionné (N répétitions de D m) ; sans `NxD`, bloc continu. `@départ` en `1'45` ou `1:45`.
- Modificateurs, cumulables : `ech`, `continu` (défaut), `pull`, `plaquettes`, `jambes`, `educ`, `souple`, `etalon`. Le matériel compte : en `jambes`, le nombre de mouvements est ignoré.
- `etalon` (réservé, exploité plus tard) : mouvements comptés à la main, séparés par `-`, ex. `4x50 etalon 18-18-19-19`. C'est la seule vérité terrain du compteur de mouvements.
- Un mot inconnu rend **toute la note** illisible (pas de lecture partielle) : voir « Jamais d'échec ».
- **Note libre** : traduite dans cette syntaxe par Claude pendant `/bilan-natation`, montrée au nageur qui la valide, puis enregistrée. Exemple : « échauffement 400, puis 8 fois 100 départ 1'45, 200 pull pour finir » → `400 ech / 8x100 @1'45 / 200 pull`. Le code ne lit que la syntaxe fixe ; aucun appel à un modèle de langage dans le traitement. Une note déjà en syntaxe fixe est lue directement, sans traduction.
- Les traductions validées ne sont pas reconstructibles : elles vont dans **`raw/notes/<date>_<heure de début>.txt`** (note d'origine + traduction), sauvegardé avec le reste de `raw/`. C'est la seule partie de `raw/` écrite à la main ; un fichier n'est remplacé que par une nouvelle traduction validée.

**Réalisé : découpage aux pauses.** Les pauses viennent de `live_data_internal.json` (Samsung), recalées sur des longueurs entières. Ce découpage doit d'abord être **validé sur la séance du 2026-12-07 contre le gyroscope** : lors de l'exploration (non versionnée), il décalait les répétitions d'une longueur à partir de la 5e. S'il ne tient pas, le découpage vient des capteurs quand un enregistrement existe, de Samsung sinon.

**Rapprochement** prévu ↔ réalisé : bloc par bloc, d'abord le nombre de répétitions, puis la distance. Un écart dans un bloc donne un avertissement (« 7 répétitions faites sur 8 »), jamais un rapprochement forcé. Si le nombre de blocs prévus et réalisés diffère (bloc sauté ou ajouté), avertissement : les blocs réalisés sont affichés sans le prévu et exclus des comparaisons par clé.

**Jamais d'échec** : note absente ou illisible, découpage impossible → la séance est un seul bloc `continu`, comme aujourd'hui (c'est le cas des anciennes séances).

## Conséquences

- L'analyse gagne une deuxième source (enregistrements Motion Logger) et un module de traitement du signal ; le format commun `SwimData` (`schema.py`) s'étend pour porter ce que Samsung ne donne pas : au minimum les mouvements (un par cycle de bras, horodaté) et les blocs de séance (répétitions et pauses). Le schéma exact sera fixé à l'implémentation.
- Le dashboard et `swim-bilan` cessent de lire `data/` à la racine du dépôt et lisent `$TRAINING_DATA_DIR` (le sort de `SWIM_DATA_DIR` reste ouvert). Les exports Samsung de `analyse_watch/data/` (dont `samsung_health 2026-12-05`, nommé autrement) sont déplacés dans `raw/samsung/` (un seul exemplaire par export) ; `analyse_watch/data/sensor_logger/` (premiers essais avec une autre application) est rangé ou supprimé à ce moment-là.
- Documentation à mettre à jour : `README.md` et `README.fr.md` (toutes les mentions de `data/`, présentation de `acquisition/`) ; la section « Fichiers dérivés » d'`acquisition/docs/DATA_FORMAT.md` et `acquisition/README.md` (retrait de `processed/trimmed/` une fois la migration faite).
- Le dépôt devient bilingue (Kotlin/Gradle dans `acquisition/`, Python ailleurs) ; le déploiement Streamlit et la CI Python restent à la racine, inchangés. Les scripts Python d'`acquisition/tools/` sont exclus de ruff et de la CI (`pyproject.toml`) et leurs dépendances ne sont pas déclarées dans le `pyproject.toml` racine : `pull_sessions.py` y sera intégré plus tard (voir Points ouverts), `trim_samsung.py` disparaît avec sa migration. Le nom « swim-analytics » est gardé ; si la course ou le vélo sont analysés un jour, un renommage sera décidé à part.
- Les indicateurs tirés des capteurs s'ajoutent aux KPIs Samsung (ils ne les remplacent pas) et sont livrés **un à la fois**, chacun validé sur de vraies séances avant d'entrer dans le dashboard ; le premier est la cadence et la régularité des mouvements dans la longueur.
- Effets du §5 : `sources/samsung.py` lit la note (`com.samsung.health.exercise.comment`) et `SwimData` porte les blocs prévus et réalisés ; nouveau lecteur de syntaxe, avec ses tests ; la skill `bilan-natation` gagne l'étape de traduction et validation des notes ; la syntaxe est documentée pour le nageur (README). Ordre : valider le découpage sur la séance du 2026-12-07, puis lecteur de note et blocs, puis KPIs par clé dans le dashboard.
- Chaque séance avec enregistrement produit un écart mesuré avec Samsung (longueurs, mouvements) : c'est l'indicateur de fiabilité de nos algorithmes.
- Acquisition et analyse dépendent d'un même contrat de données : une évolution de l'application qui change le format doit passer par `DATA_FORMAT.md` et une nouvelle `format_version`.
- Seul `raw/` (notes comprises) a besoin d'être sauvegardé (~50 Mo/h de CSV d'après la seule séance mesurée).

## Alternatives écartées

- **Samsung seul** : pas d'accès au détail (mouvements, virages, coulées, rythme dans la longueur), pauses absentes des longueurs, format opaque qui peut changer.
- **Capteurs seuls, Samsung abandonné** : rien pour vérifier nos algorithmes, et aucune analyse le jour où l'application n'a pas tourné.
- **Données dans le dépôt** (`data/`, `acquisition/data/`) : plusieurs endroits à sauvegarder, jumelage sur plusieurs dossiers, risque de committer des données personnelles.
- **Laisser le découpage Samsung et les longueurs dans `acquisition/`** (statu quo) : de l'interprétation propre à la natation et à Samsung dans l'acquisition, en double avec l'analyse.
- **Garder deux dépôts** : deux feuilles de route, contrat éloigné de son consommateur, allers-retours permanents tant que l'application évolue (format 2, baromètre, rotation encore à exploiter).
- **Restructurer en `acquisition/` + `analysis/`** : casserait le déploiement Streamlit (chemins à la racine) pour un gain de symétrie seulement.
- **Conversion Parquet dans l'analyse** : l'acquisition couvre aussi la course et le vélo ; la conversion, générique, reste au plus près du format qu'elle lit.
- **Note libre analysée par un modèle de langage pendant le traitement** : résultats non reproductibles, coût et clé API à chaque séance, absent de la démo en ligne.
- **Saisir les pauses ou le contexte sur la montre** : impraticable dans l'eau (verrouillage eau) ; le contexte a déjà sa place dans la note Samsung.

## Points ouverts

- **Variable `SWIM_DATA_DIR`** (aujourd'hui : dossier des exports Samsung, lu par `app.py` et `bilan.py`) : la supprimer au profit de `TRAINING_DATA_DIR`, ou la garder comme réglage de la démo.
- **Emplacement des données de démo** (aujourd'hui `data/demo/`, `demo.py`) une fois `data/` abandonné : hors de `raw/`, par exemple un dossier temporaire.
- **Format des tables de `processed/swim/`** (Parquet par séance ou base DuckDB).
- **Critère pour se passer de Samsung** : nombre de séances et écarts acceptables (longueurs, mouvements) avant de ne plus utiliser Samsung qu'en repli.
- **Séance pour laquelle les deux sources existent mais divergent** (longueurs manquantes ou en trop) : quelle source affiche le dashboard — question limitée aux indicateurs déjà passés aux capteurs (les autres restent Samsung).
- **Scripts d'`acquisition/tools/`** : quand et comment les intégrer au paquet Python (dépendances, ruff, tests).
- **Plusieurs enregistrements recouvrant une même séance Samsung** (application relancée) : les fusionner ou garder le plus long.
