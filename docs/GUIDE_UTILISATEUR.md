# Guide de démarrage — ISSINDUST-SPI v7.0 NEXUS

## 1. Installer et lancer

```bash
source ~/mon_environnement/bin/activate
cd ~/issindust-spi-v7
pip install -r requirements.txt
python run_issindust_spi.py
```

Le terminal affiche `ISSINDUST-SPI v7.0 'NEXUS' → http://127.0.0.1:8787` et le navigateur s'ouvre automatiquement.

## 2. Première session (ordre obligatoire)

1. Connexion : `admin` / `admin`.
2. Bouton **Mot de passe** (barre latérale) → changer immédiatement.
3. Administration → Paramètres → compléter NIF, NIS, NRC, AI, RIB, téléphone, email.
4. Administration → Utilisateurs → créer les comptes réels (DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION) avec mots de passe ≥ 8 caractères.
5. Définir les habilitations par module pour chaque utilisateur.

## 3. Routine quotidienne recommandée

| Moment | Action |
|---|---|
| Début de journée | Command Center : stocks critiques, risques ≥ 15, créances |
| Réception matière | Stocks → Mouvement **ENTRÉE** (stock mis à jour automatiquement) |
| Devis client | Ventes → Devis → lignes → statut ENVOYÉ ; à l'acceptation → Commande |
| Facturation | Ventes → Facture (liée à la commande) → lignes → statut **ÉMISE** (écritures comptables automatiques) |
| Encaissement | Enregistrer le montant payé sur la facture |
| Production | Formats/Lots → Plan de coupe (**Optimiseur** intégré) → OF → CQ |
| Achats équipements | Devis multiples → « Comparer tous les devis » (score /100) → décision |
| Fin de journée | Command Center → 💾 Sauvegarde DB |

## 4. Raccourcis

- **Ctrl+K** : palette de commandes (aller à n'importe quel module/action)
- **◐ Thème** : clair/sombre (mémorisé)
- **⬇ CSV** sur chaque module : export compatible tableur/comptabilité

## 5. Aide-mémoire des moteurs

| Outil | Où | Ce qu'il fait |
|---|---|---|
| Cutting Optimizer | Plans de coupe | Rendement matière, chutes, nb feuilles, coût matière, prix recommandé (objectif ≥ 85 %) |
| Score devis /100 | Devis équipements | Pondération 25 prix / 20 qualité / 18 efficacité / 15 SAV / 10 délai / 7 garantie / 5 énergie ; ≥ 75 = RECOMMANDÉ |
| BATNA | Offres fournisseurs | Score /5 pondéré 9 critères ; ≥ 4,2 = RETENIR |
| Monte Carlo | Finance | P10 / P50 / P90 du résultat net (volatilité 20 %, garde-fou anti-incohérence) |
| ABC | Articles | Classe A = 80 % valeur cumulée, B = 95 %, C = reste |
| GHOST | Risques | Score = Probabilité × Impact (1–25) |
