# Analyse natation piscine (Samsung Health)

[English](README.md) · **Français**

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://swim-analytics.streamlit.app)

Dashboard Streamlit pour suivre ses performances en natation piscine (25 m) à partir d'un export Samsung Health (Galaxy Watch).

![Onglet Key metrics](docs/screenshots/key-metrics.png)

<details><summary>Autres captures</summary>

![Onglet Overview](docs/screenshots/overview.png)
![Onglet Session detail](docs/screenshots/session-detail.png)

</details>

*Captures réalisées sur les données de démo synthétiques.*

## Essayer sans montre

```
uv run streamlit run src/swim_analytics/app.py
```

Sans export dans `data/`, le dashboard génère et affiche des **données de démo synthétiques** (~10 semaines de séances au format Samsung, avec une progression réaliste) ; un bandeau « Demo data » le signale. Les vrais exports sont toujours prioritaires. Pour régénérer la démo : `uv run swim-demo`.

### Démo en ligne (Streamlit Community Cloud)

Sur [share.streamlit.io](https://share.streamlit.io) : *Create app* → dépôt `MalekAzaiz/swim-analytics`, branche `main`, fichier `src/swim_analytics/app.py`, **Python 3.13** (paramètres avancés). `requirements.txt` installe le projet ; sans dossier `data/` en ligne, l'app tourne sur les données de démo.

En ligne sur **https://swim-analytics.streamlit.app/**. Fonctionnement des mises à jour :

- chaque push sur `main` redéploie l'app automatiquement : environ une minute pour un changement de code, 2 à 3 minutes si les dépendances changent (réinstallation complète) ; les autres branches et les commits locaux n'ont aucun effet ;
- la CI ne bloque **pas** le déploiement : les deux tournent en parallèle, donc du code cassé poussé sur `main` passe en ligne même si les tests échouent. Lancer `uv run pytest` et l'app en local avant de pousser, et utiliser une branche à part pour les gros changements ;
- en ligne, l'app affiche toujours les données de démo (`data/` n'est pas dans le dépôt) ; modifier le générateur de démo change ce que voient les visiteurs ;
- *Manage app* (en bas à droite de l'app, une fois connecté) affiche les journaux du serveur et permet de redémarrer l'app ; une app gratuite se met en veille après quelques jours sans visite et met ~30 s à se réveiller.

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

Le dashboard lit automatiquement **le sous-dossier de `data/` le plus récent** qui contient des séances d'exercice (le dossier `demo` n'est utilisé qu'en l'absence de vrai export). La variable d'environnement `SWIM_DATA_DIR` permet de lire les exports d'un autre dossier.

## Contenu du dashboard

> L'interface du dashboard est en anglais.

**Onglet Key metrics**, pour l'objectif triathlon M (moyenne des 3 dernières séances vs des 3 premières) :
- essentiels : allure moyenne /100 m (et meilleur 1500 m), distance par mouvement, perte d'allure en fin de séance ;
- utiles : décomposition de la vitesse, fatigue technique, fréquence de nage, charge aiguë / chronique ;
- secondaires : SWOLF, records 100 et 400 m, FC moyenne (indicative).

**Onglet Overview**, comparaison des séances :
- allure moyenne /100 m, SWOLF, distance par mouvement, fréquence de nage (mouvements/min) ;
- volume hebdomadaire, perte d'allure et fatigue technique (mouvements) en fin de séance ;
- décomposition de la vitesse : part due à l'amplitude (distance par mouvement) et à la cadence ;
- records sur 100 / 200 / 400 / 1000 / 1500 m (meilleures longueurs consécutives) et leur progression ;
- charge aiguë / chronique (volume 7 j ÷ moyenne hebdo 28 j) avec zone sûre 0,8–1,3 ;
- tableau de toutes les séances.

**Onglet Session detail** :
- KPIs comparés à la moyenne des autres séances : irrégularité, perte d'allure en fin de séance, rapport 2e moitié / 1re moitié ;
- allure et mouvements par longueur, temps par 100 m ;
- fréquence cardiaque : courbe, zones, dérive allure/FC.

## Bilan d'entraînement

Deux pièces, à ne pas confondre :

| | Quoi | Rôle |
|---|---|---|
| `swim-bilan` | commande Python (testée) | calcule les chiffres clés, identiques à l'onglet Key metrics, et les compare au bilan précédent |
| `bilan-natation` | skill Claude Code (`.claude/skills/bilan-natation/`) | procédure du bilan : chiffres, ressenti, analyse du plan, ajustements proposés, écriture du journal |

