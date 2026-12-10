# SECURITY.md — ISSINDUST-SPI v8.0 « SENTINEL »

**Portée** : application strictement locale (`127.0.0.1:8787`) — aucune donnée ne sort de la machine.
**Méthode** : chaque contrôle ci-dessous est **implémenté et testé** (suite d'intégration, 36 vérifications) —
conformément au principe « *no exploit, no report* » de Shannon : aucune affirmation de sécurité sans preuve.
**Référentiels** : NIST CSF 2.0 (fonctions GOUVERNER / IDENTIFIER / PROTÉGER / DÉTECTER / RÉPONDRE / RECONSTRUIRE),
structure de menace STRIDE, inspirés des dépôts de référence strix, shannon, Anthropic-Cybersecurity-Skills,
the-book-of-secret-knowledge, Awesome-Hacking (patterns uniquement — aucun code copié).

## 1. Modèle de menace (STRIDE) — actifs et mesures en place

| Menace (STRIDE) | Actif concerné | Mesure implémentée (v8) | Test |
|---|---|---|---|
| **S**poofing (usurpation) | Comptes, sessions | PBKDF2-HMAC-SHA256 260 000 itérations ; sessions à jeton aléatoire 256 bits, TTL 12 h, cookie HttpOnly SameSite=Strict ; verrouillage après 5 échecs / 15 min (anti-bruteforce) | A01–A08, L01–L02 |
| **T**ampering (falsification) | Journal d'audit | **Chaîne de hachage SHA-256** : chaque entrée scelle la précédente ; bouton « 🛡 Intégrité audit » ; toute modification/suppression historique est détectée | X01, X03 |
| **R**epudiation (négation) | Actions utilisateurs | Traçabilité de chaque CREATE/UPDATE/DELETE/EXPORT/LOGIN avec horodatage, utilisateur, entité | C01–C04 |
| **I**nformation disclosure | API, navigateur | En-têtes CSP (`script-src 'self'`), X-Frame-Options DENY, nosniff, Referrer-Policy no-referrer, `Cache-Control: no-store` sur l'API ; message de login unique (pas d'énumération de comptes) | S02–S06 |
| **D**enial of service | Login | Verrouillage de compte temporisé (15 min) ; serveur mono-utilisateur local | L01 |
| **E**levation of privilege | Modules | Permissions granulaires par module (voir/créer/modifier/supprimer), contrôle serveur sur **chaque** endpoint ; ADMIN uniquement pour l'administration | P01 + tests v7 |

## 2. Mapping NIST CSF 2.0 (fonctions → contrôles implémentés)

| Fonction | Catégorie | Implémentation dans ISSINDUST-SPI v8 |
|---|---|---|
| **GV** Gouverner | GV.PO Politique | Politique de mots de passe (8 car. min, ≠ identifiant) codée dans `Security.policy_error` |
| **ID** Identifier | ID.AM Inventaire | Registre déclaratif `MODELS` (24 modèles métier) ; journal d'audit exhaustif |
| **PR** Protéger | PR.AA Identité, PR.DS Données | PBKDF2, sessions TTL, permissions serveur, CSP, SameSite, sauvegardes **signées SHA-256** |
| **DE** Détecter | DE.CM Surveillance | Journal chaîné + vérification d'intégrité (`/api/admin/audit-verify`) |
| **RS** Répondre | RS.MI Atténuation | Verrouillage automatique des comptes attaqués ; restauration depuis sauvegarde signée |
| **RC** Reconstituer | RC.RP Exécution | Sauvegarde DB en un clic + manifeste `.sha256` vérifiable par `sha256sum -c` |

## 3. Durcissement opérationnel (runbook)

```bash
# 1. Vérifier l'intégrité du journal d'audit (Command Center → 🛡 Intégrité audit, ou :)
curl -s http://127.0.0.1:8787/api/admin/audit-verify   # (avec cookie de session admin)

# 2. Sauvegarder puis vérifier le manifeste de contrôle
#    NB (v10.1) : le .sha256 est un HACHAGE de vérification, pas une signature
#    cryptographique. La copie manuelle doit se faire serveur ARRÊTÉ (sinon le
#    fichier -wal contient des écritures non consolidées absentes de la copie).
pkill -f run_issindust ; sleep 2
cp ~/ISSINDUST_DATA/issindust_v7.db ~/ISSINDUST_DATA/backups/manual.db
cd ~/ISSINDUST_DATA/backups && sha256sum manual.db > manual.db.sha256 && sha256sum -c manual.db.sha256

# 3. Restaurer une sauvegarde (serveur arrêté)
pkill -f run_issindust ; cp ~/ISSINDUST_DATA/backups/backup_XXXX.db ~/ISSINDUST_DATA/issindust_v7.db

# 4. Contrôler qu'aucun process n'écoute en dehors de 127.0.0.1
ss -tlnp | grep 8787        # doit afficher 127.0.0.1:8787 uniquement
```

## 4. Limites honnêtes (à connaître)

- **Pas de TLS/HTTPS** : le serveur écoute sur `127.0.0.1` uniquement ; ne **jamais** le rendre accessible depuis le réseau (aucune sécurité réseau n'est implémentée).
- L'anti-bruteforce est **en mémoire** : il se réinitialise au redémarrage du serveur (acceptable en poste local mono-utilisateur).
- La chaîne d'audit protège contre la **falsification silencieuse** ; un attaquant ayant un accès physique complet à la machine peut tout altérer (la sécurité physique prime).
- Le mot de passe initial `admin/admin` est **impossible à contourner** : aucune donnée n'est accessible avant son changement (testé A03).
- Je ne peux pas confirmer la conformité à une certification externe (aucune audit certifié réalisé) ; les mappings NIST/ISO sont des **correspondances documentées**, pas une certification.
