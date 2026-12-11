# CHANGELOG — ISSINDUST-SPI

Format : Keep a Changelog (conventions usuelles). Versionnement sémantique.

## [10.2.0] — HABILITATION (matrice RBAC par rôle)

### Ajouté — habilitation automatique des nouveaux utilisateurs
- **Matrice d'habilitation par rôle** (`app/roles.py`) : chaque rôle possède un profil
  d'accès par module (TOTALE / LECTURE SEULE / REFUSÉE), appliqué automatiquement à la
  **création** d'un utilisateur, au **changement de rôle**, et sur demande via le nouveau
  bouton **🏅 Habilitations** de la liste Utilisateurs (Administration).
  - ADMIN : tous les modules, sans exception.
  - DIRECTION : Direction Générale, Finance, Gouvernance, Industrie 5.0 (totales) ;
    Administration (refusée) ; le reste en lecture seule.
  - ACHATS : Approvisionnements (totale), GDS (lecture), reste refusé.
  - COMMERCIAL : Service Commercial (totale), Approvisionnements + GDS (lecture), reste refusé.
  - MAGASINIER : GDS (totale), Approvisionnements (lecture), reste refusé.
  - PRODUCTION : Opérations Méthodes Production (totale), Gestion d'Actifs + GDS + MQHSE (lecture), reste refusé.
  - MAINTENANCE *(nouveau rôle)* : Gestion d'Actifs + Industrie 5.0 (totales), Production + GDS + MQHSE (lecture), reste refusé.
  - MQHSE *(nouveau rôle)* : Service MQHSE + Industrie 5.0 (totales), Production + Actifs + GDS (lecture), reste refusé.
