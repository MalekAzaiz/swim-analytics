# Journal d'entraînement

Plan et bilans personnels, **ignorés par git** : seuls ce README et les modèles sont versionnés.

```
journal/
├── PLAN.md               # plan en cours (copie de PLAN.modele.md), versionné v1, v2… avec son historique en bas
└── bilans/
    ├── _MODELE.md        # modèle de bilan
    └── AAAA-MM-JJ.md     # un bilan par fichier
```

## Utilisation

1. Copier `PLAN.modele.md` en `PLAN.md` et le remplir.
2. À chaque point d'étape, copier `bilans/_MODELE.md` en `bilans/AAAA-MM-JJ.md` :
   - **Chiffres clés** relevés dans l'onglet « Key metrics » du dashboard (moyenne des 3 dernières séances), comparés au bilan précédent ;
   - **Constats** ;
   - **Décisions** : si le plan change, nouvelle version dans `PLAN.md` et une ligne dans son « Historique du plan » ;
   - **Prochain point**.
