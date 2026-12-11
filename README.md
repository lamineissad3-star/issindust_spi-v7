# ISSINDUST-SPI v10.2.0 « HABILITATION »

Système de Pilotage Industriel web local pour ISSINDUST — transformation de verre plat, Béjaïa, Algérie.

Refonte architecturale inspirée de quatre référentiels open source (patterns étudiés, **aucun code copié**) :
[Odoo](https://github.com/odoo/odoo) (modularité, séquences, écritures comptables), [ERPNext](https://github.com/frappe/erpnext) (séries de nommage `PREFIX-YYYY-####`, modèles déclaratifs), [Twenty](https://github.com/twentyhq/twenty) (design : grille 4 px, gris neutres, un accent, clair/sombre égaux, palette Ctrl+K), [Paperclip](https://github.com/paperclipai/paperclip) (registre d'intégrations/preuves).

## Stack

- **Backend** : Python 3.10+, FastAPI, SQLite (WAL, multi-thread sécurisé par verrou)
- **Frontend** : SPA vanilla (zéro dépendance, 100 % hors-ligne), SVG natif, thème clair/sombre, interface responsive mobile/tablette, pagination par modèle
- **Sécurité v8 SENTINEL** : PBKDF2-HMAC-SHA256 (260 000 itérations), sessions HttpOnly SameSite=Strict, verrouillage anti-bruteforce (5 échecs → 15 min), changement de mot de passe initial **obligatoire** (bloquant serveur), en-têtes CSP/DENY/nosniff, **journal d'audit chaîné SHA-256** (falsification détectable), sauvegardes accompagnées d'un manifeste de contrôle SHA-256 (hachage de vérification, pas une signature cryptographique) — voir [SECURITY.md](SECURITY.md) (modèle de menace STRIDE, mapping NIST CSF 2.0)
- **Portée** : 44 modèles métier (registre `MODELS`), API FastAPI, audit trail chaîné, journal comptable simplifié (411 / 44571 / 70x), export CSV par modèle
- **Pilotage de direction** : revue quotidienne SQCDP priorisée, scorecard équilibrée (finance/flux/qualité/humain/durabilité), objectifs Hoshin/OKR avec responsables et preuves — voir [STRATEGIE_OPERATOIRE.md](docs/STRATEGIE_OPERATOIRE.md)
- **Pilotage financier v8** : tableau de bord de gestion avec KPI et formules auditables (recouvrement, DSO, BFR, taux de service, taux de NC), seuil de rentabilité, sensibilité Tornado et Monte Carlo P10/P50/P90. Les objectifs et hypothèses doivent être validés par l'entreprise; voir la note de correspondance qualité, qui ne vaut pas avis ni certification.
- **MES Lean + Industrie 5.0** : OEE/TRS calculé à partir des relevés (85 % indicatif, non universel), Board Andon, NC avec preuve, Pareto des arrêts, Takt time, ordres de travail maintenance traçables, matrice de compétences et énergie/carbone configurable. Le MTBF n'est pas affiché sans heures de fonctionnement fiables; le score fiabilité est heuristique, non prédictif.

## Modules

| Module | Contenu |
|---|---|
| ⚡ Command Center | KPI temps réel (CA, créances, dettes, stocks critiques, risques, NC), jalons Gantt, audit trail |
| 🧾 Ventes | Clients → Devis → Commandes → Factures (lignes, TVA 19/9 %, journal auto) |
| 🤝 Achats | Fournisseurs, RFQ, offres, **score BATNA** pondéré |
| 📦 Stocks | Articles, mouvements (stock mis à jour automatiquement), **classification ABC** |
| 🏭 Production verre | Formats 3210×2250/2400, lots, **Cutting Optimizer** (rendement, chutes, prix recommandé), OF, ateliers A1–A10 |
| ⚙️ Équipements | CAPEX, comparaison devis multicritère, fiabilité descriptive et ordres maintenance (priorité, sécurité, échéance, travaux, preuve de remise en service), Equipment Journey (FAT→SAT) |
| 📈 Finance | Plan 2027-2031, **Monte Carlo** P10/P50/P90 avec garde-fou, cash-flow 12 mois, journal |
| 🧭 Gouvernance | Risques GHOST (score P×I auto), OODA, pertes L99/Kaizen, ARTIFACTS, jalons, objectifs Hoshin/OKR |
| 🏅 Qualité / HSE | Contrôles CQ/NC-CAPA, audits internes QMS, événements sécurité et environnement; aide à la structuration, sans certification ISO implicite |
| 🎯 Pilotage direction | Scorecard équilibrée, revue quotidienne SQCDP, alertes opérationnelles et lacunes de données |
| 🌱 Industrie 5.0 | Compétences (human-centric), énergie et intensité carbone (durabilité) |
| 🔐 Administration | Utilisateurs, habilitations granulaires, paramètres entreprise (NIF/NIS/NRC/AI/RIB), sauvegarde DB, import v6.5.2 |

## Installation (Linux Mint 22.3, PC modeste testé i5-4200U)

```bash
source ~/mon_environnement/bin/activate
pip install -r requirements.txt
python run_issindust_spi.py
```

Le navigateur s'ouvre sur http://127.0.0.1:8787 — serveur **strictement local**, aucune donnée ne sort de la machine.

Pour une installation existante, voir le [guide de mise à jour](docs/MISE_A_JOUR.md) : sauvegarde, installation sans écraser `~/ISSINDUST_DATA`, vérifications et retour arrière. Pour la revue des 25 dépôts fournis, leurs licences et les choix d'intégration, voir [l'analyse des dépôts](docs/ANALYSE_REPOS_INTEGRATION.md). Le [dossier de présentation avec le code source complet de la v9.4.0](docs/CODE_SOURCE_COMPLET_v9.4.0.md) rassemble les sources textuelles, tests et documents utiles à une revue experte.