- Nouveaux endpoints : `GET /api/admin/role-profiles` (matrice lisible) et
  `POST /api/admin/role-profile/{username}` (réapplication du profil — répare les comptes
  créés avant v10.2.0 dont l'accès était refusé partout). L'ADMIN peut toujours affiner
  les permissions d'un compte via l'endpoint de permissions existant.
- Suppression d'un utilisateur : ses permissions et sessions sont purgées (transaction).

### Corrigé
- **PATCH d'un utilisateur échouait en 500 depuis l'origine** : la table `utilisateurs`
  n'a pas de colonne `updated_at` (DDL historique) et la route générique l'incluait
  systématiquement dans le `UPDATE`. Le SET s'adapte désormais à la table réelle.

### Tests
- Nouvelle suite `tests/test_v102_profils.py` (10 tests) : périmètre exact des 8 rôles,
  refus effectifs, changement de rôle, réparation d'un compte ancien format, purge à la
  suppression. **76 tests** au total (5 suites).

## [10.1.1] — BLINDAGE (correctif interface)

### Corrigé — création/modification via les formulaires de l'interface
- **Tous les formulaires** (Nouveau/Modifier) envoyaient un corps de requête réduit au seul
  mot de passe : le code testait la présence d'un champ avec l'opérateur JavaScript `in`
  (`"username" in fd`), qui ne fonctionne pas sur un `FormData` (il faut `fd.has(k)`).
  Symptôme visible : « Champs obligatoires manquants: username » à la création d'un utilisateur
  alors que tous les champs étaient remplis. Corrigé partout (`fd.has`), cache-busting 10.1.1.

## [10.1.0] — BLINDAGE (correctifs issus d'un audit externe de sécurité et d'intégrité)

> Un audit indépendant de la v10.0.0 a identifié 5 défauts prioritaires (P1) et plusieurs
> points secondaires. Cette version les corrige et ajoute une suite de non-régression dédiée.

### Corrigé — contrôle d'accès (audit P1-1)
- `POST /api/mes/telemetry` : une **session utilisateur** ne contourne plus ni le changement de
  mot de passe initial obligatoire (403), ni les permissions de module — `can_create` sur le
  module équipements exigée (l'ADMIN passe toujours). La clé API terrain reste limitée à cette
  seule ingestion.

### Corrigé — immutabilité imposée serveur (audit P1-2)
- La règle `no_edit` du registre est désormais **bloquante côté API** (403) : `mouvements_stock`,
  `telemetry_readings` et tout modèle marqué non modifiable ne peuvent plus être réécrits via PATCH.
  Correction d'un mouvement = écriture inverse, jamais réécriture de l'historique.

### Corrigé — documents commerciaux validés (audit P1-3)
- Les lignes d'un **bon de livraison LIVRÉE**, d'un **bon de réception validé** (CONFORME /
  CONFORME AVEC ÉCARTS) et d'une **facture ANNULÉE** sont **figées** (409). Les effets de stock
  correspondants ne peuvent plus être désynchronisés par une réécriture silencieuse des lignes.

### Corrigé — intégrité référentielle (audit P1-4)
- La suppression d'une fiche référencée par une autre est **refusée (409)** : le garde générique
  parcourt les 44 modèles du registre (champs `ref_model`) — un client lié à une facture ou une
  opportunité ne peut plus être supprimé ; on le désactive.

### Corrigé — atomicité des effets métier (audit P1-5)
- Nouveau contexte `db.transaction()` (BEGIN IMMEDIATE, ré-entrant, verrou conservé) ; `execute()`
  et `log()` n'commitent plus à l'intérieur. **Création, modification, suppression et télémétrie**
  regroupent désormais écriture + effets (stock, journal 411/44571/70x, mouvements BR/BL, OEE,
  Andon) + audit chaîné en **une transaction tout-ou-rien**.
- **Index UNIQUE** sur `mouvements_stock.reference` (hors vide) — garantit l'idempotence des
  écritures BR/BL au niveau de la base elle-même.

### Corrigé — télémétrie & indicateurs
- **Horodatages avec fuseau** (ex. `+01:00`) convertis en heure locale du serveur avant stockage —
  le classement chronologique n'est plus décalé.
- **États MARCHE ouverts** (sans date_fin) comptent désormais dans les heures cumulées de la
  maintenance prévisionnelle déterministe.
- **Couverture de stock par unité homogène** : l'indicateur global `couverture_jours` (qui
  additionnait m², kg et pièces) est remplacé par `couverture_par_unite` + note explicite.

### Sécurité
- Comparaison de la clé API terrain en **temps constant** (`secrets.compare_digest`).
- **Échec ferme** : une empreinte de mot de passe sans séparateur PBKDF2 n'est plus acceptée
  comme mot de passe en clair.
- Collecteur : clé API résolue `--api-key` > variable d'environnement `ISSINDUST_TERRAIN_KEY` >
  **saisie masquée** (getpass) — elle ne finit plus obligatoirement dans l'historique du shell.
- `SECURITY.md` : procédure de copie manuelle corrigée (serveur arrêté, risque WAL documenté,
  manifeste renommé honnêtement « hachage de vérification »).

### Documentation
- README : **44 modèles** (pas 34), **quatre suites / 66 tests** (pas 24), avertissement
  « données de démonstration = exemples et hypothèses », manifeste ≠ signature.
- `MISE_A_JOUR.md` réaligné sur la version publiée.
- Vérification de la mention **ISO 9001:2026** auprès de la source officielle : l'édition 2026
  (6ᵉ) est bien **publiée le 16/09/2026** (iso.org, transition jusqu'au 30/09/2029) — la mention
  du pied de page est correcte et conservée.

### Limitations connues (déclarées, non masquées)
- Le collecteur ne lit pas encore les automates directement (pymodbus / OPC UA documentés pour
  le branchement réel) ; les métriques et unités restent des chaînes libres — un dictionnaire
  contrôlé des métriques est recommandé avant le branchement physique.
- La collecte distante (autre poste que 127.0.0.1) nécessiterait HTTPS — non configuré.

### Tests
- Nouvelle suite `tests/test_v101_blindage.py` : **14 tests** reproduisant chaque constat d'audit
  (403 sans permission, 403 `must_change_pwd`, 403 sur registres immuables, 409 lignes figées BL/BR,
  409 suppression référencée, conversion fuseau, MARCHE ouvert compté, couverture par unité,
  échec ferme mot de passe clair).
- **66/66 PASS** (14 + 13 + 26 + 13) en un seul processus ; smoke serveur réel OK.

## [10.0.0] — PONT (couche terrain : télémétrie machines, Andon automatique, maintenance prévisionnelle déterministe)

> Réponse concrète à la proposition d'architecture MES multi-langages : rester
> sur la stack Python/FastAPI/SQLite (adaptée au matériel et à Linux Mint) et
> livrer la **couche terrain Python** — le pont entre les machines et le pilotage.
> Analyse complète et cartographie des 24 dépôts fournis : [docs/ARCHITECTURE_EVOLUTION.md](docs/ARCHITECTURE_EVOLUTION.md).

### Ajouté — télémétrie & couche terrain (3 nouveaux modèles, module Service Gestion d'Actifs)
- **États machines** (`machine_statuses`, série MST) : timeline MARCHE / ARRÊT / RÉGLAGE / MAINTENANCE /
  PANNE / ATTENTE_MP par équipement, avec **durée calculée automatiquement** à l'enregistrement
  (pattern `free-mes` `dv_machinery_status` / `pro_hours_reporting`).
- **Relevés télémétrie** (`telemetry_readings`, série TEL, non éditables, suppression interdite 409) :
  équipement, métrique, valeur (nombre fini validé), unité, source COLLECTEUR/SAISIE/SIMULATION,
  horodatage ISO normalisé.
- **Seuils de surveillance** (`telemetry_thresholds`, série SEU) : plage min/max par (équipement, métrique),
  niveau JAUNE/ORANGE/ROUGE, activation booléenne.
- `equipements.heures_entre_maintenance` : seuil de maintenance prévisionnelle (migration automatique).

### Ajouté — API pont terrain
- `POST /api/mes/telemetry` : ingestion par **lots ≤ 1000 relevés**, authentification **session OU clé API**
  (en-tête `X-API-Key` ou `Authorization: Bearer`) — pensée pour un collecteur headless sans session.
  Validation stricte : équipement existant (400), valeur finie, horodatage ISO. **Dépassement de seuil →
  signal Andon automatique** `[PONT] …`, **idempotent par préfixe (équipement · métrique)** : une seule
  alerte ouverte tant qu'elle n'est pas résolue, même si chaque relevé a une valeur différente.
- `POST /api/admin/terrain-key` (rôle ADMIN) : génère une clé API collecteur (`secrets.token_urlsafe`),
  stockée **uniquement en SHA-256** (`terrain_api_key_hash`), affichée une seule fois.
- `GET /api/mes/predictive` : **maintenance prévisionnelle DÉTERMINISTE** — heures de marche cumulées
  (timeline d'états) depuis la dernière clôture vs seuil déclaré, triées par dépassement %. L'API
  documente honnêtement sa règle : *« Ce n'est ni un MTBF ni une prédiction statistique. »*
- `GET /api/mes/terrain` : tableau de bord du pont — relevés 24 h, seuils, alertes Andon ouvertes,
  derniers états par machine, derniers relevés, maintenances dues.

### Ajouté — collecteur terrain
- **`tools/collecteur_terrain.py`** : CLI autonome (`--demo EQP-… --api-key CLE` ou `--csv fichier
  --api-key CLE`), lots de 200, en-tête `X-API-Key`. La docstring documente le branchement réel aux
  automates via **pymodbus** (Modbus) et **opcua/opcua-asyncio** (OPC UA).

### Ajouté — frontend
- Vue **« Pont terrain (machines) »** sous Service Gestion d'Actifs : KPI (relevés 24 h, seuils, alertes,
  maintenances dues), tables états machines / alertes Andon / maintenance prévisionnelle (dépassement %) /
  derniers relevés, génération de clé API collecteur (ADMIN, affichage one-time).

### Performance — SQLite
- **14 index de performance** ciblés : mouvements de stock (article, date, référence), audit chaîné
  (ts, entité), sessions (expiration), journal, factures (statut), Andon (statut), OEE (atelier+date),
  télémétrie (équipement+horodatage, métrique+horodatage), états machines (équipement), seuils
  (équipement+métrique).
- `PRAGMA optimize` après création des tables.

### Corrigé
- Idempotence Andon : la détection d'alerte ouverte se fait par **préfixe** `[PONT] {équipement} · {métrique}`
  et non par égalité de motif — le motif détaillé contient la valeur du relevé, qui change à chaque mesure,
  ce qui créait un doublon à chaque dépassement.
- Binding SQLite à 1 paramètre dans le hook d'Andon (`(c["equipement_id"],)` — la chaîne nue était
  interprétée comme une suite de bindings).
- Isolation des suites de tests : chaque suite crée sa propre base fraîche dans `setUpClass`
  (les trois suites s'exécutent désormais **en un seul processus**, 52 tests).

### Tests
- `tests/test_v100_pont.py` : **13 tests** (identité, registre, ingestion par clé API, refus sans auth,
  payloads invalides 400, seuil→Andon idempotent, durée d'état automatique + énumère strict,
  maintenance prévisionnelle, vue terrain, garde suppression, clé non stockée en clair).
- **52/52 PASS** (13 PONT + 26 ultra-opérationnels + 13 documents) en un seul processus ;
  smoke serveur réel 11/11.

## [9.5.0] — TAKT (renommage des services, documents commerciaux, pipeline & GDS)

### Renommage des modules (7)
- Command Center → **Direction Générale** (correction grammaticale : « Générale » au féminin, conformément à « direction générale »).
- Ventes → **Service Commercial** ; Achats → **Service Approvisionnements** ; Stocks → **Service GDS** (Gestion Des Stocks) ;
  Production Verre → **Service Opérations Méthodes Production** ; Équipements → **Service Gestion d'Actifs** ;
  Qualité et HSE → **Service MQHSE** (Management Qualité Hygiène Sécurité Environnement).

### Ajouté — documents commerciaux (6 nouveaux modèles, séries BR/BL/PF/BV/OPP/DA)
- **Bon de réception** (`bons_reception`, achats) : lignes avec quantités commandée/reçue/acceptée/refusée + motif d'écart
  (pattern `Faneva01/gestion_achats` : Reception/LigneReception — conception propre, aucun code copié).
  Statut CONFORME / CONFORME AVEC ÉCARTS → **entrée de stock des quantités ACCEPTÉES**, idempotente
  (1 mouvement par ligne, référence `BR:{bon}:{ligne}`).
- **Bon de livraison** (`bons_livraison`, ventes) : statut LIVRÉE → **sortie de stock des quantités livrées**, idempotente
  (`BL:{bon}:{ligne}`), avec **garde anti-stock négatif (409)** à la validation.
- **Bon de versement** (`bons_versement`, finance) : à l'état VERSÉ/COMPTABILISÉ, **recalcul intégral et idempotent**
  du `montant_paye` de la facture (BV + paiements), bascule PAYÉE / PARTIELLEMENT_PAYÉE, redescend si un versement
  est supprimé, ne touche jamais une facture ANNULÉE.
- **Facture pro-format** (`factures_proforma`, ventes) : lignes tarifées standard + totaux HT/TVA/TTC automatiques.
- **Facture** (existante) : **impression professionnelle** ajoutée (voir ci-dessous).
- **Opportunités** (`opportunites`, ventes) : pipeline avec probabilité bornée 0-100 % (garde 400),
  étapes PROSPECT→PERDU (pattern `Mahith0534/Prospect_Pulse` : priorisation par propension).
- **Demandes d'achat** (`demandes_achat`, achats) : DA dématérialisées, urgence NORMALE/HAUTE/CRITIQUE, énumères stricts.

### Ajouté — pilotage
- `GET /api/ventes/pipeline` : nb, montant total et **montant pondéré** (Σ montant × probabilité/100), ventilation par étape.
- `GET /api/stocks/indicateurs` : valeur du stock, articles sous minimum (liste), sorties en valeur sur fenêtre
  bornée 1..3650 j, rotation annualisée, couverture moyenne en jours.
- Vues frontend **« Pipeline commercial »** (Service Commercial) et **« Indicateurs GDS »** (Service GDS),
  avec entrées de navigation et palette Ctrl+K.

### Ajouté — impression des documents
- Bouton 🖨 sur les 7 modèles documentaires (devis, commandes, factures, factures pro-format, bons réception,
  bons livraison, bons versement) : document imprimable A4 avec logo, fiche entreprise (NIF/NIS/NRC/AI/RIB depuis
  `Config.ENTREPRISE` exposée par `/api/me`), parties, lignes, totaux, zones de signature, pied **ISO 9001:2026**.
- CSS `@media print` dédié (seul le document s'imprime) + zone `#print-area`.

### Technique
- `set_lines` étendu : lignes **non tarifées** (`cols`/`num` déclarés dans le registre) avec validation
  (numériques finis ≥ 0, article existant, remplacement transactionnel). Ancien chemin devis/commandes/factures inchangé.
- `/api/me` expose désormais `entreprise` (impression + affichage).
- Version pinnée du test expert rendue dynamique (`Config.VERSION`).

### Sources des patterns (honnêteté)
- Patterns réellement exploités : `Faneva01/gestion_achats` (cycle réception), `MouadHallaffou/SupplyChainXApplication`
  (livraison), `Mahith0534/Prospect_Pulse` (pipeline pondéré), `Dami-4-21/bthere-sales-intelligence` (orientations).
- Dépôts explorés sans schéma transposable exploitable : gpt4all, leo, claude-skills, GestionPharmacie,
  gestion-achat (mkyanis2021-web), TEAM-462 (config Laravel), awesome-supply-chain (annuaire de liens).

### Vérification
- `tests/test_v950_documents.py` : 13/13 PASS (BR entrée stock + idempotence, BL sortie + garde 409, BV recalcul
  et descente, PF totaux, pipeline pondéré, DA, indicateurs GDS, renommage).
- Suite experte `tests/test_ultra_operational.py` : 26/26 PASS. Smoke serveur réel : 10/10 PASS.

## [9.4.0] — TAKT (maintenance orientée preuves et audit des inspirations)

### Ajouté / amélioré
- Nouveau modèle `maintenance_work_orders` avec actif, signal Andon lié, type, priorité, ouverture/échéance, sécurité intervention, cause, travaux, pièces, coût/arrêt, date et preuve de remise en service.
- `/api/mes/asset-operations` et écran « Fiabilité & ordres maintenance » : parc, backlog, alertes traçables et signalement des retards vers la revue SQCDP. Les règles sont déterministes; aucune panne n'est prédite.
- Garde-fous : un OT terminé exige travaux, revue sécurité (ou justification sans objet), date, critère et preuve de vérification; un OT terminé ne peut pas être rouvert ni supprimé.
- La moyenne OEE globale est pondérée par le nombre de relevés. Le repère 85 % est explicitement indicatif et ne colore plus les performances comme une conformité.
- Le vrai MTBF est « n/d » sans heures d'exploitation; l'intervalle calendaire des correctifs n'est nommé que comme proxy. Étiquette qualité générique, pas de certification ISO implicite.
- `ISSINDUST_DATA_DIR` peut rediriger la base locale pour une recette isolée; sans variable, le chemin `~/ISSINDUST_DATA` est inchangé. Permet de tester une copie avant bascule.
- `docs/ANALYSE_REPOS_INTEGRATION.md` documente les 25 dépôts fournis, pertinence, licences détectées, risques et feuille de route. Aucun code externe copié; certaines licences restent à vérifier.

### Vérification
- 24/24 scénarios de tests PASS; tests couvrant le parcours OT, alerte machine en panne, retard, clôture exigeant la preuve, intégrité de l'ordre, agrégation OEE pondérée et isolation par répertoire de données.

## [9.3.0] — TAKT (pilotage stratégique et management quotidien)

### Ajouté
- Registre `strategic_objectives` pour objectifs Hoshin/OKR avec axe, KPI, départ/cible/actuel, responsable, échéance, cadence et preuve de source.
- Registre d'événements `safety_events` sans champs médicaux nominatifs; la revue quotidienne signale les événements HSE ouverts et les classe P1 pour gravité grave/critique, en exigeant une vérification humaine sur site.
- Intégration dans la revue quotidienne des pertes Kaizen/L99 avec coût estimatif positif à confirmer par le responsable.
- `/api/management/scorecard` : scorecard équilibrée Finance / Flux industriel / Qualité / Humain / Durabilité. Formules, sources, lacunes et statut de mesure sont retournés; les cibles d'entreprise ne sont pas inventées.
- `/api/management/daily` : file d'actions quotidienne SQCDP fondée sur Andon, NC, OF en retard, ruptures de stock et risques élevés; priorités P1–P3, action suivante et lien vers l'enregistrement source.
- Vues SPA « Revue quotidienne SQCDP » et « Scorecard stratégique », accessibles depuis la navigation et la palette de commandes.
- Guide métier `docs/STRATEGIE_OPERATOIRE.md`: cadence direction/atelier, déploiement par phases, limites de mesure et chaîne de valeur verre.

### Vérification
- 21/21 scénarios de la suite d'intégration PASS; nouvelles vues et endpoints couverts.
- Les tableaux de bord distinguent explicitement cible indicative, donnée manquante, valeur saisie par responsable et mesure calculée; aucune certification ISO ou décision automatisée n'est revendiquée.

## [9.2.0] — TAKT (modernisation interface & flux de travail)

### Ajouté / amélioré
- Interface adaptée aux mobiles : menu latéral tiroir avec fermeture au toucher, navigation au clavier, panneau de commandes et modales ajustées aux petits écrans.
- Pagination réelle de 50 enregistrements par page avec recherche conservée par modèle; les bornes API déjà durcies sont respectées.
- Accessibilité de base renforcée : focus visible, `aria-live`/état de chargement, support de la préférence « réduire les animations ».
- Les fenêtres de formulaires avec lignes peuvent utiliser le format large sur écran de bureau.
- Guide `docs/MISE_A_JOUR.md` : sauvegarde, mise à jour, vérification et retour arrière sans écraser les données locales.

### Vérification
- 20/20 scénarios `unittest` PASS après modernisation; compilation Python, `node --check` et `git diff --check` PASS.

## [9.1.1] — TAKT (correctifs issus de la campagne ultra-opérationnelle)

### Corrigé
- **Intégrité qualité** : création directe d'une NC `NON_CONFORME` déjà `CLOS` bloquée tant qu'aucune contre-mesure liée n'existe.
- **Données référentielles** : validation serveur des listes déroulantes, booléens, dates strictement `AAAA-MM-JJ` et références vers des enregistrements existants.
- **CRUD** : PATCH/DELETE d'un identifiant inexistant renvoie `404`; les lignes de document orphelines sont refusées.
- **Stocks** : quantités négatives et sorties dépassant le disponible refusées; suppression d'un mouvement comptabilisé bloquée, correction par mouvement inverse.
- **Calculs** : patch de risque conserve les facteurs existants; cash-flow applique effectivement le décalage d'encaissement; paramètres non finis rejetés pour calculs financiers/MES/carbone.
- **Comptabilité** : total TTC contrôlé (`HT + TVA`), émission sans montants/lignes refusée, lignes modifiées d'une facture émise resynchronisées et remplacées atomiquement. Une facture comptabilisée ne peut plus retourner en brouillon; son annulation crée une contrepassation équilibrée et sa réactivation est refusée.
- **Sécurité/exports** : session SameSite=Strict; neutralisation CSV également pour formules précédées d'espaces; pagination bornée (1–1000).
- **Interface** : navigation Industrie 5.0 rétablie; actions Andon/suppression de ligne compatibles CSP (plus d'attributs onclick inline).
- **Sauvegardes** : calcul SHA-256 en flux, évitant de charger toute la base en mémoire et fermant correctement le fichier.

### Vérification
- Nouvelle campagne `tests/test_ultra_operational.py`: 20 scénarios d'intégration/calcul/limites/sécurité/performance, tous PASS dans le sandbox; test Monte Carlo exécuté à la borne de 500 000 itérations.
- Validation syntaxique Python et JavaScript, `git diff --check` : PASS.

## [9.1.0] — TAKT (durcissement : campagne de tests limites « ultra-opérationnels »)

Campagne : 88 tests de stress/limites (calculs, CRUD/API, sécurité, intégration, performance) + 64 tests de non-régression — 152/152 PASS après corrections.

### Corrigé (bugs trouvés par les tests limites)
- **Corrigé** : `/api/compute/cutting` renvoyait **HTTP 500** (et cassait la connexion keep-alive) sur feuille 0/négative, pièce à dimension négative ou non numérique, ou payload vide → **400** avec message métier.
- **Corrigé** : `/api/compute/batna` → 500 sur valeurs `null` ou hors échelle → **400** (échelle 0-5 vérifiée par critère).
- **Corrigé** : `/api/finance/tornado` → 500 sur `taux_marge_pct`/`charges_fixes` à `null` → valeurs par défaut assumées (25 % / 720 000 DA).
- **Corrigé** : `/api/mes/oee` et `/api/i5/carbon` acceptaient `jours=-1`/`jours=100000` (fenêtre absurde ou erreur SQL) → **400** si hors 1..3650.
- **Corrigé** : création d'entités avec valeur numérique `"nan"`/`"1e400"` (NaN/infini stockés en base, JSON invalide) → **400** (`isfinite`).
- **Corrigé** : création d'entités avec valeur numérique non numérique (`"abc"` dans un champ nombre) → 500 → **400**.
- **Corrigé** : date invalide (`"date-invalide"`) acceptée à la création → 500 silencieux plus tard sur `/api/mes/assets` → **400** à la saisie + dates legacy ignorées dans le calcul MTBF/MTTR.
- **Corrigé** : **ID dupliqué** à la création → 500 (IntegrityError) → **409** « Identifiant déjà existant ».
- **Corrigé** : création d'utilisateur avec un **rôle arbitraire** (« SUPERHACKER ») acceptée → **400** (rôles admis : ADMIN, DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION).
- **Corrigé** : relevé OEE **incohérent accepté silencieusement** (arrêts > temps ouvert, pièces négatives) avec OEE NULL faussant les moyennes d'atelier → **400** à la création ET à la modification (`_oee_garde`).
- **Corrigé** : champ requis numérique à **0 rejeté à tort** (« pièces_bonnes=0 » = 100 % rebut était refusé) → 0 est désormais une valeur valide.
- **Corrigé** : relevé d'énergie **négatif** accepté (faussait l'intensité carbone, plantait `/api/i5/carbon` en 500) → **400** à la saisie + bornage défensif côté lecture.
- **Corrigé** : lignes de documents — quantité/prix négatifs, remise 150 % (totaux négatifs), TVA hors 0-1, quantité non numérique étaient acceptés (ou 500) → **400** strict avant toute écriture.
- **Corrigé** : `iterations` Monte Carlo non bornées (risque mémoire sur HP 340 G1) → **400** si hors 100..500 000.
- **Corrigé** : suppression d'une **facture déjà comptabilisée** autorisée (écritures orphelines) → **409** — utiliser le statut ANNULÉE pour préserver l'intégrité du journal.
- **Corrigé** : suppression d'une **contre-mesure rattachée à une NC close** autorisée (perte de preuve) → **409**.
- **Durci** : export CSV — neutralisation de l'injection de formules (cellules commençant par `=`, `+`, `@`, tab ; OWASP CSV Injection).

### Limites documentées (acceptées, non bloquantes)
- **Corrigé en 9.1.1** : `GET /api/{modèle}?limit=-1` pouvait renvoyer toute la table (SQLite : LIMIT négatif = pas de borne); la limite est maintenant 1..1000 et l'offset doit être positif ou nul.
- `float('nan')` dans un champ **texte** est stocké littéralement (ce n'est pas un champ numérique).
- Prix d'article négatifs acceptés à la saisie (cas d'usage avoir/ajustement) — surveiller la valorisation ABC.

## [9.0.0] — TAKT (MES lean + Industrie 5.0)

### MES Lean Manufacturing (patterns : industry4.0-mes, carbon, Andon)
- **Ajout** : relevés `oee_logs` avec **calcul automatique OEE/TRS** (Dispo × Perf × Qual) à l'enregistrement — aucune saisie manuelle du résultat.
- **Ajout** : **Board Andon** — signaux VERT/JAUNE/ORANGE/ROUGE par atelier, résolution horodatée, délai moyen de résolution, alerte rouge dans le Command Center.
- **Ajout** : `countermeasures` (5 pourquoi, types POKA_YOKE/STANDARD/FORMATION/MATERIEL) — **règle serveur bloquante : une NC NON_CONFORME ne peut pas être close sans contre-mesure enregistrée** (pattern « pas de terminé sans preuve »).
- **Ajout** : cycle de vie NC (OUVERT/EN_ANALYSE/CORRIGE/CLOS) + migration automatique des bases v8.
- **Ajout** : Pareto des arrêts par motif (PANNE, SMED_CHANGEMENT_SERIE, MANQUE_MP…) et tendance OEE journalière.
- **Ajout** : moteur `MoteurTakt` (takt = temps disponible / demande).
- **Ajout** : valeurs par défaut du registre appliquées côté serveur à la création (élimine les statuts NULL via API).

### Industrie 5.0 (human-centric, résilient, durable)
- **Ajout** : `skills_matrix` — évaluation opérateurs 0–4 par compétence verre (découpe, façonnage, feuilletage, trempe, IGU…), taux de polyvalence, besoins formation.
- **Ajout** : `energy_readings` + moteur `MoteurCarbone` — CO₂ par atelier, intensité kgCO₂e/m², **facteur réseau paramétrable** (défaut 0,5 = ordre de grandeur à faire valider, Base Carbone ADEME).
- **Ajout** : `/api/mes/assets` — santé des équipements : MTBF, MTTR, score, recommandation (pattern IBM/AssetOpsBench).
- **Ajout** (frontend) : 4 nouvelles vues (Andon, OEE/TRS avec jauge et ligne de cible 85 %, Carbone & énergie, Compétences) + 2 KPI Command Center (OEE moyen 30 j, Andon rouge).

### Corrections
- `/mes/assets` : lecture `designation`/`etat` (champs réels du registre équipements).
- Board Andon et compteurs : tolérants aux statuts NULL hérités (COALESCE).

### Tests
- **39 vérifications** PASS (régression v8 sécurité/finance + OEE math exact, garde NC→contre-mesure, MTBF/MTTR, carbone, compétences, takt, falsification audit).

## [8.0.0] — SENTINEL

### Sécurité (patterns étudiés : strix, shannon, Anthropic-Cybersecurity-Skills, the-book-of-secret-knowledge, Awesome-Hacking)
- **Ajout** : verrouillage anti-bruteforce (5 échecs → 15 min), fenêtre glissante, message unique sans énumération de comptes (réponse 429).
- **Ajout** : blocage serveur de toute donnée tant que le mot de passe initial n'a pas été changé (`must_change_pwd` appliqué — corrige la lacune P1 identifiée lors de l'audit v7) ; le frontend ouvre automatiquement la fenêtre de changement.
- **Ajout** : politique de mot de passe centralisée (8 car. minimum, ≠ identifiant), appliquée au changement et à la création/modification d'utilisateurs.
- **Ajout** : en-têtes de sécurité HTTP — CSP (`script-src 'self'`), X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy, `Cache-Control: no-store` sur l'API.
- **Ajout** : **journal d'audit chaîné par hachage SHA-256** (chaque entrée scelle la précédente) + endpoint `GET /api/admin/audit-verify` + bouton « 🛡 Intégrité audit » — falsification détectée (testé).
- **Ajout** : cookie de session `SameSite=Strict`.
- **Ajout** : sauvegardes signées — manifeste SHA-256 `.sha256` écrit à chaque backup.
- **Correction** : écritures comptables créées avec montants à 0 DA lorsqu'une facture passait à « ÉMISE » en ne modifiant que le statut (les montants sont désormais relus depuis la base).

### Finance (arsenal de pilotage)
- **Ajout** : `GET /api/finance/kpis` — tableau de bord de gestion : CA facturé, taux de recouvrement, DSO, créances, dettes, BFR, valeur de stock, taux de service, taux de NC — **chaque indicateur expose sa formule** (traçabilité audit ISO).
- **Ajout** : `GET /api/finance/breakeven` — seuil de rentabilité (CA* = CF / TMSVC), marge de sécurité, position vs seuil.
- **Ajout** : `POST /api/finance/tornado` — analyse de sensibilité one-at-a-time (CA, prix, matières premières, charges fixes), facteurs classés par criticité.
- **Ajout** : moteurs `MoteurBreakeven`, `MoteurSensibilite`, `MoteurKPI` (testés unitairement via l'API).
- **Ajout** (frontend) : tableau de gestion avec cibles, carte seuil de rentabilité, **diagramme Tornado** SVG zéro-dépendance.

### Corrections mineures
- `tornado` avec `ca ≤ 0` explicite → erreur 400 (au lieu de retomber silencieusement sur le plan).
- Suppression d'un reliquat de code mort dans `main.py` (`STATIC_DIR`).

### Tests
- Suite d'intégration étendue : **36 vérifications** (sécurité, auth, verrouillage, chaîne d'audit falsifiée, totaux facture exacts, stock, moteurs, sauvegarde signée) — 36/36 PASS.

## [7.0.0] — NEXUS
- Refonte web locale complète (FastAPI + SQLite WAL + SPA vanilla hors-ligne), registre déclaratif 24 modèles,
  naming series `PREFIX-YYYY-####`, journal comptable simplifié (411/44571/70x), 10 moteurs métier,
  design Twenty-inspired (grille 4 px, thème clair/sombre), palette Ctrl+K, logo ISSINDUST intégré.
