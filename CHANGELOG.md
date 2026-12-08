# CHANGELOG — ISSINDUST-SPI

Format : Keep a Changelog (conventions usuelles). Versionnement sémantique.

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
- **Corrigé** : suppression d'une **facture déjà comptabilisée** autorisée (écritures orphelines) → **409** — utiliser le statut ANNULÉE (traçabilité ISO 9001 §8.7).
- **Corrigé** : suppression d'une **contre-mesure rattachée à une NC close** autorisée (perte de preuve) → **409**.
- **Durci** : export CSV — neutralisation de l'injection de formules (cellules commençant par `=`, `+`, `@`, tab ; OWASP CSV Injection).

### Limites documentées (acceptées, non bloquantes)
- `GET /api/{modèle}?limit=-1` renvoie toute la table (SQLite : LIMIT négatif = pas de borne) — usage local mono-poste, non exposé réseau.
- `offset` négatif traité comme 0 par SQLite ; `limit=0` renvoie une page vide avec le total exact.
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
