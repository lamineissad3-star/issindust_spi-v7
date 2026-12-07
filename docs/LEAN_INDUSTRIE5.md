# Lean Manufacturing & Industrie 5.0 — ISSINDUST-SPI v9.0 « TAKT »

**Références vérifiées** (README des dépôts étudiés, patterns uniquement — aucun code copié) :
- **IBM/AssetOpsBench** — benchmark industriel IBM : « connecte observations capteurs, connaissance des défaillances, analyse de séries temporelles et flux de maintenance » → module Santé des actifs (MTBF/MTTR/score).
- **ricefishtech/industry4.0-mes** — MES open source (exécution fabrication) → relevés OEE/TRS, board andon.
- **crbnos/carbon** — ERP+MRP+MES+QMS unifié, traçabilité lot/série → intégration CQ ↔ contre-mesures ↔ production.
- **PrimeFoldTools/Andon** — « Stop fixing the same mistake twice » : tout défaut → cause racine → contre-mesure **permanente** ; « pas de "terminé" sans preuve » → règle serveur : **une NC ne peut pas être close sans contre-mesure enregistrée**.
- **huynhkhuanit/aiot-elearning-platform** — écosystème d'apprentissage aligné Industrie 5.0 → matrice de compétences (human-centric).

## 1. Lean Manufacturing implémenté

| Outil lean | Implémentation v9 | Formule / règle |
|---|---|---|
| **OEE / TRS** | `oee_logs` + moteur `MoteurOEE` — calcul **automatique** à l'enregistrement | OEE = Disponibilité × Performance × Qualité ; cible « world-class » 85 % (convention usuelle 90×95×99,5) |
| **Andon** | `andon_signals` (VERT/JAUNE/ORANGE/ROUGE) + board temps réel | Signal ROUGE actif = alerte dans le Command Center ; résolution horodatée ; délai moyen mesuré |
| **Contre-mesures permanentes** | `countermeasures` (5 pourquoi, type POKA_YOKE/STANDARD/FORMATION/MATERIEL) | **Bloquant serveur** : NC NON_CONFORME → statut CLOS refusé (HTTP 400) sans contre-mesure liée (réf. origine) |
| **Pareto des arrêts** | Agrégation des pertes par motif (PANNE, SMED_CHANGEMENT_SERIE, MANQUE_MP…) | Affiché dans OEE → « Pertes par motif » |
| **Takt time** | moteur `MoteurTakt` + endpoint `/api/mes/takt` | Takt = temps disponible / demande client |
| **Heijunka / HARA HACHI BU** (conservé v7) | capacités vs charge 80 % | Command Center |

## 2. Industrie 5.0 (les 3 piliers)

Définition de référence : concept promu par la **Commission européenne** (brief politique 2021 « Industry 5.0 — towards a sustainable, human-centric and resilient European industry ») — une industrie **centrée sur l'humain**, **résiliente** et **durable**. Le programme Horizon Europe finance des projets sur ce cadre (source : commission européenne, citée à titre de définition).

| Pilier | Implémentation v9 |
|---|---|
| **Human-centric** | `skills_matrix` : évaluation 0–4 par compétence (aucun→formateur), besoins formation, taux de polyvalence (résilience organisationnelle) ; l'Andon donne la parole à l'opérateur (signal_par) |
| **Résilient** | Santé des actifs (MTBF/MTTR/score + recommandation), polyvalence des équipes, maintenance préventive vs corrective |
| **Durable** | `energy_readings` + `MoteurCarbone` : kWh/m², CO₂ par atelier et intensité kgCO₂e/m² ; **facteur réseau paramétrable** (`facteur_co2_kg_kwh`, défaut 0,5 = ordre de grandeur — à faire valider par le régisseur, Base Carbone ADEME ; le facteur exact du réseau algérien ne peut pas être confirmé par ce logiciel) |

## 3. Spécifique transformation du verre

- Pertes par motif adaptées : SMED (changement de série — criticité du façonnage), ATTENTE_CQ (verre = contrôle obligatoire avant expédition).
- Intensité carbone **par m² produit** : unité pertinente pour le verre plat (comparaison inter-ateliers : découpe, feuilletage énergivore, trempe).
- Matrice de compétences pré-remplie avec les métiers du verre : DÉCOUPE, FAÇONNAGE, FEUILLETAGE, TREMPE, DOUBLAGE_IGU, SABLAGE, LAQUAGE, CONTRÔLE_QUALITÉ.
- Cohérence avec l'existant : OEE par atelier A1–A10 (mêmes codes que capacités/CARA HACHI BU), CQ liés aux OF, contre-mesures liées aux CQ.

## 4. Boucle d'amélioration complète (KAIZEN opérationnalisé)

```
Signal (Andon/CQ/audit) → Cause racine (5 pourquoi) → Contre-mesure permanente
   → Preuve de clôture (bloquant serveur) → OEE mesuré → Pareto des pertes → nouveau signal…
```
