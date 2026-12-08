# Guide de démarrage — ISSINDUST-SPI v9.4.0 TAKT

## 1. Installer et lancer

```bash
source ~/mon_environnement/bin/activate
cd ~/issindust-spi-v7
pip install -r requirements.txt
python run_issindust_spi.py
```

Le terminal affiche `ISSINDUST-SPI v9.4.0 'TAKT' → http://127.0.0.1:8787` et le navigateur s'ouvre automatiquement.

## 2. Première session (ordre obligatoire)

1. Connexion : `admin` / `admin`.
2. Bouton **Mot de passe** (barre latérale) → changer immédiatement.
3. Administration → Paramètres → compléter NIF, NIS, NRC, AI, RIB, téléphone, email.
4. Administration → Utilisateurs → créer les comptes réels (DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION) avec mots de passe ≥ 8 caractères.
5. Définir les habilitations par module pour chaque utilisateur.

## 3. Routine quotidienne recommandée

| Moment | Action |
|---|---|
| Début de poste | Revue quotidienne SQCDP : vérifier les alertes dans les fiches source, nommer un responsable et une échéance; parcourir ensuite le Command Center |
| Réception matière | Stocks → Mouvement **ENTRÉE** (stock mis à jour automatiquement) |
| Devis client | Ventes → Devis → lignes → statut ENVOYÉ ; à l'acceptation → Commande |
| Facturation | Ventes → Facture (liée à la commande) → lignes → statut **ÉMISE** (écritures comptables automatiques) |
| Encaissement | Enregistrer le montant payé sur la facture |
| Production | Formats/Lots → plan de coupe estimatif → OF → relevés OEE/Andon et CQ selon les gammes validées |
| Arrêt ou anomalie machine | Équipements → Fiabilité & ordres maintenance → créer/affecter un OT; appliquer les procédures HSE locales; ne clore qu'après travaux, vérification et preuve |
| Pilotage stratégique | Scorecard → définir des objectifs Hoshin/OKR avec indicateur, propriétaire, cible contextualisée, échéance et preuve |
| Achats équipements | Devis multiples → « Comparer tous les devis » (score /100) → décision |
| Fin de journée | Command Center → 💾 Sauvegarde DB |

## 4. Limites importantes des indicateurs

- Les alertes et priorités sont des aides au triage basées sur les enregistrements saisis; elles ne remplacent pas la vérification terrain, les consignes HSE ou la décision d'un technicien.
- Le score de santé machine est heuristique, non prédictif; le MTBF réel n'est pas calculé faute d'heures de fonctionnement fiables.
- Un repère OEE de 85 % est indicatif, pas un objectif universel. Définir les cibles par équipement, équipe et mix produit.
- Le calculateur de coupe donne une estimation par surface et n'est pas un optimiseur géométrique 2D validé pour les sens, bords et traits de coupe.
- Cibles financières, règles fiscales et exigences réglementaires doivent être validées par les responsables compétents en Algérie.

## 5. Raccourcis

- **Ctrl+K** : palette de commandes (aller à n'importe quel module/action)
- **◐ Thème** : clair/sombre (mémorisé)
- **⬇ CSV** sur chaque module : export compatible tableur/comptabilité

## 6. Aide-mémoire des moteurs

| Outil | Où | Ce qu'il fait |
|---|---|---|
| Estimateur de coupe | Plans de coupe | Rendement surfacique estimé, chutes, nombre de feuilles et coût indicatif; les contraintes géométriques doivent être validées par le plan de coupe réel |
| Score devis /100 | Devis équipements | Pondération 25 prix / 20 qualité / 18 efficacité / 15 SAV / 10 délai / 7 garantie / 5 énergie ; ≥ 75 = RECOMMANDÉ |
| BATNA | Offres fournisseurs | Score /5 pondéré 9 critères ; ≥ 4,2 = RETENIR |
| Monte Carlo | Finance | P10 / P50 / P90 du résultat net (volatilité 20 %, garde-fou anti-incohérence) |
| ABC | Articles | Classe A = 80 % valeur cumulée, B = 95 %, C = reste |
| GHOST | Risques | Score = Probabilité × Impact (1–25) |
