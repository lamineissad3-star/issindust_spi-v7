# Cadre de pilotage professionnel — ISSINDUST-SPI 9.4.0 TAKT

## 1. Positionnement et limites

ISSINDUST-SPI est un outil local de pilotage pour une entreprise algérienne de transformation de verre plat. Cette version met en œuvre une **discipline de gestion** inspirée de pratiques Lean, du pilotage équilibré et de l'Industrie 5.0. Elle ne constitue ni un ERP/MES certifié, ni une certification ISO, ni un avis comptable, fiscal, douanier ou juridique.

Les principes de gestion sont internationaux; les règles applicables à l'entreprise restent locales : DZD, TVA et justificatifs à valider par le comptable, les textes algériens et, le cas échéant, les organismes compétents. Les interfaces en français, repères opérationnels clairs et structure visuelle sobre rapprochent le produit de conventions professionnelles usuelles en France, Allemagne et États-Unis sans prétendre reproduire une norme officielle de design.

## 2. Architecture de pilotage

### Direction — scorecard équilibrée

La **Scorecard stratégique** rassemble cinq axes, avec les formules et sources affichées :

| Axe | Indicateur disponible | Source et réserve |
|---|---|---|
| Finance | CA facturé HT sur la fenêtre; encaissements saisis rapportés au TTC des factures de cette cohorte | Factures; aucune date de paiement distincte n'est disponible, donc le ratio est un indicateur enregistré par cohorte et non un DSO; rapprocher des comptes validés. |
| Flux industriel | OEE/TRS pondéré des relevés de la période | Relevés d'atelier; 85 % est une référence industrielle indicative, pas une cible universelle. |
| Qualité | Part de contrôles non conformes | Contrôles saisis; interpréter le résultat avec le plan d'échantillonnage et le volume produit. |
| Humain | Opérateurs cartographiés, besoins de formation déclarés | Matrice de compétences; la saisie et l'évaluation restent sous responsabilité de l'encadrement. |
| Durabilité | Intensité carbone énergétique par m² | Relevés énergie, production et facteur configurable; valider le facteur du réseau et l'unité gaz localement. |

La direction peut enregistrer des **objectifs Hoshin / OKR** dans Gouvernance → Objectifs stratégiques. Chaque objectif doit préciser un indicateur, une valeur de départ, une cible, un responsable, une échéance, une cadence et une référence de preuve. La valeur actuelle est une saisie responsable, non un flux capteur automatique; le tableau de bord l'indique explicitement.

### Encadrement atelier — revue quotidienne SQCDP

La **Revue quotidienne SQCDP** trie les éléments issus des enregistrements réellement présents : événements HSE ouverts, signaux Andon, NC ouvertes, OF en retard, articles au-dessous du mini, pertes Kaizen valorisées et risques élevés. Elle propose une priorité, une action suivante et un lien vers le dossier source. Un événement grave ou critique est classé P1 par règle explicite; ce classement ne remplace jamais l'arrêt/sécurisation du poste ni les procédures d'urgence locales. Ce sont des alertes de gestion, pas des diagnostics automatiques de sécurité machine.

Cadence opérationnelle recommandée :

1. **Début de poste (10–15 min)** : sécurité, Andon, plan du jour, personnel/compétences, matière disponible; nommer un pilote et une échéance pour chaque P1.
2. **Pendant le poste** : saisir les arrêts et les quantités bonnes/rebut au plus près de l'événement; escalader immédiatement les signaux rouges selon les procédures HSE locales.
3. **Fin de poste** : comparer réalisé/prévu, documenter cause principale, action contenante et propriétaire; ne pas clore une NC sans contre-mesure enregistrée.
4. **Hebdomadaire — S&OP léger** : rapprocher carnet de commandes, capacité atelier, stock matière, approvisionnements, trésorerie et engagements de livraison.
5. **Mensuel — direction** : revoir scorecard, prévision de trésorerie, risques, objectifs, compétences et actions échues; consigner décisions et preuves.

## 3. Chaîne de valeur verre plat

Ordre de pilotage recommandé :

**Demande et devis → validation technique et matière → commande client → plan de coupe / lot → ordre de fabrication → opérations d'atelier → contrôles qualité → préparation livraison → facture et encaissement.**

Pour chaque famille (float, feuilleté EVA, trempé, IGU, façonné), définir dans une instruction de travail validée : gamme réelle, paramètres machines, points de contrôle, critères d'acceptation, gestion des chutes et consignes de sécurité. Le logiciel fournit des enregistrements et calculateurs; il ne remplace pas les gammes validées, certificats fournisseurs, métrologie, marquage réglementaire ni traçabilité physique des étiquettes de lot.

Lean peut être déployé progressivement :

- **5S et management visuel** pour postes, racks, gabarits et zones de chutes;
- **VSM** pour mesurer le délai réel de la commande à l'expédition et identifier les goulots;
- **SMED** pour séparer préparation interne/externe des changements de série;
- **TPM** pour calendrier de maintenance, arrêts planifiés, MTBF/MTTR et pièces critiques;
- **Poka-Yoke / CAPA** pour supprimer les causes répétitives plutôt que traiter seulement le défaut;
- **FIFO et règles de rotation** pour lots, films EVA, produits chimiques et vitrages finis selon leurs contraintes réelles.

Ne renseigner une donnée comme « mesurée » que si une personne ou un système identifié peut en démontrer la source. En particulier, la surface seule ne valide pas un plan de coupe géométrique; le calculateur actuel estime le nombre de feuilles par surface et ne remplace pas un logiciel d'imbrication 2D ni les contraintes de sens, bordure et trait de coupe.

## 4. Gouvernance des KPI et objectifs

Pour chaque KPI, l'équipe doit compléter localement : définition, propriétaire, unité, source, fréquence, valeur de départ, seuils vert/ambre/rouge, méthode de vérification et réaction. Les objectifs financiers ne sont pas préremplis arbitrairement dans la scorecard. Les limites opérationnelles sont à calibrer par atelier, mix produit, équipe, saison, sécurité et capacité réelle.

Bonnes pratiques :

- calculer les ratios sur des périodes et dénominateurs définis; distinguer « zéro » de « non mesuré »;
- analyser les tendances et causes, pas seulement la moyenne globale;
- conserver l'historique des mesures et la preuve de clôture des actions;
- réconcilier factures, journal et encaissements avec la comptabilité officielle;
- revoir le facteur carbone avec la source énergétique réelle et une référence reconnue avant toute communication externe.

## 5. Déploiement en quatre phases

1. **Fiabiliser (semaines 1–2)** : comptes nominatifs, rôles, fiches clients/fournisseurs/articles, unités, stocks physiques d'ouverture, sauvegarde testée.
2. **Stabiliser le flux (semaines 3–6)** : références produits, lots, ordres, points CQ, saisie des rebuts/arrêts, nomenclature des motifs et responsables.
3. **Piloter (semaines 7–10)** : revue SQCDP, premiers objectifs mesurables, scorecard avec cibles approuvées, revue S&OP et plan d'approvisionnement.
4. **Améliorer durablement (continu)** : 5S/SMED/TPM sur le goulot, actions CAPA, formation polyvalence, mesure énergie et validation du bilan carbone.

Avant généralisation, tester sur un atelier pilote avec des données réelles vérifiées, comparer les résultats aux feuilles de production et à la comptabilité, former les opérateurs, et faire approuver chaque seuil par le responsable compétent. Garder la sauvegarde et la procédure de retour arrière du [guide de mise à jour](MISE_A_JOUR.md).
