# Journal des décisions

Choix structurants du projet et leur raison. Le plus récent en haut.

| Date | Décision | Pourquoi |
|---|---|---|
| 2026-12-08 | Repos et blocs lus dans `live_data_internal` (sauts d'horloge), durées des longueurs ramenées à l'échelle du temps d'exercice, pauses avant la 1re / après la dernière longueur ignorées, nouveau bloc après un repos ≥ 15 s (`blocks.py`) | Samsung ne note pas les repos ; sans recalage, la dérive (~1,2 %) décale les coupures d'une longueur. Validé sur la séance du 2026-12-07 : [20, 4 × 10, 26] exact. Un arrêt court au mur reste un repos sans couper le bloc. |
| 2026-12-08 | Architecture des données (capteurs de la montre, Samsung, dossier commun, frontière acquisition/analyse, regroupement des deux dépôts, séances en blocs) : voir [ADR 0001](decisions/0001-architecture-donnees.md) (acceptée) | Décision structurante, détaillée dans une ADR. |
| 2026-12-07 | Déploiement Streamlit Community Cloud via `requirements.txt` (`.` = le projet) en Python 3.13 ; numpy déclaré explicitement | Valeur sûre sans dépendre du support de `uv.lock` ; testé en environnement vierge. numpy était importé par `demo.py` mais seulement installé via pandas. |
| 2026-12-07 | Données de démo synthétiques au format Samsung, générées à la volée quand `data/` ne contient aucun export (jamais versionnées) ; vrais exports toujours prioritaires ; `SWIM_DATA_DIR` pour un autre dossier | Lancer le dashboard sans montre (dépôt public, démo en ligne) sans jamais publier de vraies données. Générateur déterministe et testé (progression réaliste). |
| 2026-12-07 | Interface du dashboard en anglais (onglets Key metrics / Overview / Session detail, dates « 05 Dec ») ; README principal en anglais, version française dans README.fr.md | Projet destiné à être partagé et cité sur un CV en anglais. Le journal, la skill et `swim-bilan` restent en français (usage personnel). |
| 2026-12-07 | Records sur longueurs strictement consécutives (fenêtre invalide si une longueur rejetée tombe dedans), temps nagé hors repos ; charge aiguë/chronique arrêtée à la dernière séance | Relecture du code : un record enjambait une longueur rejetée (meilleur 1500 m surévalué d'environ 30 s) ; les jours après l'export comptaient comme 0 m (ratio de charge surévalué d'environ 10 %). Écart « deux calculs de vitesse » vérifié : identiques (10⁻¹⁴ s). |
| 2026-12-07 | Bilan d'entraînement = commande `swim-bilan` (chiffres) + skill `bilan-natation` (procédure, ajustements validés par le nageur) | Chiffres exacts et reproductibles par le code ; jugement et échange par la skill. Comparaison recalculée à la date du bilan précédent plutôt que relue dans le markdown. |
| 2026-12-07 | Détection des fractionnés reportée jusqu'à une vraie séance exportée | Format d'enregistrement des pauses inconnu ; éviter de coder deux fois. |
| 2026-12-07 | Onglet « Essentiel » : essentiels (allure, distance par mouvement, perte d'allure), utiles, secondaires | Objectif triathlon M ; comparaisons sur la moyenne des 3 premières / 3 dernières séances, moins sensible à une séance isolée. |
| 2026-12-07 | FC vs allure en quadrants autour des médianes ; couleur sombre = ancienne, lumineux = récente | Lisible sur fond sombre ; médianes adaptatives. |
| 2026-12-07 | Fréquence de nage sur un graphique séparé | Elle n'a pas de « meilleur » sens, contrairement aux autres KPIs de progression. |
| 2026-12-07 | Progression : KPIs superposés, chacun sur sa propre échelle 0–1 orientée « haut = mieux » | Un seul axe y malgré des unités différentes ; vraies valeurs au survol. |
| 2026-12-07 | Axe horizontal par séance (sauf bloc Charge, en dates) | Espacement régulier, sans distorsion par les semaines chargées ou creuses. |
| 2026-12-07 | Seuil de distance analysée à 1500 m (réglable) ; le volume et la charge comptent toutes les séances | Distance du triathlon M ; une séance courte fatigue quand même. |
| 2026-12-07 | Analyse séance par séance, pas par mois | Trop peu de séances pour agréger ; moyenne glissante sur 3 séances en option. |
| 2026-12-07 | KPIs ajoutés : décomposition vitesse = amplitude × cadence, fatigue technique, progression des records, charge aiguë/chronique | Retenus après recherche ; indice de nage (stroke index) écarté car contesté. |
| 2026-12-07 | Pas de test CSS pour l'instant | Demande un test dédié. |
| 2026-12-07 | FC affichée mais marquée « indicative » | Mesure au poignet peu fiable dans l'eau (deux groupes nets de séances à allure égale). |
| 2026-12-07 | Séparation sources / format commun / KPIs, sans implémenter d'autre source | Rendre le projet partageable ; une seule source utilisée aujourd'hui. |
| 2026-12-07 | uv, `pyproject.toml`, structure `src/`, pytest, ruff, CI GitHub Actions | Versions figées, tests et qualité du code automatisés. |
| 2026-12-07 | Longueurs hors 1:20–4:00 /100 m ou hors crawl exclues | Longueurs mal détectées par la montre (ex. 14 s). |