**Première connexion : `admin` / `admin` — changer le mot de passe immédiatement (bouton « Mot de passe » de la barre latérale).**

## Données

- Base par défaut : `~/ISSINDUST_DATA/issindust_v7.db` (la v6.5.2 n'est pas modifiée). Pour tester une copie sans toucher à la base active, lancer avec `ISSINDUST_DATA_DIR="$HOME/ISSINDUST_DATA_TEST"`.
- Migration : Administration → bouton d'import (API `POST /api/admin/import-legacy`) : clients, fournisseurs, articles, factures
- Sauvegardes : `~/ISSINDUST_DATA/backups` (bouton Command Center ou palette Ctrl+K)
- Exports : `~/ISSINDUST_DATA/exports` (inclut l'export BI CSV agrégé explicite; voir [`docs/BI_MODELE_SEMANTIQUE.md`](docs/BI_MODELE_SEMANTIQUE.md) pour le grain, les permissions et les limites des mesures)

## Conformité

- TVA 19 % (standard) et 9 % (réduit) — taux paramétrables
- Mentions facture : NIF, NIS, RC, AI, RIB (Paramètres)
- Droit de timbre : **taux paramétrable, désactivé par défaut** — la règle applicable aux paiements en espèces doit être confirmée avec votre comptable (je ne peux pas confirmer le barème exact en vigueur)
- Correspondances qualité indicatives : preuves → ARTIFACTS ; non-conformités/actions → CQ ; audits internes → QMS ; risques → GHOST ; indicateurs → Command Center. Vérifier l'édition officielle des référentiels et faire évaluer le système par les responsables compétents; aucune conformité/certification n'est revendiquée.
- **Avertissement** : validation fiscale/comptable finale par votre comptable/CAC et les textes algériens applicables.

## Tests

Campagne de régression locale :

```bash
python -m unittest discover -s tests -v
```

Cinq suites couvrent le logiciel : `tests/test_ultra_operational.py` (26 scénarios d'intégration dont un passage Monte Carlo à 500 000 itérations), `tests/test_v950_documents.py` (13), `tests/test_v100_pont.py` (13, couche terrain), `tests/test_v101_blindage.py` (14, correctifs d'audit : contrôle d'accès, immutabilité, intégrité référentielle, atomicité) et `tests/test_v102_profils.py` (10, matrice d'habilitation par rôle). Résultats en sandbox : **76/76 PASS**. Vérifiez toujours le compte exact sur la version publiée.

## Données de démonstration

> Les fiches créées au premier lancement (risques types, capacités, plan financier 2027-2031, etc.) sont des
> **EXEMPLES ET HYPOTHÈSES DE DÉMONSTRATION** — pas les chiffres réels d'ISSINDUST. Remplacez-les par vos données
> avant toute décision ou présentation.

## Historique

- **v7.0 « NEXUS »** : refonte web locale complète — voir [CHANGELOG.md](CHANGELOG.md)
- **v8.0 « SENTINEL »** : durcissement sécurité + arsenal de pilotage financier
- **v9.0 « TAKT »** : MES lean (OEE, Andon, contre-mesures) + Industrie 5.0 (compétences, carbone, santé des actifs)
- **v9.5.0 « TAKT »** : renommage des 7 services (Direction Générale, Service Commercial, Service Approvisionnements,
  Service GDS, Service Opérations Méthodes Production, Service Gestion d'Actifs, Service MQHSE),
  intégration des 5 documents commerciaux (BR/BL/BV/Facture pro-format/Facture — impression incluse),
  pipeline commercial pondéré, demandes d'achat, indicateurs GDS — voir [DOCUMENTS_COMMERCIAUX.md](docs/DOCUMENTS_COMMERCIAUX.md)
- **v10.2.0 « HABILITATION »** : matrice d'habilitation RBAC par rôle — 8 rôles (ADMIN, DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION, MAINTENANCE, MQHSE), profil appliqué automatiquement à la création et au changement de rôle, bouton 🏅 Habilitations (visualisation de la matrice + réparation des comptes anciens), correction du PATCH utilisateur qui échouait en 500 depuis l'origine, 76 tests
- **v10.1.0 « BLINDAGE »** : correctifs issus d'un audit externe — contrôle d'accès télémétrie
  (permissions + changement de mot de passe initial imposés), immutabilité `no_edit` imposée serveur,
  lignes figées des documents commerciaux validés, intégrité référentielle à la suppression (409),
  transactions atomiques (écriture + stock + journal + audit tout-ou-rien), index unique des références
  de mouvements, comparaison de clé API à temps constant, horodatages fuseau convertis, états MARCHE
  ouverts comptés, couverture stock par unité homogène, collecteur : clé par variable d'environnement
  ou saisie masquée, harmonisation documentaire
- **v10.0.0 « PONT »** : couche terrain Python — télémétrie machines (`POST /api/mes/telemetry` par
  session ou clé API), seuils → Andon automatique idempotent, timeline d'états machines (durée auto),
  maintenance prévisionnelle **déterministe** (heures de marche vs seuil — pas une prédiction IA),
  collecteur terrain `tools/collecteur_terrain.py` (branchement réel : pymodbus / OPC UA documentés),
  vue « Pont terrain », 14 index SQLite + `PRAGMA optimize`,
  [analyse d'architecture et cartographie des 24 dépôts](docs/ARCHITECTURE_EVOLUTION.md)
