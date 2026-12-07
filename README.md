# ISSINDUST-SPI v9.0 « TAKT »

Système de Pilotage Industriel web local pour ISSINDUST — transformation de verre plat, Béjaïa, Algérie.

Refonte architecturale inspirée de quatre référentiels open source (patterns étudiés, **aucun code copié**) :
[Odoo](https://github.com/odoo/odoo) (modularité, séquences, écritures comptables), [ERPNext](https://github.com/frappe/erpnext) (séries de nommage `PREFIX-YYYY-####`, modèles déclaratifs), [Twenty](https://github.com/twentyhq/twenty) (design : grille 4 px, gris neutres, un accent, clair/sombre égaux, palette Ctrl+K), [Paperclip](https://github.com/paperclipai/paperclip) (registre d'intégrations/preuves).

## Stack

- **Backend** : Python 3.10+, FastAPI, SQLite (WAL, multi-thread sécurisé par verrou)
- **Frontend** : SPA vanilla (zéro dépendance, 100 % hors-ligne), SVG natif, thème clair/sombre
- **Sécurité v8 SENTINEL** : PBKDF2-HMAC-SHA256 (260 000 itérations), sessions HttpOnly SameSite=Strict, verrouillage anti-bruteforce (5 échecs → 15 min), changement de mot de passe initial **obligatoire** (bloquant serveur), en-têtes CSP/DENY/nosniff, **journal d'audit chaîné SHA-256** (falsification détectable), sauvegardes signées SHA-256 — voir [SECURITY.md](SECURITY.md) (modèle de menace STRIDE, mapping NIST CSF 2.0)
- **Portée** : 24 modèles métier, 35+ endpoints, audit trail chaîné, journal comptable simplifié (411 / 44571 / 70x), export CSV de chaque module
- **Pilotage financier v8** : tableau de bord de gestion avec KPI et formules auditable (recouvrement, DSO, BFR, taux de service, taux de NC), seuil de rentabilité, analyse de sensibilité Tornado, Monte Carlo P10/P50/P90 — voir [docs/ISO_9001_MAPPING.md](docs/ISO_9001_MAPPING.md)
- **MES lean + Industrie 5.0 v9** : OEE/TRS auto-calculé (cible 85 %), **Board Andon** temps réel, contre-mesures permanentes **bloquantes** (NC non close sans preuve), Pareto des arrêts, Takt time, santé des actifs (MTBF/MTTR), matrice de compétences (human-centric), énergie & carbone (kgCO₂e/m²) — voir [docs/LEAN_INDUSTRIE5.md](docs/LEAN_INDUSTRIE5.md)

## Modules

| Module | Contenu |
|---|---|
| ⚡ Command Center | KPI temps réel (CA, créances, dettes, stocks critiques, risques, NC), jalons Gantt, audit trail |
| 🧾 Ventes | Clients → Devis → Commandes → Factures (lignes, TVA 19/9 %, journal auto) |
| 🤝 Achats | Fournisseurs, RFQ, offres, **score BATNA** pondéré |
| 📦 Stocks | Articles, mouvements (stock mis à jour automatiquement), **classification ABC** |
| 🏭 Production verre | Formats 3210×2250/2400, lots, **Cutting Optimizer** (rendement, chutes, prix recommandé), OF, ateliers A1–A10 |
| ⚙️ Équipements | CAPEX, comparaison devis multicritère (score /100), maintenance, Equipment Journey (FAT→SAT) |
| 📈 Finance | Plan 2027-2031, **Monte Carlo** P10/P50/P90 avec garde-fou, cash-flow 12 mois, journal |
| 🧭 Gouvernance | Risques GHOST (score P×I auto), OODA, pertes L99/Kaizen, ARTIFACTS (preuves), jalons |
| 🏅 Qualité ISO 9001:2026 | Contrôles CQ/NC-CAPA, audits internes QMS |
| 🔐 Administration | Utilisateurs, habilitations granulaires, paramètres entreprise (NIF/NIS/NRC/AI/RIB), sauvegarde DB, import v6.5.2 |

## Installation (Linux Mint 22.3, PC modeste testé i5-4200U)

```bash
source ~/mon_environnement/bin/activate
pip install -r requirements.txt
python run_issindust_spi.py
```

Le navigateur s'ouvre sur http://127.0.0.1:8787 — serveur **strictement local**, aucune donnée ne sort de la machine.

**Première connexion : `admin` / `admin` — changer le mot de passe immédiatement (bouton « Mot de passe » de la barre latérale).**

## Données

- Base : `~/ISSINDUST_DATA/issindust_v7.db` (la v6.5.2 n'est pas modifiée)
- Migration : Administration → bouton d'import (API `POST /api/admin/import-legacy`) : clients, fournisseurs, articles, factures
- Sauvegardes : `~/ISSINDUST_DATA/backups` (bouton Command Center ou palette Ctrl+K)
- Exports : `~/ISSINDUST_DATA/exports`

## Conformité

- TVA 19 % (standard) et 9 % (réduit) — taux paramétrables
- Mentions facture : NIF, NIS, RC, AI, RIB (Paramètres)
- Droit de timbre : **taux paramétrable, désactivé par défaut** — la règle applicable aux paiements en espèces doit être confirmée avec votre comptable (je ne peux pas confirmer le barème exact en vigueur)
- ISO 9001:2026 (6ᵉ édition, publiée le 16/09/2026, transition jusqu'au 30/09/2029 — source iso.org) : documented info → ARTIFACTS ; nonconformity/CAPA → CQ ; audits internes → QMS ; risque → GHOST ; indicateurs → Command Center
- **Avertissement** : validation fiscale/comptable finale par votre comptable/CAC et les textes algériens applicables.

## Tests

39 vérifications d'intégration (sécurité, verrouillage, chaîne d'audit falsifiée, CRUD, naming, facturation exacte, stock, moteurs, OEE exact, garde NC→contre-mesure, MTBF/MTTR, carbone, takt, sauvegarde signée) — 39/39 PASS lors de la livraison.

## Historique

- **v7.0 « NEXUS »** : refonte web locale complète — voir [CHANGELOG.md](CHANGELOG.md)
- **v8.0 « SENTINEL »** : durcissement sécurité + arsenal de pilotage financier
- **v9.0 « TAKT »** : MES lean (OEE, Andon, contre-mesures) + Industrie 5.0 (compétences, carbone, santé des actifs)
