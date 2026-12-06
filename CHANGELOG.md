# CHANGELOG — ISSINDUST-SPI

Format : Keep a Changelog (conventions usuelles). Versionnement sémantique.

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
