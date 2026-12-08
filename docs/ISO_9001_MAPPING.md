# Correspondance qualité indicative — ISSINDUST-SPI

> **Limite importante :** l'édition, la date de publication, les clauses et la période de transition d'une norme ISO doivent être vérifiées dans les publications officielles applicables. Les informations historiques ci-dessous ne sont pas une confirmation de l'édition en vigueur. Ce document décrit des correspondances fonctionnelles indicatives; il ne vaut ni analyse d'écart, ni preuve de conformité, ni avis d'auditeur, ni certification. Faire valider les exigences et le système par les responsables qualité et un organisme compétent avant toute utilisation d'audit.

Les cibles mentionnées dans les tableaux sont des exemples historiques à recalibrer, et non des objectifs recommandés ou garantis.

## 1. Correspondance clauses → modules du logiciel

| Clause ISO 9001:2026 | Exigence (résumé) | Implémentation ISSINDUST-SPI v8 |
|---|---|---|
| 4. Contexte | Comprendre l'organisme, parties intéressées | Risques GHOST (R01–R10 seedés : CA, NESDA/BADR, bail, impayés…), jalons projet |
| 5. Leadership | Politique, rôles, responsabilités | Rôles (ADMIN, DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION) + habilitations granulaires par module |
| 6. Planification | **Risques & opportunités (pensée basée sur les risques)**, objectifs qualité | Module Gouvernance : score P×I automatique, plan de mitigation, statut ; Command Center : risques ≥ 15 en alerte |
| 7. Support | Compétences, informations documentées, traçabilité | **ARTIFACTS** (registre de preuves), audit trail chaîné (v8), documents et références par entité |
| 8. Réalisation | Planification opérationnelle, maîtrise production | Devis → Commandes → OF → Contrôles qualité ; Cutting Optimizer (rendement, chutes) ; ateliers A1–A10 avec capacité vs HARA HACHI BU (80 %) |
| 9. Évaluation des performances | **Surveillance, mesure, analyse, audit interne** | V8 : **tableau de bord de gestion avec KPI et formules auditable** (`/api/finance/kpis`), audits internes QMS, contrôles CQ/NC-CAPA, activité 7 j |
| 10. Amélioration | Non-conformités, actions correctives | NC → CAPA via quality_controls ; pertes L99/Kaizen ; revue via jalons |

## 2. Indicateurs pilotés (clause 9.1) — formules exposées dans l'interface

| Indicateur | Formule implémentée | Cible v8 |
|---|---|---|
| Taux de recouvrement | Encaissé / CA facturé × 100 | ≥ 90 % |
| DSO (délai clients) | Créances / CA × 365 | ≤ 45 j |
| Taux de service stock | Articles ≥ minimum / articles actifs × 100 | ≥ 95 % |
| Taux de non-conformité | CQ NON_CONFORME / contrôles × 100 | ≤ 2 % |
| Rendement coupe | Surface utile / surface feuille × 100 | ≥ 85 % |
| Charge ateliers | Capacité utilisée / capacité nominale | ≤ 80 % (HARA HACHI BU) |

Chaque indicateur affiché dans Finance → « Tableau de bord de gestion » expose **sa formule** :
principe « evidence-first » (réa) — rien n'est affirmé sans sa démonstration.

## 3. Amélioration continue (KAIZEN appliqué au logiciel lui-même)

| Version | Amélioration | Origine |
|---|---|---|
| v7.0 | Refonte web, registre déclaratif, 30 tests | Audit v6.5.2 |
| v8.0 | Durcissement sécurité (7 dépôts de référence), KPI direction, seuil de rentabilité, Tornado, chaîne d'audit, 36 tests | Modèle de menace STRIDE + retours utilisateur |

## 4. Alignement documentaire

- `SECURITY.md` : modèle de menace STRIDE + NIST CSF 2.0 (sécurité de l'information — complément, hors périmètre ISO 9001 mais attendu par les clients B2B).
- `CHANGELOG.md` : maîtrise des modifications documentées (exigence 7.5).
- Export CSV de chaque module : informations documentées exportables pour audit tierce partie.
