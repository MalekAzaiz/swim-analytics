---
name: bilan-natation
description: Faire le bilan d'entraînement natation à partir du dernier export de la montre — chiffres clés via la commande swim-bilan, comparaison avec le bilan précédent et le plan, propositions d'ajustement du plan validées par le nageur, puis écriture du bilan daté et de la nouvelle version du plan dans journal/. À utiliser quand l'utilisateur demande un bilan, un point d'étape, d'analyser ses dernières séances au regard de son plan, ou d'ajuster son plan d'entraînement natation.
---

# Bilan natation

Procédure d'un bilan d'entraînement. Les **chiffres viennent du code** (`swim-bilan`), jamais d'un calcul à la main ;
l'**interprétation et les ajustements** se font avec le nageur, qui valide avant toute modification du plan.

Fichiers (voir `journal/README.md`) :
- `journal/PLAN.md` : plan en cours, versionné (v1, v2…), avec son « Historique du plan » en bas ;
- `journal/bilans/AAAA-MM-JJ.md` : un bilan par fichier, sur le modèle `journal/bilans/_MODELE.md`.

Ces fichiers sont personnels et ignorés par git : ne jamais les ajouter à un commit.

## 1. Vérifier les entrées

1. Un export récent est dans `data/` (la commande prend le plus récent). Si la dernière séance de l'export est
   antérieure au bilan précédent, le dire et demander un nouvel export avant de continuer.
2. `journal/PLAN.md` existe. Sinon, proposer de le créer depuis `journal/PLAN.modele.md` et faire un premier bilan
   sans comparaison.

## 2. Obtenir les chiffres

```
uv run swim-bilan
```

La commande compare automatiquement au dernier fichier de `journal/bilans/` (`--depuis AAAA-MM-JJ` pour une autre
date, `--min-distance` si le plan fixe un autre seuil). Elle sort :
- le tableau des chiffres clés (moyenne des 3 dernières séances analysées) avec l'écart au bilan précédent ;
- les séances depuis le bilan précédent ;
- les nouveaux records.

Reprendre ces valeurs telles quelles dans le bilan. Ne pas les recalculer ni les arrondir autrement.

## 3. Demander le ressenti

La montre ne mesure ni la fatigue ni les douleurs. Avant d'interpréter, poser **en une seule question** :
- fatigue générale et sommeil ces dernières semaines ;
- douleurs (épaules en particulier) ;
- séances du plan réellement faites ou sautées, et pourquoi ;
- ressenti sur les fractionnés (allure tenue ? trop dur ?) ;
- changement d'objectif ou de date de course.

## 4. Analyser

Lire `journal/PLAN.md` et le bilan précédent, puis pour **chaque priorité du plan**, confronter son indicateur à
la cible : progresse / stable / se dégrade, avec le chiffre. Relever aussi :
- la charge aiguë / chronique ;
- les nouveaux records ;
- les séances courtes non analysées ;
- tout écart entre ce que dit le plan et ce que montrent les séances (ex. fractionnés prévus mais toutes les
  séances continues).

Rester prudent avec la fréquence cardiaque : mesurée au poignet dans l'eau, elle est indicative.

## 5. Proposer des ajustements

Appliquer ces règles, dans cet ordre. Ce sont des principes d'entraînement génériques, à pondérer par le ressenti ;
toute douleur qui persiste prime sur les chiffres : réduire et conseiller un avis médical.

| Situation | Ajustement proposé |
|---|---|
| Douleur, fatigue marquée ou sommeil dégradé | Réduire volume et intensité d'environ 20–30 % pendant une semaine, pas de progression |
| Charge aiguë / chronique > 1,5 | Revenir au volume des semaines précédentes, pas de progression |
| Charge aiguë / chronique entre 1,3 et 1,5 | Garder le volume actuel, ne rien ajouter |
| Charge aiguë / chronique < 0,8 sans raison (pas de récupération voulue) | Reprendre progressivement le volume habituel |
| Fractionnés : allure cible tenue sur toutes les répétitions et ≤ 15 mouvements par longueur | Étape suivante de la progression du plan |
| Fractionnés : allure non tenue ou > 15 mouvements par longueur sur les dernières répétitions | Rester à la même étape |
| Perte d'allure revenue vers 0 % sur les séances continues | Passer la séance allure course en fractionné à allure course (3 × 500 m ou 5 × 300 m) |
| Perte d'allure qui s'aggrave | Insister sur le départ prudent ; ne pas augmenter la distance de la séance allure course |
| Fatigue technique qui s'aggrave | Garder ou renforcer les éducatifs en fin de séance |
| Distance par mouvement qui baisse alors que la cadence monte | Rappeler la règle des mouvements par longueur ; ralentir l'allure cible des fractionnés |
| Rien ne progresse depuis 2 bilans, sans fatigue | Varier : nouveau format de séries, ou test CSS pour recaler les allures |

Ne jamais augmenter le volume hebdomadaire de plus d'environ 10 % d'un bilan à l'autre.

Présenter au nageur :
1. les constats, priorité par priorité, avec les chiffres ;
2. les ajustements proposés, chacun avec la règle qui le justifie ;
3. une question : les valide-t-il, en partie, ou autrement ?

**Ne modifier aucun fichier avant sa réponse.**

## 6. Écrire

Une fois les ajustements validés :

1. Créer `journal/bilans/AAAA-MM-JJ.md` (date du jour) depuis `_MODELE.md` :
   - « Données » et « Chiffres clés » : copiés de la sortie de `swim-bilan` ;
   - « Constats » : ceux de l'étape 4, ressenti compris ;
   - « Décisions » : les ajustements validés, ou « plan inchangé » ;
   - « Prochain point » : date ou événement (ex. après 2 semaines, après le test CSS).
2. Si le plan change : mettre à jour `journal/PLAN.md` (contenu, numéro de version et date en tête) et ajouter une
   ligne en haut de « Historique du plan » : version, date, changements, lien vers le bilan.
3. Résumer au nageur ce qui a été écrit et ce qui change dans sa prochaine semaine.

Si un besoin d'évolution du code apparaît (nouvel indicateur, type de séance non reconnu…), le noter dans
`docs/ROADMAP.md` plutôt que de le coder pendant le bilan.