**Faire un bilan** :
1. déposer le nouvel export dans `data/` ;
2. dans Claude Code, à la racine du projet : `/bilan-natation` (ou « fais le bilan natation ») ;
3. Claude lance `swim-bilan`, demande le ressenti, confronte chaque priorité du plan à son indicateur et propose des ajustements selon des règles explicites (charge, tenue des fractionnés, perte d'allure…) ;
4. après validation seulement, il écrit `journal/bilans/AAAA-MM-JJ.md` et, si le plan change, sa nouvelle version dans `journal/PLAN.md`.

**Voir seulement les chiffres**, sans Claude :

```
uv run swim-bilan                         # compare au dernier fichier de journal/bilans/
uv run swim-bilan --depuis 2026-11-01     # compare à une autre date
uv run swim-bilan --min-distance 1000     # autre seuil de distance analysée
```

Pour comparer, la commande recalcule les chiffres à la date du bilan précédent à partir du même export : rien n'est relu dans les fichiers markdown.

Les règles d'ajustement sont des principes d'entraînement génériques, pondérés par le ressenti ; elles ne remplacent pas un coach ni un avis médical.

## Notes sur les données

- Seuil de distance réglable dans la barre latérale (1500 m par défaut, distance du triathlon M) : les séances plus courtes sont exclues des comparaisons et des records, mais comptent dans le volume et la charge.
- Seules les séances de natation piscine (`exercise_type = 14001`) avec au moins 10 longueurs sont prises en compte.
- Les longueurs d'allure hors 1:20–4:00 /100 m (soit 20–60 s en bassin de 25 m), ou qui ne sont pas en crawl, sont considérées comme mal détectées et exclues des calculs.
- Les records sont du temps nagé sur des longueurs strictement consécutives (virages inclus, repos exclus, sans longueur rejetée au milieu) : pas des temps de course.
- La fréquence cardiaque mesurée au poignet dans l'eau est **indicative** : elle est souvent peu fiable.
- L'export ne contient pas les données brutes de l'accéléromètre ni du gyroscope.

## Ajouter une source (Apple, Garmin/FIT…)

```
sources/samsung.py ─┐
sources/<autre>.py ─┼─► SwimData (schema.py) ─► kpis.py ─► app.py
                    ┘
```

1. Créer `src/swim_analytics/sources/<plateforme>.py` avec :
   - `NAME` : nom affiché ;
   - `detect(path) -> bool` : reconnaît un export de cette plateforme ;
   - `read(path) -> SwimData` : produit les trois tableaux décrits dans `schema.py`, avec les types de nage normalisés (`freestyle`, `kick`…).
2. L'ajouter à `SOURCES` dans `sources/__init__.py`.
3. Ajouter un test `tests/test_<plateforme>.py` sur un mini-export synthétique.

Les KPIs et le dashboard n'ont rien à modifier.

## Structure

| Fichier | Rôle |
|---|---|
| `src/swim_analytics/schema.py` | format commun des données (séances, longueurs, FC) |
| `src/swim_analytics/sources/` | une lecture par plateforme (`samsung.py`) + détection automatique |
| `src/swim_analytics/kpis.py` | calcul des KPIs, indépendant de la source |
| `src/swim_analytics/app.py` | interface Streamlit |
| `src/swim_analytics/bilan.py` | commande `swim-bilan` |
| `src/swim_analytics/demo.py` | générateur de données de démo synthétiques (`swim-demo`) |
| `.claude/skills/bilan-natation/` | skill Claude Code du bilan d'entraînement |
| `tests/` | tests des KPIs (format commun), de la source Samsung (mini-export synthétique), de `swim-bilan` et des données de démo |
| `pyproject.toml` / `uv.lock` | dépendances et configuration (ruff, pytest) |
| `lancer_dashboard.bat` | lancement en double-clic |
| `data/` | exports Samsung Health et données de démo générées (ignoré par git) |
| `docs/` | feuille de route (`ROADMAP.md`) et journal des décisions du projet (`DECISIONS.md`) |
| `journal/` | plan d'entraînement et bilans datés : seuls les modèles sont versionnés, le contenu personnel est ignoré (voir `journal/README.md`) |
