# Lean Manufacturing & Industrie 5.0 — ISSINDUST-SPI 9.4.0 TAKT

Ce document décrit les capacités réellement présentes et leur limite de mesure. Il s'agit d'une conception inspirée de pratiques industrielles, pas d'une revendication d'adhésion à une norme, d'un audit ou d'une certification. L'analyse des 25 dépôts et de leurs licences est dans [ANALYSE_REPOS_INTEGRATION.md](ANALYSE_REPOS_INTEGRATION.md).

## 1. Boucle d'exécution Lean

| Pratique | Fonction du produit | Règle de pilotage / limite |
|---|---|---|
| SQCDP et management visuel | Revue quotidienne avec actions P1–P3 | Alertes construites uniquement à partir des saisies présentes; confirmer sur le terrain et nommer un pilote. |
| Andon | Signaux vert/jaune/orange/rouge par atelier | Un signal rouge reste un signal déclaré; il ne détecte pas automatiquement une situation dangereuse. |
| OEE/TRS | Calcul disponibilité × performance × qualité par relevé; agrégat global pondéré par relevés | Les 85 % apparaissent uniquement comme repère indicatif; définir cible, exclusions et dénominateur par atelier. Le taux ne mesure pas tout le système de production. |
| Pareto des pertes | Temps d'arrêt par motif saisi | Utiliser des catégories stables, une période et un périmètre définis; l'effet Pareto est descriptif, pas causal. |
| Takt | Temps disponible / demande déclarée | Séparer temps planifié et temps net; ne pas confondre takt client et cadence machine. |
| Kaizen / CAPA | Pertes L99, cause racine, action et contre-mesures permanentes | Le coût/gain estimé doit être confirmé par le responsable; clôture NC bloquée sans contre-mesure liée. |
| Maintenance | Ordres de travail et historique correctif | OT inclut priorité, date, sécurité, travaux, arrêt/coût et preuve de remise en service; la clôture exige une revue humaine et des preuves. |

## 2. Fiabilité des équipements : prudence sur les indicateurs

La vue Fiabilité expose état déclaré, criticité, ordres ouverts, interventions correctives et signaux. Une règle locale transparente produit un **score heuristique de triage** pour aider à examiner des dossiers. Ce score n'est ni une probabilité de panne ni une recommandation automatique de maintenance.

Le système ne possède pas encore un compteur fiable d'heures de fonctionnement par actif : le **MTBF réel n'est donc pas calculé**. L'intervalle calendaire entre interventions, quand il existe, est seulement un proxy descriptif. Le MTTR n'est visible que si des durées d'arrêt ont été enregistrées. Aucun capteur, diagnostic de série temporelle ou seuil de remplacement n'est inféré par défaut.

La prochaine étape réaliste est de consolider identité machine, heures de marche, arrêts planifiés/non planifiés, code de défaillance, pièces consommées et vérification post-intervention. Les règles devront ensuite être étalonnées par les techniciens à partir de données locales et contrôlées sur un historique séparé avant une éventuelle automatisation.

## 3. Transformation du verre plat

Le flux à structurer est :

**Devis et commande → validation du type/épaisseur/format → approvisionnement et lot matière → plan de coupe → OF et gamme d'atelier → contrôle qualité → emballage/livraison → facture et encaissement.**

Les paramètres propres aux produits (float, feuilleté, trempé, IGU, façonné), lots, sens de fabrication, intercalaires, traitements, tolérances, équipements de protection et critères de libération doivent être formalisés dans des instructions validées par les responsables de l'entreprise. Le logiciel ne remplace pas un logiciel d'imbrication 2D certifié par l'atelier, les fiches techniques fournisseurs, la métrologie, les validations d'essais ou la traçabilité physique.

Déploiement progressif suggéré : 5S sur postes/racks et zones de chutes; VSM du délai commande-expédition; SMED sur changements de série; maintenance autonome/planifiée; analyse des causes de casse et retouches; règles FIFO adaptées à chaque matière; boucle CAPA vérifiée avant clôture.

## 4. Industrie 5.0 et développement des personnes

Le produit vise un pilotage centré sur l'humain, la résilience du flux et la réduction des impacts, sans scorer des personnes comme des actifs. La matrice de compétences est une saisie de supervision et ne mesure ni productivité individuelle ni aptitude médicale. Les besoins de formation sont des indications à traiter avec l'opérateur et le responsable habilité. Les événements HSE sont consignés sans champs médicaux nominatifs; ils ne remplacent pas les procédures d'urgence, les déclarations requises ni une analyse HSE qualifiée.

Le volet durabilité agrège énergie saisie et surface produite. Le facteur d'émission électricité par défaut est seulement indicatif et configurable; il doit être remplacé par un facteur documenté pour le périmètre, la période et la source énergétique considérés. Les résultats ne constituent pas un bilan carbone vérifié ni une déclaration environnementale.

## 5. Gouvernance et adoption

Pour chaque KPI et règle, faire approuver une fiche locale : propriétaire, définition, périmètre, unité, source, fréquence, cible, seuils, exclusions, date de révision et réaction. Ne pas convertir automatiquement une donnée absente en zéro ou en « conforme ». Tester les règles avec des historiques vérifiés et des cas limites.

Cadence recommandée à adapter à l'entreprise : revue courte de poste; revue hebdomadaire capacité/commande/approvisionnement; revue mensuelle direction avec finance, qualité, HSE, équipement, énergie et actions échues. Les seuils d'alerte doivent être expliqués, calibrés et approuvés localement.

## 6. Référentiels et limites

Les liens vers les projets open source sont des inspirations techniques et conceptuelles, pas des références de conformité à eux seuls. Vérifier la version officielle et le texte applicable de chaque référentiel avant de faire une déclaration d'audit. Les obligations algériennes comptables, fiscales, sociales, HSE, de protection des données et de sécurité des produits doivent être validées par les professionnels compétents en Algérie. ISSINDUST-SPI ne certifie pas la conformité à ISO 9001:2026 ni à une réglementation locale.
