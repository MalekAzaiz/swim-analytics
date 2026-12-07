# Analyse natation piscine (Samsung Health)

Dashboard Streamlit pour suivre ses performances en natation piscine (25 m) à partir d'un export Samsung Health (Galaxy Watch).

## Démarrage

1. Dans l'app Samsung Health : *Paramètres → Télécharger les données personnelles*.
2. Décompresser l'export complet (CSV **et** dossier `jsons/`) dans `data/`.
3. Installer [uv](https://docs.astral.sh/uv/) si besoin : `winget install astral-sh.uv`.
4. Double-cliquer sur `lancer_dashboard.bat`.
   Au premier lancement, uv installe Python et les dépendances aux versions figées dans `uv.lock`.

Lancement manuel :

```
uv run streamlit run src/swim_analytics/app.py
```

## Développement

```
uv sync                 # installe l'environnement (dont pytest et ruff)
uv run pytest           # tests des calculs
uv run ruff check .     # vérification du code
uv run ruff format .    # mise en forme du code
uv add <paquet>         # ajoute une dépendance
```

Le dashboard lit automatiquement **le sous-dossier de `data/` le plus récent** qui contient des séances d'exercice.

## Contenu du dashboard

**Onglet Général**, comparaison des séances :
- allure moyenne /100 m, SWOLF, distance par mouvement, fréquence de nage (mouvements/min) ;
- volume hebdomadaire, perte d'allure en fin de séance ;
- records sur 100 / 200 / 400 / 1000 m (meilleures longueurs consécutives) ;
- tableau de toutes les séances.

**Onglet Détail séance** :
- KPIs comparés à la moyenne des autres séances : irrégularité, perte d'allure en fin de séance, rapport 2e moitié / 1re moitié ;
- allure et mouvements par longueur, temps par 100 m ;
- fréquence cardiaque : courbe, zones, dérive allure/FC.

## Notes sur les données

- Seules les séances de natation piscine (`exercise_type = 14001`) avec au moins 10 longueurs sont prises en compte.
- Les longueurs de moins de 20 s ou de plus de 60 s, ou qui ne sont pas en crawl, sont considérées comme mal détectées et exclues des calculs.
- La fréquence cardiaque mesurée au poignet dans l'eau est **indicative** : elle est souvent peu fiable.
- L'export ne contient pas les données brutes de l'accéléromètre ni du gyroscope.

## Structure

| Fichier | Rôle |
|---|---|
| `src/swim_analytics/data.py` | lecture de l'export et calcul des KPIs |
| `src/swim_analytics/app.py` | interface Streamlit |
| `tests/` | tests sur un mini-export synthétique |
| `pyproject.toml` / `uv.lock` | dépendances et configuration (ruff, pytest) |
| `lancer_dashboard.bat` | lancement en double-clic |
| `data/` | exports Samsung Health (ignoré par git) |
