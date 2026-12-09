# ISSINDUST-SPI v10.0.0 « PONT »

Système de Pilotage Industriel web local pour ISSINDUST — transformation de verre plat, Béjaïa, Algérie.

Refonte architecturale inspirée de quatre référentiels open source (patterns étudiés, **aucun code copié**) :
[Odoo](https://github.com/odoo/odoo) (modularité, séquences, écritures comptables), [ERPNext](https://github.com/frappe/erpnext) (séries de nommage `PREFIX-YYYY-####`, modèles déclaratifs), [Twenty](https://github.com/twentyhq/twenty) (design : grille 4 px, gris neutres, un accent, clair/sombre égaux, palette Ctrl+K), [Paperclip](https://github.com/paperclipai/paperclip) (registre d'intégrations/preuves).

## Stack

- **Backend** : Python 3.10+, FastAPI, SQLite (WAL, multi-thread sécurisé par verrou)
- **Frontend** : SPA vanilla (zéro dépendance, 100 % hors-ligne), SVG natif, thème clair/sombre, interface responsive mobile/tablette, pagination par modèle
- **Sécurité v8 SENTINEL** : PBKDF2-HMAC-SHA256 (260 000 itérations), sessions HttpOnly SameSite=Strict, verrouillage anti-bruteforce (5 échecs → 15 min), changement de mot de passe initial **obligatoire** (bloquant serveur), en-têtes CSP/DENY/nosniff, **journal d'audit chaîné SHA-256** (falsification détectable), sauvegardes signées SHA-256 — voir [SECURITY.md](SECURITY.md) (modèle de menace STRIDE, mapping NIST CSF 2.0)
- **Portée** : 34 modèles métier (registre `MODELS`), API FastAPI, audit trail chaîné, journal comptable simplifié (411 / 44571 / 70x), export CSV par modèle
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

La suite `tests/test_ultra_operational.py` couvre notamment les routes des modèles, le cycle utilisateur/permissions, les validations aux limites, les mouvements de stock, la clôture NC/maintenance avec preuve, les factures, les calculs métier, la scorecard stratégique, l'audit et les sauvegardes. Elle comprend 24 scénarios d'intégration et un passage Monte Carlo à 500 000 itérations. Résultats de la campagne en sandbox : 24/24 PASS.

## Historique

- **v7.0 « NEXUS »** : refonte web locale complète — voir [CHANGELOG.md](CHANGELOG.md)
- **v8.0 « SENTINEL »** : durcissement sécurité + arsenal de pilotage financier
- **v9.0 « TAKT »** : MES lean (OEE, Andon, contre-mesures) + Industrie 5.0 (compétences, carbone, santé des actifs)
- **v9.5.0 « TAKT »** : renommage des 7 services (Direction Générale, Service Commercial, Service Approvisionnements,
  Service GDS, Service Opérations Méthodes Production, Service Gestion d'Actifs, Service MQHSE),
  intégration des 5 documents commerciaux (BR/BL/BV/Facture pro-format/Facture — impression incluse),
  pipeline commercial pondéré, demandes d'achat, indicateurs GDS — voir [DOCUMENTS_COMMERCIAUX.md](docs/DOCUMENTS_COMMERCIAUX.md)
- **v10.0.0 « PONT »** : couche terrain Python — télémétrie machines (`POST /api/mes/telemetry` par
  session ou clé API), seuils → Andon automatique idempotent, timeline d'états machines (durée auto),
  maintenance prévisionnelle **déterministe** (heures de marche vs seuil — pas une prédiction IA),
  collecteur terrain `tools/collecteur_terrain.py` (branchement réel : pymodbus / OPC UA documentés),
  vue « Pont terrain », 14 index SQLite + `PRAGMA optimize`,
  [analyse d'architecture et cartographie des 24 dépôts](docs/ARCHITECTURE_EVOLUTION.md)
