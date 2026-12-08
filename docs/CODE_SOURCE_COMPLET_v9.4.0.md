# ISSINDUST-SPI 9.4.0 « TAKT » — code source complet et dossier de présentation

> **Instantané de présentation généré le 2026-12-08** depuis l’arbre de travail de la branche `arena/92936f19-issindust-spi-v7`. Cette version est préparée sur la branche active et n’est pas publiée sur `main`. Le contenu ci-dessous reproduit les fichiers textuels listés au moment de la génération; il ne remplace pas le dépôt ni le paquet source.
>
> **Statut qualité et conformité :** ce dossier décrit des fonctions logicielles et des aides au pilotage. Il ne constitue ni certificat, ni attestation de conformité ISO, juridique, fiscale ou comptable. Les références normatives et réglementaires doivent être vérifiées dans leurs sources officielles en vigueur.

## Présentation synthétique

ISSINDUST-SPI est une application locale de pilotage et de gestion, conçue pour les opérations d’une entreprise de transformation de verre plat. La version TAKT 9.4.0 associe une API Python/FastAPI, une base SQLite locale et une interface web JavaScript/CSS sans framework front-end. Elle regroupe des fonctions commerciales, achats, stocks, production, maintenance, qualité, finance, gouvernance et Industrie 5.0.

### Fonctions présentes dans cette version

- Pilotage quotidien SQCDP et scorecard, avec alertes qui renvoient aux enregistrements opérationnels concernés.
- Production : suivi OEE/TRS, signaux Andon et outils de calcul métier.
- Qualité et HSE : contrôles, non-conformités, actions et exigences de preuve prévues par les règles applicatives.
- Stocks et finance : mouvements de stock, documents et calculs/indicateurs de gestion; ces aides ne remplacent pas la validation comptable.
- Maintenance : équipements, ordres de travail, échéances et garde-fous de clôture documentée.
- Industrie 5.0 : matrice de compétences et parcours de formation; une action terminée demande une date, une preuve et un résultat d’évaluation humaine. Aucune promotion automatique de compétence.
- Export BI à la demande en CSV agrégé (`GET /api/analytics/operations.csv?jours=90`), filtré selon les habilitations de domaine, journalisé et sans noms d’opérateurs ni données clients. Pas de connecteur Power BI/cloud automatique.
- Sécurité applicative, rôles et habilitations par module, validation de données, journal d’audit, sauvegardes et tests automatisés.

### Limites d’interprétation

Les indicateurs reflètent les règles et données saisies dans l’application. Le contrat BI explicite le grain et les limites des mesures OEE, qualité, maintenance et finance. Avant toute décision externe, rapprocher les données avec les sources de référence de l’entreprise. La présence d’une fonction inspirée d’un référentiel n’implique pas une conformité certifiée.

### Arborescence des sources reproduites

```text
ISSINDUST-SPI-v9.4.0/
├── app/                  API, modèles métier, moteurs, sécurité, interface web
├── tests/                campagne de tests automatisés
├── docs/                 stratégie, recette, modèle BI, guides et analyse
├── requirements.txt      dépendances Python
└── run_issindust_spi.py  lanceur local
```

Le logo `app/static/logo_issindust.png` est un actif binaire et n’est pas reproduit sous forme de texte dans ce Markdown; il est inclus dans l’archive source associée.

## Code source — fichiers applicatifs et tests

### `.gitignore`

````text
__pycache__/
*.pyc
*.db
# Generated source bundles are delivered separately, not committed.
/release/
.DS_Store
````

### `requirements.txt`

````text
fastapi>=0.115
uvicorn>=0.30
numpy>=1.26
reportlab>=4.0
httpx>=0.27
````

### `run_issindust_spi.py`

````python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lanceur ISSINDUST-SPI v7.0 NEXUS."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import run

if __name__ == "__main__":
    raise SystemExit(run())
````

### `app/__init__.py`

````python
# -*- coding: utf-8 -*-
````

### `app/config.py`

````python
# -*- coding: utf-8 -*-
"""Configuration ISSINDUST-SPI v9.4.0 TAKT."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Paths:
    # Default stays backward compatible; the override enables safe side-by-side staging/tests.
    base: str = field(default_factory=lambda: os.path.abspath(os.path.expanduser(
        os.environ.get("ISSINDUST_DATA_DIR") or os.path.join("~", "ISSINDUST_DATA"))))

    @property
    def db_path(self) -> str:
        return os.path.join(self.base, "issindust_v7.db")

    @property
    def legacy_db_path(self) -> str:
        return os.path.join(self.base, "issindust_v652.db")

    @property
    def backup_dir(self) -> str:
        return os.path.join(self.base, "backups")

    @property
    def export_dir(self) -> str:
        return os.path.join(self.base, "exports")

    @property
    def log_file(self) -> str:
        return os.path.join(self.base, "app.log")


class Config:
    VERSION = "9.4.0"
    CODENAME = "TAKT"
    PATHS = Paths()
    HOST = "127.0.0.1"
    PORT = 8787

    ENTREPRISE = {
        "nom": "ISSINDUST",
        "activite": "Transformation de Verre Plat",
        "adresse": "Béjaïa, Algérie",
        "nif": "", "nis": "", "nrc": "", "ai": "", "rib": "",
        "telephone": "", "email": "",
    }

    TVA_NORMAL = 0.19
    TVA_REDUIT = 0.09
    DEVISE = "DZD"

    MODULES = [
        "dashboard", "ventes", "achats", "stocks", "production",
        "equipements", "finance", "gouvernance", "qms", "i5", "admin",
    ]

    ROLES = ["ADMIN", "DIRECTION", "ACHATS", "COMMERCIAL", "MAGASINIER", "PRODUCTION"]

    SESSION_TTL_HOURS = 12
    PBKDF2_ITERATIONS = 260_000

    # --- Sécurité v8 « SENTINEL » (durcissement) ---
    MIN_PASSWORD_LENGTH = 8
    LOGIN_MAX_FAILURES = 5          # verrouillage après N échecs
    LOGIN_LOCKOUT_MINUTES = 15      # durée de verrouillage du compte
    LOGIN_WINDOW_MINUTES = 15       # fenêtre glissante de comptage des échecs
````

### `app/security.py`

````python
# -*- coding: utf-8 -*-
"""Sécurité v8 SENTINEL : PBKDF2-HMAC-SHA256, sessions, anti-bruteforce, chaîne d'audit.

Patterns appliqués (sources vérifiées dans les README des dépôts de référence) :
- strix / shannon : aucune décision de sécurité sans preuve enregistrée ;
- Anthropic-Cybersecurity-Skills : défense en profondeur mappée NIST CSF 2.0 (PR.AA, DE.CM) ;
- the-book-of-secret-knowledge : durcissement opérationnel documenté (SECURITY.md).
"""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .config import Config


class Security:
    @staticmethod
    def hash_password(password: str) -> str:
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), Config.PBKDF2_ITERATIONS
        )
        return f"{salt}${digest.hex()}"

    @staticmethod
    def verify_password(password: str, stored_hash: str) -> bool:
        if not stored_hash:
            return False
        if "$" not in stored_hash:
            return secrets.compare_digest(password, stored_hash)
        salt, expected = stored_hash.split("$", 1)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), Config.PBKDF2_ITERATIONS
        ).hex()
        return secrets.compare_digest(digest, expected)

    @staticmethod
    def new_session_token() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def session_expiry() -> datetime:
        return datetime.now(timezone.utc) + timedelta(hours=Config.SESSION_TTL_HOURS)

    @staticmethod
    def policy_error(password: str, username: str = "") -> str | None:
        """Renvoie une erreur si le mot de passe viole la politique, sinon None."""
        if len(password) < Config.MIN_PASSWORD_LENGTH:
            return f"Mot de passe : {Config.MIN_PASSWORD_LENGTH} caractères minimum"
        if username and password.strip().lower() == username.strip().lower():
            return "Le mot de passe ne doit pas être identique à l'identifiant"
        return None

    @staticmethod
    def audit_hash(prev_hash: str, ts: str, user: str, action: str,
                   entity: str, entity_id: str, details: str) -> str:
        """Empreinte SHA-256 chaînée : chaque entrée d'audit scelle la précédente
        (preuve d'intégrité — toute modification/suppression est détectable)."""
        payload = f"{prev_hash}|{ts}|{user}|{action}|{entity}|{entity_id}|{details}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


class LoginGuard:
    """Anti-bruteforce : verrouillage de compte + fenêtre glissante (PR.AA-5 NIST CSF 2.0).

    En mémoire (process local) : adapté au déploiement strictement local de ISSINDUST-SPI.
    Compteurs réinitialisés au succès ; message d'erreur identique pour compte inconnu /
    mot de passe erroné (pas d'énumération d'utilisateurs).
    """

    def __init__(self):
        self._fails: dict[str, list[float]] = defaultdict(list)
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def _now(self) -> float:
        return time.monotonic()

    def is_locked(self, username: str) -> int:
        """Renvoie les secondes de verrouillage restantes (0 si non verrouillé)."""
        with self._lock:
            until = self._locked_until.get(username, 0.0)
            return max(0, int(until - self._now()))

    def record_failure(self, username: str) -> None:
        with self._lock:
            now = self._now()
            window = Config.LOGIN_WINDOW_MINUTES * 60
            self._fails[username] = [t for t in self._fails[username] if now - t < window]
            self._fails[username].append(now)
            if len(self._fails[username]) >= Config.LOGIN_MAX_FAILURES:
                self._locked_until[username] = now + Config.LOGIN_LOCKOUT_MINUTES * 60
                self._fails[username].clear()

    def reset(self, username: str) -> None:
        with self._lock:
            self._fails.pop(username, None)
            self._locked_until.pop(username, None)


guard = LoginGuard()
````

### `app/db.py`

````python
# -*- coding: utf-8 -*-
"""Couche données v7 : schéma généré depuis le registre des modèles, seeds, audit."""
from __future__ import annotations

import atexit
import hashlib
import logging
import os
import sqlite3
import threading
from datetime import date, datetime
from typing import Any

from .config import Config
from .models import MODELS
from .security import Security

SQL_TYPE = {"text": "TEXT", "textarea": "TEXT", "number": "REAL", "date": "DATE",
            "bool": "INTEGER", "combo": "TEXT", "ref": "TEXT", "password": None}


def _columns_for(model: str) -> list[str]:
    fields = MODELS[model]["fields"]
    return [f"{name} {SQL_TYPE[spec['type']]}" for name, spec in fields.items() if SQL_TYPE.get(spec["type"])]


class DB:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or Config.PATHS.db_path
        for d in [os.path.dirname(self.db_path), Config.PATHS.backup_dir, Config.PATHS.export_dir]:
            os.makedirs(d, exist_ok=True)
        logging.basicConfig(filename=Config.PATHS.log_file, level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s")
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.cur = self.conn.cursor()
        self.create_tables()
        self.seed()
        atexit.register(self.close)

    def create_tables(self) -> None:
        stmts = [
            """CREATE TABLE IF NOT EXISTS utilisateurs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL, role TEXT DEFAULT 'PRODUCTION', nom TEXT,
                actif INTEGER DEFAULT 1, must_change_pwd INTEGER DEFAULT 1,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY, username TEXT NOT NULL, expires_at TEXT NOT NULL,
                FOREIGN KEY (username) REFERENCES utilisateurs(username))""",
            """CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts DATETIME DEFAULT CURRENT_TIMESTAMP,
                user TEXT, action TEXT, entity TEXT, entity_id TEXT, details TEXT,
                prev_hash TEXT DEFAULT '', entry_hash TEXT DEFAULT '')""",
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)",
            """CREATE TABLE IF NOT EXISTS user_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, module TEXT NOT NULL,
                can_view INTEGER DEFAULT 1, can_create INTEGER DEFAULT 0, can_edit INTEGER DEFAULT 0,
                can_delete INTEGER DEFAULT 0, UNIQUE(username, module))""",
            """CREATE TABLE IF NOT EXISTS paiements (
                id INTEGER PRIMARY KEY AUTOINCREMENT, facture_id TEXT NOT NULL,
                date_paiement DATE DEFAULT (date('now')), montant REAL DEFAULT 0,
                mode_paiement TEXT, reference TEXT, user TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP)""",
            """CREATE TABLE IF NOT EXISTS journal_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT, date_ecriture DATE DEFAULT (date('now')),
                compte TEXT, libelle TEXT, debit REAL DEFAULT 0, credit REAL DEFAULT 0,
                ref_type TEXT, ref_id TEXT, user TEXT)""",
            "CREATE TABLE IF NOT EXISTS devis_lines (id INTEGER PRIMARY KEY AUTOINCREMENT, devis_id TEXT NOT NULL, designation TEXT, quantite REAL DEFAULT 1, prix_unitaire REAL DEFAULT 0, remise_pct REAL DEFAULT 0, tva_taux REAL DEFAULT 0.19, total_ht REAL DEFAULT 0)",
            "CREATE TABLE IF NOT EXISTS commande_lines (id INTEGER PRIMARY KEY AUTOINCREMENT, commande_id TEXT NOT NULL, designation TEXT, quantite REAL DEFAULT 1, prix_unitaire REAL DEFAULT 0, remise_pct REAL DEFAULT 0, tva_taux REAL DEFAULT 0.19, total_ht REAL DEFAULT 0)",
            "CREATE TABLE IF NOT EXISTS facture_lines (id INTEGER PRIMARY KEY AUTOINCREMENT, facture_id TEXT NOT NULL, designation TEXT, quantite REAL DEFAULT 1, prix_unitaire REAL DEFAULT 0, remise_pct REAL DEFAULT 0, tva_taux REAL DEFAULT 0.19, total_ht REAL DEFAULT 0)",
            """CREATE TABLE IF NOT EXISTS cutting_plan_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT, cutting_plan_id TEXT NOT NULL,
                largeur_piece_mm REAL DEFAULT 0, hauteur_piece_mm REAL DEFAULT 0,
                quantite INTEGER DEFAULT 1, surface_unitaire REAL DEFAULT 0,
                surface_totale REAL DEFAULT 0, destination TEXT)""",
            """CREATE TABLE IF NOT EXISTS plan_financier (
                annee INTEGER PRIMARY KEY, ca_ht REAL, ebitda REAL, resultat_net REAL,
                marge_brute_pct REAL, bep_mensuel REAL, van_cumulee REAL, wacc REAL, tri REAL)""",
            """CREATE TABLE IF NOT EXISTS capacites_ateliers (
                atelier TEXT PRIMARY KEY, cap_nominale REAL, hara_hachi_bu REAL,
                unite TEXT, tps_cycle_min REAL)""",
        ]
        for model, spec in MODELS.items():
            cols = _columns_for(model)
            if model == "utilisateurs":
                cols.append("must_change_pwd INTEGER DEFAULT 1")
            audit = ""
            if model != "utilisateurs":
                audit = ", created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP"
            stmts.append(f"CREATE TABLE IF NOT EXISTS {model} (id TEXT PRIMARY KEY, {', '.join(cols)}{audit})")
        for s in stmts:
            self.conn.execute(s)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Migrations incrémentales (v7 -> v8) sans casser les bases existantes."""
        log_cols = {r["name"] for r in self.rows("PRAGMA table_info(logs)")}
        if "prev_hash" not in log_cols:
            self.conn.execute("ALTER TABLE logs ADD COLUMN prev_hash TEXT DEFAULT ''")
        if "entry_hash" not in log_cols:
            self.conn.execute("ALTER TABLE logs ADD COLUMN entry_hash TEXT DEFAULT ''")
        qc_cols = {r["name"] for r in self.rows("PRAGMA table_info(quality_controls)")}
        if qc_cols and "statut" not in qc_cols:
            self.conn.execute("ALTER TABLE quality_controls ADD COLUMN statut TEXT DEFAULT 'OUVERT'")

    def seed(self) -> None:
        if self.scalar("SELECT COUNT(*) FROM utilisateurs") == 0:
            self.execute("INSERT INTO utilisateurs (username, password_hash, role, nom, must_change_pwd) VALUES (?,?,?,?,1)",
                         ("admin", Security.hash_password("admin"), "ADMIN", "Administrateur"))
        if self.scalar("SELECT COUNT(*) FROM ateliers") == 0:
            ateliers = [
                ("A1", "Découpe verre plat", 1, "CRITIQUE", "EN_COURS", 1200000, 90000, 92, 25, 75, 60, "m²/j", ""),
                ("A2", "Façonnage (meulage/polissage/perçage/biseautage)", 1, "CRITIQUE", "PLANIFIÉ", 1500000, 110000, 88, 35, 32, 25, "pc/j", "A1"),
                ("A3", "Sablage d\u00e9coratif / Miroiterie / Argenture", 2, "HAUTE", "PLANIFIÉ", 900000, 70000, 72, 40, 28, 22.4, "m²/j", "A1,A2"),
                ("A4", "Bombage (recuit + trempé)", 4, "NORMALE", "PLANIFIÉ", 2400000, 180000, 58, 70, 12, 9.6, "pc/j", "A10"),
                ("A5", "Laquage / Émaillage", 3, "HAUTE", "PLANIFIÉ", 1300000, 120000, 68, 50, 35, 28, "m²/j", "A1"),
                ("A6", "Double Vitrage Isolant (IGU)", 2, "HAUTE", "PLANIFIÉ", 1800000, 150000, 80, 45, 22, 17.6, "unités/j", "A1,A2"),
                ("A7", "Recyclage / Production Cullets", 1, "HAUTE", "PLANIFIÉ", 450000, 35000, 76, 20, 500, 400, "kg/j", "A1"),
                ("A8", "Impression / Sérigraphie industrielle", 3, "NORMALE", "PLANIFIÉ", 1600000, 130000, 65, 55, 45, 36, "m²/j", "A1,A2"),
                ("A9", "Feuilletage (verre feuilleté)", 4, "HAUTE", "PLANIFIÉ", 2800000, 220000, 70, 65, 30, 24, "m²/j", "A1,A2"),
                ("A10", "Trempe", 4, "CRITIQUE", "PLANIFIÉ", 3500000, 260000, 78, 75, 40, 32, "m²/j", "A1,A2"),
            ]
            self.cur.executemany("""INSERT INTO ateliers
                (id,nom,description,phase,priorite,statut,capex_estime,opex_mensuel_estime,roi_score,risque_score,
                 capacite_nominale,hara_hachi_bu,unite_capacite,dependances)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [(a[0], a[1], "", a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9], a[10], a[11], a[12]) for a in ateliers])
        if self.scalar("SELECT COUNT(*) FROM risques") == 0:
            risques = [
                ("R01", "CA insuffisant An1", 5, 5, "Prospection avant production"),
                ("R02", "Retard NESDA/BADR", 4, 4, "Dossier complet"),
                ("R03", "Bail introuvable", 4, 5, "Recherche immédiate"),
                ("R04", "Impayés B2B", 3, 4, "Acompte 30-50%"),
                ("R05", "Panne équipement", 4, 3, "Contrat SAV"),
                ("R06", "Concurrent NESDA", 3, 3, "Différenciation"),
                ("R07", "Volatilité DZD", 5, 3, "Prix en DZD"),
                ("R08", "Hausse prix MP", 3, 4, "Contrat annuel"),
                ("R09", "Rareté opérateurs", 4, 2, "Formation interne"),
                ("R10", "Retard machines", 3, 3, "Commande anticipée"),
            ]
            self.cur.executemany("INSERT INTO risques (id,description,probabilite,impact,score,plan_mitigation,statut,date_maj) VALUES (?,?,?,?,?,?, 'Ouvert', ?)",
                                 [(r, d, p, i, p * i, m, date.today().isoformat()) for r, d, p, i, m in risques])
        if self.scalar("SELECT COUNT(*) FROM glass_formats") == 0:
            formats = []
            for ep in (4, 6, 8, 10, 12):
                for (code, h) in (("F3210-2250", 2250), ("F3210-2400", 2400)):
                    formats.append((f"{code}-{ep}MM", 3210, h, round(3210 * h / 1_000_000, 4), "Float clair", ep, 0))
            self.cur.executemany("INSERT INTO glass_formats (code,largeur_mm,hauteur_mm,surface_m2,type_verre,epaisseur_mm,prix_achat_m2) VALUES (?,?,?,?,?,?,?)", formats)
        if self.scalar("SELECT COUNT(*) FROM capacites_ateliers") == 0:
            caps = [("A1", 75, 60, "m²/j", 4), ("A2", 32, 25, "pc/j", 12), ("A3", 28, 22.4, "m²/j", 17),
                    ("A4", 12, 9.6, "pc/j", 40), ("A5", 35, 28, "m²/j", 18), ("A6", 22, 17.6, "unités/j", 28),
                    ("A7", 500, 400, "kg/j", 0), ("A8", 45, 36, "m²/j", 14), ("A9", 30, 24, "m²/j", 22),
                    ("A10", 40, 32, "m²/j", 20)]
            self.cur.executemany("INSERT INTO capacites_ateliers VALUES (?,?,?,?,?)", caps)
        if self.scalar("SELECT COUNT(*) FROM plan_financier") == 0:
            plan = [
                (2027, 4800000, 198000, -522000, 72.0, 799000, -7807000, 2.7, 8.5),
                (2028, 7800000, 1070000, 350000, 72.0, 799000, -6793000, 2.7, 8.5),
                (2029, 9360000, 1878500, 1158500, 72.0, 799000, -5062000, 2.7, 8.5),
                (2030, 11232000, 2890000, 1799000, 72.0, 799000, -2470000, 2.7, 8.5),
                (2031, 13478000, 4148000, 2858000, 72.0, 799000, 1158500, 2.7, 8.5),
            ]
            self.cur.executemany("INSERT INTO plan_financier VALUES (?,?,?,?,?,?,?,?,?)", plan)
        if self.scalar("SELECT COUNT(*) FROM settings") == 0:
            for k, v in [("entreprise", str(Config.ENTREPRISE)), ("droit_timbre_taux_pct", "0"),
                         ("droit_timbre_plafond", "0"), ("theme", "dark"),
                         ("facteur_co2_kg_kwh", "0.5")]:
                self.execute("INSERT INTO settings (key, value) VALUES (?,?)", (k, v))
        else:
            if self.scalar("SELECT COUNT(*) FROM settings WHERE key='facteur_co2_kg_kwh'") == 0:
                self.execute("INSERT INTO settings (key, value) VALUES ('facteur_co2_kg_kwh', '0.5')")
        self.conn.commit()

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.lock:
            self.cur.execute(sql, params)
            self.conn.commit()

    def scalar(self, sql: str, params: tuple = ()) -> Any:
        with self.lock:
            self.cur.execute(sql, params)
            row = self.cur.fetchone()
            return row[0] if row else None

    def rows(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.lock:
            self.cur.execute(sql, params)
            return [dict(r) for r in self.cur.fetchall()]

    def next_num(self, prefix: str, table: str, column: str = "id") -> str:
        year = date.today().year
        pattern = f"{prefix}-{year}-%"
        existing = {r[column] for r in self.rows(f"SELECT {column} FROM {table} WHERE {column} LIKE ?", (pattern,))}
        n = 1
        while f"{prefix}-{year}-{n:04d}" in existing:
            n += 1
        return f"{prefix}-{year}-{n:04d}"

    def log(self, user: str, action: str, entity: str = "", entity_id: str = "", details: str = "") -> None:
        with self.lock:
            prev = self.cur.execute("SELECT entry_hash FROM logs ORDER BY id DESC LIMIT 1").fetchone()
            prev_hash = prev[0] if prev and prev[0] else "GENESIS"
            self.cur.execute(
                "INSERT INTO logs (user, action, entity, entity_id, details, prev_hash, entry_hash) "
                "VALUES (?,?,?,?,?,?, 'PENDING')",
                (user, action, entity, entity_id, details, prev_hash))
            row_id = self.cur.lastrowid
            row = self.cur.execute(
                "SELECT ts, user, action, entity, entity_id, details, prev_hash FROM logs WHERE id=?", (row_id,)).fetchone()
            entry_hash = Security.audit_hash(prev_hash, str(row["ts"]), str(row["user"] or ""),
                                             str(row["action"] or ""), str(row["entity"] or ""),
                                             str(row["entity_id"] or ""), str(row["details"] or ""))
            self.cur.execute("UPDATE logs SET entry_hash=? WHERE id=?", (entry_hash, row_id))
            self.conn.commit()
        logging.info("%s | %s | %s | %s", user, action, entity, entity_id)

    def verify_audit_chain(self) -> dict:
        """Vérifie la chaîne de hachage de l'audit (preuve d'intégrité v8).
        Toute modification ou suppression d'une entrée historique casse la chaîne."""
        rows = self.rows("SELECT id, ts, user, action, entity, entity_id, details, prev_hash, entry_hash FROM logs ORDER BY id")
        prev = "GENESIS"
        for r in rows:
            expected = Security.audit_hash(prev, str(r["ts"]), str(r["user"] or ""), str(r["action"] or ""),
                                           str(r["entity"] or ""), str(r["entity_id"] or ""), str(r["details"] or ""))
            if r["prev_hash"] != prev or r["entry_hash"] != expected:
                return {"integre": False, "entrees_verifiees": len(rows), "premiere_anomalie_id": r["id"],
                        "message": f"Chaîne d'audit rompue à l'entrée #{r['id']}"}
            prev = r["entry_hash"]
        return {"integre": True, "entrees_verifiees": len(rows), "premiere_anomalie_id": None,
                "message": f"Chaîne d'audit intègre ({len(rows)} entrées vérifiées)"}

    def backup(self) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(Config.PATHS.backup_dir, f"backup_{stamp}.db")
        dst = sqlite3.connect(dest)
        self.conn.backup(dst)
        dst.close()
        digest = hashlib.sha256()
        with open(dest, "rb") as backup_file:
            for chunk in iter(lambda: backup_file.read(1024 * 1024), b""):
                digest.update(chunk)
        sha = digest.hexdigest()
        with open(dest + ".sha256", "w", encoding="utf-8") as f:
            f.write(f"{sha}  {os.path.basename(dest)}\n")
        self.log("SYSTÈME", "BACKUP", details=os.path.basename(dest))
        return dest

    def close(self) -> None:
        try:
            self.conn.commit()
            self.conn.close()
        except Exception:
            pass
````

### `app/models.py`

````python
# -*- coding: utf-8 -*-
"""Registre des modèles (inspiration doctype ERPNext) : schéma unique pour API et UI."""
from __future__ import annotations

def FIELD(label, ftype="text", options=None, required=False, default=None, step=None, ref_model=None):
    return {"label": label, "type": ftype, "options": options or [], "required": required,
            "default": default, "step": step, "ref_model": ref_model}

MODELS: dict[str, dict] = {
    "clients": {
        "module": "ventes", "naming": "CLI", "label": "Clients", "icon": "👥",
        "title_field": "raison_sociale",
        "fields": {
            "raison_sociale": FIELD("Raison sociale", required=True),
            "type_client": FIELD("Type", "combo", ["PROFESSIONNEL", "PARTICULIER", "ADMINISTRATION", "REVENDEUR"], default="PROFESSIONNEL"),
            "contact": FIELD("Contact"), "telephone": FIELD("Téléphone"), "email": FIELD("Email"),
            "adresse": FIELD("Adresse"), "ville": FIELD("Ville"),
            "nif": FIELD("NIF"), "nrc": FIELD("NRC"), "ai": FIELD("Article d'imposition"),
            "categorie_tarif": FIELD("Tarif", "combo", ["STANDARD", "PREMIUM", "VIP", "DISTRIBUTEUR"], default="STANDARD"),
            "conditions_paiement": FIELD("Conditions", "combo", ["Comptant", "30 jours", "60 jours", "50% avance + 50% livraison"], default="Comptant"),
            "plafond_credit": FIELD("Plafond crédit DA", "number", step=10000, default=0),
            "actif": FIELD("Actif", "bool", default=1),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "fournisseurs": {
        "module": "achats", "naming": "FRS", "label": "Fournisseurs", "icon": "🏢",
        "title_field": "nom",
        "fields": {
            "nom": FIELD("Nom fournisseur", required=True),
            "types_produits": FIELD("Produits fournis"),
            "contact_service": FIELD("Contact"), "email_service": FIELD("Email"), "telephone": FIELD("Téléphone"),
            "site_web": FIELD("Site web"), "adresse": FIELD("Adresse"), "pays": FIELD("Pays", default="Algérie"),
            "nif": FIELD("NIF"), "nrc": FIELD("NRC"),
            "conditions_paiement": FIELD("Conditions", "combo", ["Comptant", "30 jours", "60 jours", "90 jours", "Lettre de change 60j"], default="Comptant"),
            "statut": FIELD("Statut", "combo", ["Actif", "Inactif", "Suspendu"], default="Actif"),
            "statut_paiement": FIELD("Paiement", "combo", ["Non payé", "Partiellement payé", "Payé", "En retard", "En litige"], default="Non payé"),
            "montant_total": FIELD("Montant total DA", "number", step=1000, default=0),
            "montant_paye": FIELD("Montant payé DA", "number", step=1000, default=0),
            "solde_restant": FIELD("Solde restant DA", "number", step=1000, default=0),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "articles": {
        "module": "stocks", "naming": "ART", "label": "Articles", "icon": "📦",
        "title_field": "designation",
        "fields": {
            "designation": FIELD("Désignation", required=True),
            "categorie": FIELD("Catégorie", "combo", ["Verre Float", "Films Intercalaires", "Intercalaires IGU", "Mastics & Joints", "Gaz", "Encres", "Abrasifs", "Consommables", "Emballage", "Pièces de Rechange"]),
            "unite": FIELD("Unité", "combo", ["m²", "ml", "kg", "L", "unité", "rouleau", "feuille", "pièce", "lot"], default="m²"),
            "prix_achat": FIELD("Prix achat DA", "number", step=100, default=0),
            "prix_vente": FIELD("Prix vente DA", "number", step=100, default=0),
            "tva_taux": FIELD("TVA", "combo", ["0.19", "0.09", "0.00"], default="0.19"),
            "stock_actuel": FIELD("Stock actuel", "number", step=1, default=0),
            "stock_min": FIELD("Stock minimum", "number", step=1, default=0),
            "stock_max": FIELD("Stock maximum", "number", step=1, default=0),
            "emplacement": FIELD("Emplacement"),
            "actif": FIELD("Actif", "bool", default=1),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "mouvements_stock": {
        "module": "stocks", "naming": "MVT", "label": "Mouvements stock", "icon": "🔄",
        "title_field": "article_id", "no_edit": True,
        "fields": {
            "article_id": FIELD("Article", "ref", ref_model="articles", required=True),
            "type_mouvement": FIELD("Type", "combo", ["ENTRÉE", "SORTIE", "AJUSTEMENT+", "AJUSTEMENT-", "RETOUR"], required=True),
            "quantite": FIELD("Quantité", "number", step=1, required=True),
            "reference": FIELD("Référence"), "observations": FIELD("Observations", "textarea"),
        },
    },
    "devis": {
        "module": "ventes", "naming": "DEV", "label": "Devis", "icon": "📄",
        "title_field": "id",
        "fields": {
            "client_id": FIELD("Client", "ref", ref_model="clients", required=True),
            "date_devis": FIELD("Date devis", "date", required=True),
            "date_validite": FIELD("Validité jusqu'au", "date"),
            "statut": FIELD("Statut", "combo", ["BROUILLON", "ENVOYÉ", "ACCEPTÉ", "REFUSÉ", "EXPIRÉ", "ANNULÉ"], default="BROUILLON"),
            "montant_ht": FIELD("Montant HT DA", "number", step=1000, default=0),
            "montant_tva": FIELD("TVA DA", "number", step=1000, default=0),
            "montant_ttc": FIELD("Montant TTC DA", "number", step=1000, default=0),
            "observations": FIELD("Observations", "textarea"),
        },
        "lines": {"table": "devis_lines", "fk": "devis_id", "label": "Lignes du devis"},
    },
    "commandes": {
        "module": "ventes", "naming": "CDE", "label": "Commandes clients", "icon": "🧾",
        "title_field": "id",
        "fields": {
            "client_id": FIELD("Client", "ref", ref_model="clients", required=True),
            "devis_id": FIELD("Devis lié", "ref", ref_model="devis"),
            "date_commande": FIELD("Date commande", "date", required=True),
            "date_livraison_prevue": FIELD("Livraison prévue", "date"),
            "statut": FIELD("Statut", "combo", ["BROUILLON", "CONFIRMÉE", "EN_PRODUCTION", "PRÊTE", "EXPÉDIÉE", "LIVRÉE", "FACTURÉE", "ANNULÉE"], default="BROUILLON"),
            "montant_ht": FIELD("Montant HT DA", "number", step=1000, default=0),
            "montant_tva": FIELD("TVA DA", "number", step=1000, default=0),
            "montant_ttc": FIELD("Montant TTC DA", "number", step=1000, default=0),
            "acompte_pct": FIELD("Acompte %", "number", step=5, default=30),
            "observations": FIELD("Observations", "textarea"),
        },
        "lines": {"table": "commande_lines", "fk": "commande_id", "label": "Lignes de commande"},
    },
    "factures": {
        "module": "ventes", "naming": "FAC", "label": "Factures", "icon": "💳",
        "title_field": "id",
        "fields": {
            "client_id": FIELD("Client", "ref", ref_model="clients", required=True),
            "commande_id": FIELD("Commande liée", "ref", ref_model="commandes"),
            "date_facture": FIELD("Date facture", "date", required=True),
            "date_echeance": FIELD("Échéance", "date"),
            "statut": FIELD("Statut", "combo", ["BROUILLON", "ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD", "ANNULÉE"], default="BROUILLON"),
            "montant_ht": FIELD("Montant HT DA", "number", step=1000, default=0),
            "montant_tva": FIELD("TVA DA", "number", step=1000, default=0),
            "montant_ttc": FIELD("Montant TTC DA", "number", step=1000, default=0),
            "droit_timbre": FIELD("Droit de timbre DA", "number", step=100, default=0),
            "montant_paye": FIELD("Payé DA", "number", step=1000, default=0),
            "mode_paiement": FIELD("Mode paiement", "combo", ["Espèces", "Chèque", "Virement bancaire", "Lettre de change", "Effet de commerce"]),
            "observations": FIELD("Observations", "textarea"),
        },
        "lines": {"table": "facture_lines", "fk": "facture_id", "label": "Lignes de facture"},
    },
    "glass_formats": {
        "module": "production", "naming": "FMT", "label": "Formats verre", "icon": "🥃",
        "title_field": "code",
        "fields": {
            "code": FIELD("Code", required=True),
            "largeur_mm": FIELD("Largeur mm", "number", step=10, required=True),
            "hauteur_mm": FIELD("Hauteur mm", "number", step=10, required=True),
            "surface_m2": FIELD("Surface m²", "number", step=0.1, default=0),
            "type_verre": FIELD("Type verre", default="Float clair"),
            "epaisseur_mm": FIELD("Épaisseur mm", "number", step=1, default=4),
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "prix_achat_m2": FIELD("Prix achat DA/m²", "number", step=100, default=0),
            "actif": FIELD("Actif", "bool", default=1),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "glass_lots": {
        "module": "production", "naming": "LOT", "label": "Lots verre brut", "icon": "🗃️",
        "title_field": "id",
        "fields": {
            "format_id": FIELD("Format", "ref", ref_model="glass_formats", required=True),
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "date_reception": FIELD("Réception", "date"),
            "nb_feuilles": FIELD("Nombre feuilles", "number", step=1, default=0),
            "surface_totale": FIELD("Surface totale m²", "number", step=1, default=0),
            "surface_disponible": FIELD("Surface disponible m²", "number", step=1, default=0),
            "surface_utilisee": FIELD("Surface utilisée m²", "number", step=1, default=0),
            "surface_rebut": FIELD("Surface rebut m²", "number", step=1, default=0),
            "cout_total": FIELD("Coût total DA", "number", step=1000, default=0),
            "statut": FIELD("Statut", "combo", ["DISPONIBLE", "PARTIEL", "ÉPUISÉ", "RÉFORMÉ"], default="DISPONIBLE"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "cutting_plans": {
        "module": "production", "naming": "CP", "label": "Plans de coupe", "icon": "✂️",
        "title_field": "id",
        "fields": {
            "client_id": FIELD("Client", "ref", ref_model="clients"),
            "lot_id": FIELD("Lot", "ref", ref_model="glass_lots"),
            "date_plan": FIELD("Date", "date"),
            "largeur_feuille_mm": FIELD("Largeur feuille mm", "number", step=10, default=0),
            "hauteur_feuille_mm": FIELD("Hauteur feuille mm", "number", step=10, default=0),
            "surface_utile": FIELD("Surface utile m²", "number", step=0.1, default=0),
            "surface_chute": FIELD("Chutes m²", "number", step=0.1, default=0),
            "nb_feuilles_estime": FIELD("Feuilles estimées", "number", step=1, default=1),
            "rendement_pct": FIELD("Rendement %", "number", step=1, default=0),
            "cout_matiere": FIELD("Coût matière DA", "number", step=100, default=0),
            "prix_recommande": FIELD("Prix recommandé DA", "number", step=100, default=0),
            "statut": FIELD("Statut", "combo", ["BROUILLON", "VALIDÉ", "EN_COURS", "TERMINÉ"], default="BROUILLON"),
            "observations": FIELD("Observations", "textarea"),
        },
        "lines": {"table": "cutting_plan_lines", "fk": "cutting_plan_id", "label": "Pièces du plan"},
    },
    "ordres_fabrication": {
        "module": "production", "naming": "OF", "label": "Ordres de fabrication", "icon": "🏭",
        "title_field": "id",
        "fields": {
            "client_id": FIELD("Client", "ref", ref_model="clients"),
            "cutting_plan_id": FIELD("Plan de coupe", "ref", ref_model="cutting_plans"),
            "date_creation": FIELD("Créé le", "date"),
            "date_livraison_prevue": FIELD("Livraison prévue", "date"),
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]),
            "designation": FIELD("Désignation"),
            "statut": FIELD("Statut", "combo", ["BROUILLON", "LANCÉ", "EN_COURS", "CQ", "TERMINÉ", "BLOQUÉ"], default="BROUILLON"),
            "priorite": FIELD("Priorité", "combo", ["BASSE", "NORMALE", "HAUTE", "URGENTE"], default="NORMALE"),
            "cout_estime": FIELD("Coût estimé DA", "number", step=100, default=0),
            "prix_vente": FIELD("Prix vente DA", "number", step=100, default=0),
            "marge_estimee": FIELD("Marge estimée DA", "number", step=100, default=0),
            "responsable": FIELD("Responsable"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "quality_controls": {
        "module": "qms", "naming": "CQ", "label": "Contrôles qualité / NC-CAPA", "icon": "✅",
        "title_field": "reference",
        "fields": {
            "reference": FIELD("Référence"),
            "type_controle": FIELD("Type", "combo", ["CQ_ENTREE", "CQ_A1", "CQ_A2", "CQ_FINAL", "AUDIT_INTERNE", "RECLAMATION_CLIENT"]),
            "atelier": FIELD("Atelier"),
            "resultat": FIELD("Résultat", "combo", ["OK", "NON_CONFORME", "DEROGATION"], default="OK"),
            "statut": FIELD("Statut NC", "combo", ["OUVERT", "EN_ANALYSE", "CORRIGE", "CLOS"], default="OUVERT"),
            "defaut": FIELD("Défaut constaté"),
            "action_corrective": FIELD("Action corrective (CAPA)", "textarea"),
            "delai_correction": FIELD("Délai correction", "date"),
            "responsable": FIELD("Responsable"),
            "date_controle": FIELD("Date contrôle", "date"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "safety_events": {
        "module": "qms", "naming": "HSE", "label": "Sécurité & événements HSE", "icon": "🦺",
        "title_field": "description",
        "fields": {
            "date_event": FIELD("Date événement", "date", required=True),
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]),
            "type_event": FIELD("Type", "combo", ["ACCIDENT", "PRESQU_ACCIDENT", "SITUATION_DANGEREUSE", "ENVIRONNEMENT"], required=True),
            "gravite": FIELD("Gravité", "combo", ["FAIBLE", "MODÉRÉE", "GRAVE", "CRITIQUE"], default="MODÉRÉE", required=True),
            "description": FIELD("Faits observés (sans données médicales nominatives)", "textarea", required=True),
            "mesure_immediate": FIELD("Mise en sécurité / mesure immédiate", "textarea"),
            "action_preventive": FIELD("Action préventive et preuve attendue", "textarea"),
            "responsable": FIELD("Responsable de l'action"),
            "date_echeance": FIELD("Échéance", "date"),
            "statut": FIELD("Statut", "combo", ["OUVERT", "EN_ANALYSE", "ACTION_EN_COURS", "CLOS"], default="OUVERT"),
            "jours_arret": FIELD("Jours d'arrêt", "number", step=0.5, default=0),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "qms_audits": {
        "module": "qms", "naming": "AUD", "label": "Audits internes QMS", "icon": "📋",
        "title_field": "titre",
        "fields": {
            "titre": FIELD("Titre", required=True),
            "norme": FIELD("Référentiel (à confirmer)", default="Référentiel qualité interne"),
            "chapitre": FIELD("Chapitre / exigence"),
            "date_audit": FIELD("Date audit", "date"),
            "auditeur": FIELD("Auditeur"),
            "constat": FIELD("Constat", "combo", ["CONFORME", "OBSERVATION", "ECART_MINEUR", "ECART_MAJEUR"]),
            "actions": FIELD("Actions décidées", "textarea"),
            "statut": FIELD("Statut", "combo", ["PLANIFIÉ", "RÉALISÉ", "CLOTURÉ"], default="PLANIFIÉ"),
        },
    },
    "supplier_rfq": {
        "module": "achats", "naming": "RFQ", "label": "RFQ / Appels d'offres", "icon": "🤝",
        "title_field": "id",
        "fields": {
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "type_equipement": FIELD("Type équipement"),
            "date_envoi": FIELD("Envoi", "date"),
            "deadline": FIELD("Deadline", "date"),
            "specifications": FIELD("Spécifications", "textarea"),
            "statut": FIELD("Statut", "combo", ["BROUILLON", "ENVOYÉ", "RÉPONSES_REÇUES", "DÉCIDÉ", "ANNULÉ"], default="BROUILLON"),
            "score": FIELD("Score BATNA", "number", step=0.1, default=0),
        },
    },
    "supplier_offers": {
        "module": "achats", "naming": "OFF", "label": "Offres fournisseurs", "icon": "📊",
        "title_field": "id",
        "fields": {
            "rfq_id": FIELD("RFQ", "ref", ref_model="supplier_rfq"),
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "pays": FIELD("Pays"),
            "prix_exw": FIELD("Prix EXW DA", "number", step=1000, default=0),
            "prix_fob": FIELD("Prix FOB DA", "number", step=1000, default=0),
            "prix_cif": FIELD("Prix CIF DA", "number", step=1000, default=0),
            "prix_rendu_local": FIELD("Prix rendu local DA", "number", step=1000, default=0),
            "delai_semaines": FIELD("Délai semaines", "number", step=1, default=0),
            "garantie_mois": FIELD("Garantie mois", "number", step=1, default=12),
            "technique_score": FIELD("Note technique /5", "number", step=1, default=3),
            "sav_score": FIELD("Note SAV /5", "number", step=1, default=3),
            "pieces_score": FIELD("Note pièces /5", "number", step=1, default=3),
            "formation_incluse": FIELD("Formation incluse", "bool", default=0),
            "references_score": FIELD("Note références /5", "number", step=1, default=3),
            "paiement_score": FIELD("Note paiement /5", "number", step=1, default=3),
            "score_batna": FIELD("Score BATNA", "number", step=0.1, default=0),
            "decision": FIELD("Décision", "combo", ["À_ANALYSER", "RETENIR", "NÉGOCIER", "BATNA_SECOURS", "ÉVITER"], default="À_ANALYSER"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "equipements": {
        "module": "equipements", "naming": "EQP", "label": "Équipements", "icon": "⚙️",
        "title_field": "designation",
        "fields": {
            "designation": FIELD("Désignation", required=True),
            "famille": FIELD("Famille", "combo", ["Découpe", "Façonnage", "Trempe", "Feuilletage", "Compresseur", "Manutention", "Contrôle", "Autre"]),
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]),
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "date_achat": FIELD("Date achat", "date"),
            "prix_achat": FIELD("Prix achat DA", "number", step=10000, default=0),
            "etat": FIELD("État", "combo", ["PLANIFIÉ", "COMMANDÉ", "EN_TRANSIT", "INSTALLÉ", "EN_SERVICE", "EN_PANNE", "RÉFORMÉ"], default="PLANIFIÉ"),
            "criticite": FIELD("Criticité 1-5", "number", step=1, default=3),
            "capacite_nominale": FIELD("Capacité nominale", "number", step=1, default=0),
            "unite_capacite": FIELD("Unité capacité"),
            "efficacite_pct": FIELD("Efficacité %", "number", step=1, default=0),
            "cout_maintenance_annuel": FIELD("Maintenance annuelle DA", "number", step=1000, default=0),
            "duree_vie_ans": FIELD("Durée vie années", "number", step=1, default=5),
            "garantie_mois": FIELD("Garantie mois", "number", step=1, default=12),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "equipement_devis": {
        "module": "equipements", "naming": "EDV", "label": "Devis équipements", "icon": "📝",
        "title_field": "fournisseur_nom",
        "fields": {
            "equipement_id": FIELD("Équipement", "ref", ref_model="equipements", required=True),
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "fournisseur_nom": FIELD("Nom fournisseur"),
            "date_devis": FIELD("Date devis", "date"),
            "prix_ht": FIELD("Prix HT DA", "number", step=1000, default=0),
            "tva_taux": FIELD("TVA", "combo", ["0.19", "0.09", "0.00"], default="0.19"),
            "frais_livraison": FIELD("Frais livraison DA", "number", step=1000, default=0),
            "delai_jours": FIELD("Délai jours", "number", step=1, default=30),
            "garantie_mois": FIELD("Garantie mois", "number", step=1, default=12),
            "note_qualite": FIELD("Qualité /5", "number", step=1, default=5),
            "note_sav": FIELD("SAV /5", "number", step=1, default=5),
            "note_efficacite": FIELD("Efficacité /5", "number", step=1, default=5),
            "consommation_kw": FIELD("Consommation kW", "number", step=1, default=0),
            "statut": FIELD("Statut", "combo", ["REÇU", "NÉGOCIATION", "ACCEPTÉ", "REFUSÉ"], default="REÇU"),
            "score_global": FIELD("Score global", "number", step=1, default=0),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "maintenances_equipements": {
        "module": "equipements", "naming": "MNT", "label": "Historique des maintenances", "icon": "🔧",
        "title_field": "equipement_id", "no_edit": True,
        "fields": {
            "equipement_id": FIELD("Équipement", "ref", ref_model="equipements", required=True),
            "date_operation": FIELD("Date", "date"),
            "type_operation": FIELD("Type", "combo", ["PRÉVENTIVE", "CORRECTIVE", "AMÉLIORATIVE"], default="PRÉVENTIVE"),
            "cout": FIELD("Coût DA", "number", step=100, default=0),
            "duree_arret_heures": FIELD("Arrêt heures", "number", step=1, default=0),
            "technicien": FIELD("Technicien"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "maintenance_work_orders": {
        "module": "equipements", "naming": "OTM", "label": "Ordres de travail maintenance", "icon": "🛠️",
        "title_field": "symptome",
        "fields": {
            "equipement_id": FIELD("Équipement", "ref", ref_model="equipements", required=True),
            "andon_id": FIELD("Signal Andon lié", "ref", ref_model="andon_signals"),
            "type_ordre": FIELD("Type", "combo", ["PREVENTIF", "CORRECTIF", "INSPECTION", "AMELIORATION"], required=True),
            "priorite": FIELD("Priorité", "combo", ["P1", "P2", "P3"], default="P2", required=True),
            "date_ouverture": FIELD("Date ouverture", "date", required=True),
            "date_prevue": FIELD("Échéance planifiée", "date"),
            "statut": FIELD("Statut", "combo", ["PLANIFIE", "EN_COURS", "EN_ATTENTE_PIECE", "TERMINE", "ANNULE"], default="PLANIFIE", required=True),
            "symptome": FIELD("Symptôme / motif", "textarea", required=True),
            "mode_defaillance": FIELD("Mode de défaillance constaté"),
            "securite_intervention": FIELD("Mesures de sécurité / consignation selon procédure locale", "textarea"),
            "technicien": FIELD("Technicien / équipe"),
            "cause_racine": FIELD("Cause racine si établie", "textarea"),
            "action_realisee": FIELD("Travaux réalisés", "textarea"),
            "pieces_utilisees": FIELD("Pièces / consommables", "textarea"),
            "duree_arret_heures": FIELD("Arrêt réel (h)", "number", step=0.1, default=0),
            "cout_da": FIELD("Coût réel (DZD)", "number", step=100, default=0),
            "date_cloture": FIELD("Date de clôture", "date"),
            "critere_verification": FIELD("Critère de remise en service", "textarea"),
            "preuve_verification": FIELD("Preuve / résultat de vérification", "textarea"),
            "observations": FIELD("Notes complémentaires", "textarea"),
        },
    },
    "equipment_journey": {
        "module": "equipements", "naming": "EJN", "label": "Equipment Journey", "icon": "🚢",
        "title_field": "etape",
        "fields": {
            "equipement_id": FIELD("Équipement", "ref", ref_model="equipements", required=True),
            "fournisseur_id": FIELD("Fournisseur", "ref", ref_model="fournisseurs"),
            "etape": FIELD("Étape", "combo", ["FAT", "TRANSPORT", "DEDOUANEMENT", "LOCAL", "SAT", "MISE_EN_SERVICE", "RECEPTION_FORMATION"]),
            "date_prevue": FIELD("Date prévue", "date"),
            "date_reelle": FIELD("Date réelle", "date"),
            "statut": FIELD("Statut", "combo", ["PLANIFIÉ", "EN_COURS", "FAIT", "RETARD"], default="PLANIFIÉ"),
            "document": FIELD("Document / preuve"),
            "retard_jours": FIELD("Retard jours", "number", step=1, default=0),
            "responsable": FIELD("Responsable"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "risques": {
        "module": "gouvernance", "naming": "RSK", "label": "Risques GHOST", "icon": "👻",
        "title_field": "description",
        "fields": {
            "description": FIELD("Description", required=True),
            "probabilite": FIELD("Probabilité 1-5", "number", step=1, default=3),
            "impact": FIELD("Impact 1-5", "number", step=1, default=3),
            "score": FIELD("Score P×I", "number", step=1, default=0),
            "plan_mitigation": FIELD("Plan mitigation", "textarea"),
            "statut": FIELD("Statut", "combo", ["Ouvert", "En traitement", "Maîtrisé", "Clos"], default="Ouvert"),
            "date_maj": FIELD("Date maj", "date"),
        },
    },
    "ooda_log": {
        "module": "gouvernance", "naming": "ODA", "label": "Décisions OODA", "icon": "🔄",
        "title_field": "decision",
        "fields": {
            "date_ooda": FIELD("Date", "date"),
            "observation": FIELD("Observe (fait mesuré)", "textarea"),
            "orientation": FIELD("Oriente (cause, risque)", "textarea"),
            "decision": FIELD("Décide (option retenue)", "textarea"),
            "action": FIELD("Agit (tâche, échéance, indicateur)", "textarea"),
            "responsable": FIELD("Responsable"),
            "suivi": FIELD("Suivi", "combo", ["OUVERT", "EN_COURS", "FAIT", "ABANDONNÉ"], default="OUVERT"),
        },
    },
    "l99_actions": {
        "module": "gouvernance", "naming": "L99", "label": "Pertes L99 / Kaizen", "icon": "📉",
        "title_field": "description",
        "fields": {
            "date_action": FIELD("Date", "date"),
            "categorie_perte": FIELD("Catégorie perte", "combo", ["Surstock", "Casse/rebut", "Attente", "Retard fournisseur", "Retouche", "Surconsommation énergie", "Surcoût livraison", "Administration"]),
            "description": FIELD("Description", required=True),
            "cout_estime": FIELD("Coût estimé DA", "number", step=1000, default=0),
            "cause_racine": FIELD("Cause racine (5 pourquoi)", "textarea"),
            "action_corrective": FIELD("Action corrective", "textarea"),
            "responsable": FIELD("Responsable"),
            "statut": FIELD("Statut", "combo", ["OUVERT", "EN_COURS", "CLOS"], default="OUVERT"),
            "gain_estime": FIELD("Gain estimé DA", "number", step=1000, default=0),
        },
    },
    "artifacts": {
        "module": "gouvernance", "naming": "ARTF", "label": "Registre des preuves", "icon": "🗂️",
        "title_field": "titre",
        "fields": {
            "code": FIELD("Code"),
            "titre": FIELD("Titre", required=True),
            "type_artifact": FIELD("Type", "combo", ["DEVIS", "FACTURE", "CONTRAT", "PHOTO", "RAPPORT", "DÉCISION", "CERTIFICAT"]),
            "chemin_fichier": FIELD("Chemin fichier"),
            "source": FIELD("Source"),
            "niveau_preuve": FIELD("Niveau preuve", "combo", ["INTERNE", "FOURNISSEUR", "OFFICIEL", "CERTIFIÉ"], default="INTERNE"),
            "module_lie": FIELD("Module lié"),
            "reference_liee": FIELD("Référence liée"),
            "resume": FIELD("Résumé", "textarea"),
            "tags": FIELD("Tags"),
        },
    },
    "project_milestones": {
        "module": "gouvernance", "naming": "JAL", "label": "Jalons projet", "icon": "🚩",
        "title_field": "titre",
        "fields": {
            "titre": FIELD("Titre", required=True),
            "date_debut": FIELD("Début", "date"),
            "date_fin": FIELD("Fin", "date"),
            "statut": FIELD("Statut", "combo", ["PLANIFIÉ", "EN_COURS", "TERMINÉ", "RETARD"], default="PLANIFIÉ"),
            "progress_pct": FIELD("Avancement %", "number", step=5, default=0),
            "responsable": FIELD("Responsable"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "strategic_objectives": {
        "module": "gouvernance", "naming": "OBJ", "label": "Objectifs stratégiques (Hoshin / OKR)", "icon": "🎯",
        "title_field": "objectif",
        "fields": {
            "axe": FIELD("Axe", "combo", ["FINANCE", "CLIENT", "PROCESSUS", "HUMAIN", "DURABILITÉ"], required=True),
            "objectif": FIELD("Objectif mesurable", required=True),
            "indicateur": FIELD("Indicateur / définition"),
            "valeur_initiale": FIELD("Valeur de départ", "number", step=0.1),
            "valeur_cible": FIELD("Cible", "number", step=0.1),
            "valeur_actuelle": FIELD("Valeur actuelle vérifiée", "number", step=0.1),
            "unite": FIELD("Unité (DA, %, jours, kgCO₂e…)"),
            "date_echeance": FIELD("Échéance", "date"),
            "responsable": FIELD("Responsable"),
            "cadence_revue": FIELD("Cadence de revue", "combo", ["HEBDOMADAIRE", "MENSUELLE", "TRIMESTRIELLE"], default="MENSUELLE"),
            "statut": FIELD("Statut", "combo", ["À_DÉMARRER", "EN_COURS", "À_RISQUE", "ATTEINT", "ABANDONNÉ"], default="À_DÉMARRER"),
            "preuve": FIELD("Référence de preuve / source"),
            "observations": FIELD("Plan d'action / observations", "textarea"),
        },
    },
    "utilisateurs": {
        "module": "admin", "naming": "USR", "label": "Utilisateurs", "icon": "🔑",
        "title_field": "username",
        "admin_only": True,
        "fields": {
            "username": FIELD("Identifiant", required=True),
            "password": FIELD("Mot de passe", "password"),
            "role": FIELD("Rôle", "combo", ["ADMIN", "DIRECTION", "ACHATS", "COMMERCIAL", "MAGASINIER", "PRODUCTION"], default="PRODUCTION"),
            "nom": FIELD("Nom complet"),
            "actif": FIELD("Actif", "bool", default=1),
        },
    },
    "ateliers": {
        "module": "production", "naming": "ATL", "label": "Ateliers", "icon": "🏗️",
        "title_field": "nom", "read_only": True,
        "fields": {
            "nom": FIELD("Nom"), "description": FIELD("Description", "textarea"),
            "phase": FIELD("Phase", "number", step=1, default=1),
            "priorite": FIELD("Priorité", "combo", ["CRITIQUE", "HAUTE", "NORMALE"], default="NORMALE"),
            "statut": FIELD("Statut", "combo", ["PLANIFIÉ", "EN_COURS", "OPÉRATIONNEL", "SUSPENDU"], default="PLANIFIÉ"),
            "capex_estime": FIELD("CAPEX estimé DA", "number", step=10000, default=0),
            "opex_mensuel_estime": FIELD("OPEX mensuel DA", "number", step=1000, default=0),
            "roi_score": FIELD("Score ROI", "number", step=1, default=0),
            "risque_score": FIELD("Score risque", "number", step=1, default=0),
            "capacite_nominale": FIELD("Capacité", "number", step=1, default=0),
            "hara_hachi_bu": FIELD("Charge optimale 80%", "number", step=1, default=0),
            "unite_capacite": FIELD("Unité"),
            "dependances": FIELD("Dépendances"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    # ---------- v9.0 « TAKT » : MES lean, andon, Industrie 5.0 ----------
    "oee_logs": {
        "module": "production", "naming": "OEE", "label": "Relevés OEE / TRS", "icon": "📊",
        "title_field": "id",
        "fields": {
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"], required=True),
            "date_releve": FIELD("Date", "date", required=True),
            "temps_ouvert_min": FIELD("Temps ouvert min", "number", step=1, default=480, required=True),
            "temps_arret_min": FIELD("Arrêts min", "number", step=1, default=0),
            "arret_motif": FIELD("Motif d'arrêt", "combo", ["PANNE", "SMED_CHANGEMENT_SERIE", "MANQUE_MP", "MANQUE_OPERATEUR", "ATTENTE_CQ", "AUTRE"], default="PANNE"),
            "takt_theorique_min": FIELD("Takt théorique min/pièce", "number", step=0.1, default=1),
            "pieces_bonnes": FIELD("Pièces bonnes", "number", step=1, default=0, required=True),
            "pieces_rebut": FIELD("Pièces rebut", "number", step=1, default=0),
            "dispo_pct": FIELD("Disponibilité %", "number", step=0.1, default=0),
            "perf_pct": FIELD("Performance %", "number", step=0.1, default=0),
            "qual_pct": FIELD("Qualité %", "number", step=0.1, default=0),
            "oee_pct": FIELD("OEE %", "number", step=0.1, default=0),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "andon_signals": {
        "module": "production", "naming": "AND", "label": "Signaux Andon", "icon": "🚨",
        "title_field": "motif",
        "fields": {
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"], required=True),
            "niveau": FIELD("Niveau", "combo", ["VERT", "JAUNE", "ORANGE", "ROUGE"], default="JAUNE", required=True),
            "motif": FIELD("Motif", "text", required=True),
            "poste": FIELD("Poste"),
            "signal_par": FIELD("Signalé par"),
            "statut": FIELD("Statut", "combo", ["OUVERT", "TRAITE", "RESOLU"], default="OUVERT"),
            "date_signal": FIELD("Signalé le", "date", required=True),
            "date_resolution": FIELD("Résolu le", "date"),
            "contre_mesure": FIELD("Contre-mesure immédiate", "textarea"),
        },
    },
    "countermeasures": {
        "module": "qms", "naming": "CM", "label": "Contre-mesures permanentes", "icon": "🛠️",
        "title_field": "probleme",
        "fields": {
            "origine": FIELD("Origine", "combo", ["ANDON", "CQ", "AUDIT", "RECLAMATION", "L99"], default="CQ", required=True),
            "ref_origine": FIELD("Réf. origine"),
            "probleme": FIELD("Problème", "text", required=True),
            "cause_racine": FIELD("Cause racine (5 pourquoi)", "textarea"),
            "contre_mesure": FIELD("Contre-mesure permanente", "textarea", required=True),
            "type": FIELD("Type", "combo", ["POKA_YOKE", "STANDARD", "FORMATION", "MATERIEL", "AUTRE"], default="STANDARD"),
            "statut": FIELD("Statut", "combo", ["OUVERTE", "VALIDEE", "GENERALISEE", "CLOTUREE"], default="OUVERTE"),
            "responsable": FIELD("Responsable"),
            "date": FIELD("Date", "date"),
        },
    },
    "skills_matrix": {
        "module": "i5", "naming": "SKL", "label": "Matrice de compétences", "icon": "🧑‍🏭",
        "title_field": "operateur",
        "fields": {
            "operateur": FIELD("Opérateur", "text", required=True),
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]),
            "competence": FIELD("Compétence", "combo", ["DECOUPE", "FAÇONNAGE", "FEUILLETAGE", "TREMPE", "DOUBLAGE_IGU", "SABLAGE", "LAQUAGE", "CONTROLE_QUALITE", "MAGASIN", "MAINTENANCE"], required=True),
            "niveau": FIELD("Niveau", "combo", ["0_AUCUN", "1_INITIATION", "2_AUTONOME", "3_REFERENT", "4_FORMATEUR"], default="1_INITIATION", required=True),
            "date_eval": FIELD("Évalué le", "date"),
            "besoin_formation": FIELD("Besoin formation", "bool", default=False),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "training_actions": {
        "module": "i5", "naming": "TRN", "label": "Parcours de développement des compétences", "icon": "🎓",
        "title_field": "objectif_pedagogique",
        "fields": {
            "operateur": FIELD("Collaborateur / opérateur", "text", required=True),
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"]),
            "competence": FIELD("Compétence à développer", "combo", ["DECOUPE", "FAÇONNAGE", "FEUILLETAGE", "TREMPE", "DOUBLAGE_IGU", "SABLAGE", "LAQUAGE", "CONTROLE_QUALITE", "MAGASIN", "MAINTENANCE"], required=True),
            "objectif_pedagogique": FIELD("Objectif observable", "textarea", required=True),
            "mode_formation": FIELD("Mode", "combo", ["TUTORAT", "FORMATION_INTERNE", "FORMATION_EXTERNE", "MISE_EN_SITUATION", "RECYCLAGE_SECURITE", "AUTRE"], required=True),
            "niveau_cible": FIELD("Niveau cible", "combo", ["1_INITIATION", "2_AUTONOME", "3_REFERENT", "4_FORMATEUR"], default="2_AUTONOME"),
            "responsable": FIELD("Tuteur / responsable"),
            "date_prevue": FIELD("Date planifiée", "date"),
            "date_realisee": FIELD("Date réalisée", "date"),
            "statut": FIELD("Statut", "combo", ["PLANIFIE", "EN_COURS", "TERMINE", "ANNULE"], default="PLANIFIE", required=True),
            "resultat": FIELD("Résultat d'évaluation", "combo", ["A_EVALUER", "ACQUIS", "PARTIEL", "NON_ACQUIS"], default="A_EVALUER"),
            "preuve": FIELD("Preuve de réalisation / évaluation", "textarea"),
            "observations": FIELD("Observations", "textarea"),
        },
    },
    "energy_readings": {
        "module": "i5", "naming": "NRG", "label": "Énergie & carbone", "icon": "🌱",
        "title_field": "id",
        "fields": {
            "atelier": FIELD("Atelier", "combo", ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10"], required=True),
            "date_releve": FIELD("Date", "date", required=True),
            "kwh": FIELD("kWh consommés", "number", step=1, default=0, required=True),
            "m2_produits": FIELD("m² produits", "number", step=0.01, default=0),
            "gaz_m3": FIELD("Gaz m³", "number", step=1, default=0),
            "observations": FIELD("Observations", "textarea"),
        },
    },
}

MODULE_LABELS = {
    "dashboard": "Command Center", "ventes": "Ventes", "achats": "Achats", "stocks": "Stocks",
    "production": "Production verre", "equipements": "Équipements", "finance": "Finance",
    "gouvernance": "Gouvernance", "qms": "Qualité & HSE", "i5": "Industrie 5.0", "admin": "Administration",
}

MODULE_ICONS = {
    "dashboard": "⚡", "ventes": "🧾", "achats": "🤝", "stocks": "📦", "production": "🏭",
    "equipements": "⚙️", "finance": "📈", "gouvernance": "🧭", "qms": "🏅", "i5": "🌱", "admin": "🔐",
}
````

### `app/engines.py`

````python
# -*- coding: utf-8 -*-
"""Moteurs métier ISSINDUST v7 (portés de v6.5.2, corrigés et étendus)."""
from __future__ import annotations

import math
from typing import Iterable

from .config import Config


class MoteurFinancier:
    @staticmethod
    def ligne_ht(qte: float, prix_unitaire: float, remise_pct: float = 0) -> float:
        return round(float(qte) * float(prix_unitaire) * (1 - float(remise_pct or 0) / 100), 2)

    @staticmethod
    def tva(montant_ht: float, taux: float = Config.TVA_NORMAL) -> float:
        return round(float(montant_ht) * float(taux), 2)

    @staticmethod
    def totaux_document(lignes: list[dict]) -> dict:
        ht = sum(MoteurFinancier.ligne_ht(l.get("quantite", 0), l.get("prix_unitaire", 0), l.get("remise_pct", 0)) for l in lignes)
        tva = sum(
            MoteurFinancier.ligne_ht(l.get("quantite", 0), l.get("prix_unitaire", 0), l.get("remise_pct", 0)) * float(l.get("tva_taux", 0.19) or 0)
            for l in lignes
        )
        ht, tva = round(ht, 2), round(tva, 2)
        return {"montant_ht": ht, "montant_tva": tva, "montant_ttc": round(ht + tva, 2)}

    @staticmethod
    def droit_timbre(montant_ttc: float, mode_paiement: str, taux_pct: float = 0.0, plafond: float = 0.0) -> float:
        if taux_pct <= 0 or "esp" not in (mode_paiement or "").lower():
            return 0.0
        dt = round(float(montant_ttc) * taux_pct / 100, 2)
        if plafond > 0:
            dt = min(dt, plafond)
        return dt


class MoteurStock:
    @staticmethod
    def point_commande(conso_jour: float, delai_jours: float, stock_secu: float) -> float:
        return float(conso_jour) * float(delai_jours) + float(stock_secu)


class MoteurABC:
    @staticmethod
    def classifier(articles_valeurs: Iterable[tuple[str, float]]) -> dict[str, str]:
        valeurs = [(aid, float(val or 0)) for aid, val in articles_valeurs]
        total = sum(v for _, v in valeurs) or 1.0
        result: dict[str, str] = {}
        cumul = 0.0
        for article_id, valeur in sorted(valeurs, key=lambda x: x[1], reverse=True):
            cumul += valeur
            pct = cumul / total * 100
            result[article_id] = "A" if pct <= 80 else ("B" if pct <= 95 else "C")
        return result


class MoteurPortfolio:
    @staticmethod
    def optimiser(fournisseurs: list[dict]) -> list[float]:
        if not fournisseurs:
            return []
        max_prix = max(float(f.get("prix", 0) or 0) for f in fournisseurs) or 1
        max_delai = max(float(f.get("delai", 0) or 0) for f in fournisseurs) or 1
        scores = []
        for f in fournisseurs:
            score = (
                (float(f.get("qualite", 5) or 5) / 10 * 0.50)
                + (1 - float(f.get("prix", 0) or 0) / max_prix) * 0.30
                + (1 - float(f.get("delai", 15) or 15) / max_delai) * 0.20
            )
            scores.append(max(0.0, score))
        total = sum(scores) or 1.0
        return [s / total for s in scores]


def run_monte_carlo(ca_base: float, marge_pct: float, resultat_net_base: float, iterations: int = 2000):
    ca_base, marge_pct, resultat_net_base = map(float, (ca_base, marge_pct, resultat_net_base))
    if not all(math.isfinite(x) for x in (ca_base, marge_pct, resultat_net_base)):
        raise ValueError("Les paramètres Monte Carlo doivent être finis.")
    if ca_base <= 0 or not 0 <= marge_pct <= 100 or int(iterations) < 1:
        raise ValueError("CA doit être positif, marge entre 0 et 100 % et itérations ≥ 1.")
    try:
        import numpy as np
    except Exception:
        return None
    marge = marge_pct / 100
    charges_fixes = ca_base * marge - resultat_net_base
    if charges_fixes < 0:
        raise ValueError("Incohérence : résultat net supérieur au CA×marge. Vérifiez les saisies.")
    ca_sim = np.random.normal(ca_base, ca_base * 0.20, int(iterations))
    return ca_sim * marge - charges_fixes


class MoteurEquipement:
    @staticmethod
    def cout_total(prix_ht: float, tva_taux: float = 0.19, frais_livraison: float = 0) -> float:
        return round(float(prix_ht or 0) * (1 + float(tva_taux or 0)) + float(frais_livraison or 0), 2)

    @staticmethod
    def score_offres(offres: list[dict]) -> list[dict]:
        if not offres:
            return []
        couts = [MoteurEquipement.cout_total(o.get("prix_ht", 0), o.get("tva_taux", 0.19), o.get("frais_livraison", 0)) for o in offres]
        delais = [float(o.get("delai_jours", 30) or 30) for o in offres]
        conso = [float(o.get("consommation_kw", 0) or 0) for o in offres]
        max_cout, min_cout = max(couts), min(couts)
        max_delai, min_delai = max(delais), min(delais)
        max_conso, min_conso = max(conso), min(conso)
        scored = []
        for offre, cout, delai, kw in zip(offres, couts, delais, conso):
            prix_score = 100 if max_cout == min_cout else 100 * (max_cout - cout) / (max_cout - min_cout)
            delai_score = 100 if max_delai == min_delai else 100 * (max_delai - delai) / (max_delai - min_delai)
            conso_score = 100 if max_conso == min_conso else 100 * (max_conso - kw) / (max_conso - min_conso)
            qualite = float(offre.get("note_qualite", 5) or 5) * 10
            sav = float(offre.get("note_sav", 5) or 5) * 10
            efficacite = float(offre.get("note_efficacite", 5) or 5) * 10
            garantie_score = min(100, float(offre.get("garantie_mois", 12) or 12) / 36 * 100)
            score = (
                prix_score * 0.25 + qualite * 0.20 + efficacite * 0.18 + sav * 0.15
                + delai_score * 0.10 + garantie_score * 0.07 + conso_score * 0.05
            )
            item = dict(offre)
            item["cout_total"] = cout
            item["score_global"] = round(score, 2)
            item["decision"] = "RECOMMANDÉ" if score >= 75 else ("ACCEPTABLE" if score >= 60 else "À NÉGOCIER/ÉVITER")
            scored.append(item)
        return sorted(scored, key=lambda x: x["score_global"], reverse=True)

    @staticmethod
    def roi_annuel(gain_ca_annuel: float, economie_couts_annuelle: float, investissement_total: float) -> float:
        inv = float(investissement_total or 0)
        if inv <= 0:
            return 0.0
        return round((float(gain_ca_annuel or 0) + float(economie_couts_annuelle or 0)) / inv * 100, 2)

    @staticmethod
    def payback_mois(gain_ca_annuel: float, economie_couts_annuelle: float, investissement_total: float) -> float:
        flux_mensuel = (float(gain_ca_annuel or 0) + float(economie_couts_annuelle or 0)) / 12
        if flux_mensuel <= 0:
            return 0.0
        return round(float(investissement_total or 0) / flux_mensuel, 1)


class MoteurVerre:
    @staticmethod
    def surface_m2(largeur_mm: float, hauteur_mm: float, quantite: int = 1) -> float:
        return round((float(largeur_mm) * float(hauteur_mm) / 1_000_000) * int(quantite), 4)

    @staticmethod
    def plan_stats(largeur_feuille_mm: float, hauteur_feuille_mm: float, pieces: list[dict], cout_m2: float = 0, marge_pct: float = 35) -> dict:
        largeur_feuille_mm, hauteur_feuille_mm = float(largeur_feuille_mm), float(hauteur_feuille_mm)
        cout_m2, marge_pct = float(cout_m2 or 0), float(marge_pct or 0)
        if not all(math.isfinite(x) for x in (largeur_feuille_mm, hauteur_feuille_mm, cout_m2, marge_pct)):
            raise ValueError("Dimensions, coût et marge doivent être finis.")
        surface_feuille = MoteurVerre.surface_m2(largeur_feuille_mm, hauteur_feuille_mm)
        if surface_feuille <= 0:
            raise ValueError("Dimensions de feuille invalides (largeur et hauteur strictement positives).")
        for p in pieces:
            try:
                lp, hp, q = float(p.get("largeur", 0) or 0), float(p.get("hauteur", 0) or 0), int(p.get("quantite", 1) or 1)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Pièce invalide : dimensions numériques attendues (mm) et quantité entière.")
            if not (math.isfinite(lp) and math.isfinite(hp)):
                raise ValueError("Pièce invalide : dimensions finies requises.")
            if lp <= 0 or hp <= 0 or q < 1:
                raise ValueError("Pièce invalide : dimensions strictement positives et quantité ≥ 1.")
        surface_utile = sum(MoteurVerre.surface_m2(p["largeur"], p["hauteur"], int(p.get("quantite", 1))) for p in pieces)
        nb_feuilles = max(1, int(math.ceil(surface_utile / surface_feuille)))
        surface_dispo = surface_feuille * nb_feuilles
        surface_chute = max(0.0, surface_dispo - surface_utile)
        rendement = (surface_utile / surface_dispo * 100) if surface_dispo else 0
        cout_matiere = surface_dispo * float(cout_m2 or 0)
        prix_recommande = cout_matiere * (1 + float(marge_pct or 0) / 100)
        return {
            "surface_feuille": round(surface_feuille, 4),
            "surface_utile": round(surface_utile, 4),
            "nb_feuilles": nb_feuilles,
            "surface_chute": round(surface_chute, 4),
            "rendement_pct": round(rendement, 2),
            "cout_matiere": round(cout_matiere, 2),
            "prix_recommande": round(prix_recommande, 2),
            "statut": "EXCELLENT" if rendement >= 88 else ("BON" if rendement >= 82 else ("ACCEPTABLE" if rendement >= 75 else "À_OPTIMISER")),
        }


class MoteurBATNA:
    WEIGHTS = {
        "technique": 0.20, "prix": 0.15, "sav": 0.15, "garantie": 0.10,
        "pieces": 0.10, "delai": 0.10, "formation": 0.10, "references": 0.05, "paiement": 0.05,
    }

    @staticmethod
    def score(technique=3, prix=3, sav=3, garantie=3, pieces=3, delai=3, formation=3, references=3, paiement=3) -> float:
        vals = locals()
        return round(sum(float(vals[k]) * w for k, w in MoteurBATNA.WEIGHTS.items()), 2)

    @staticmethod
    def decision(score: float) -> str:
        if score >= 4.2:
            return "RETENIR"
        if score >= 3.5:
            return "NÉGOCIER"
        if score >= 3.0:
            return "BATNA_SECOURS"
        return "ÉVITER"

    @staticmethod
    def cout_rendu(prix_machine=0, transport_international=0, assurance=0, douane=0, transit=0, transport_local=0, installation=0, formation=0) -> float:
        return round(sum(float(x or 0) for x in [prix_machine, transport_international, assurance, douane, transit, transport_local, installation, formation]), 2)


class MoteurCashflow:
    @staticmethod
    def previsionnel_12_mois(ca_mensuel: float, marge_pct: float, charges_fixes_mensuelles: float, encaissement_delai_mois: int = 1) -> list[dict]:
        ca_base, marge_pct, charges = map(float, (ca_mensuel, marge_pct, charges_fixes_mensuelles))
        delai = int(encaissement_delai_mois)
        if not all(math.isfinite(x) for x in (ca_base, marge_pct, charges)):
            raise ValueError("Les paramètres du cash-flow doivent être finis.")
        if ca_base < 0 or charges < 0 or not 0 <= marge_pct <= 100 or delai < 0:
            raise ValueError("CA et charges doivent être ≥ 0, marge entre 0 et 100 %, délai ≥ 0 mois.")
        out, ventes = [], []
        ca = ca_base
        for m in range(1, 13):
            ventes.append(ca)
            source_month = m - delai
            encaissement = ventes[source_month - 1] if source_month >= 1 else 0.0
            marge = encaissement * marge_pct / 100
            net = marge - charges
            out.append({"mois": m, "ca": round(ca, 2), "encaissement": round(encaissement, 2),
                        "marge": round(marge, 2), "resultat": round(net, 2)})
            ca *= 1.02
        return out


class MoteurBreakeven:
    """Seuil de rentabilité (cost-volume-profit). Formules standard de gestion :
    CA* = Charges fixes / Taux de marge sur coûts variables (TMSVC) ;
    TMSVC = (CA - Coûts variables) / CA."""

    @staticmethod
    def seuil(charges_fixes: float, ca: float, couts_variables: float) -> dict:
        cf, ca, cv = float(charges_fixes), float(ca), float(couts_variables)
        if not all(math.isfinite(x) for x in (cf, ca, cv)):
            raise ValueError("Les paramètres de seuil doivent être finis.")
        if cf < 0:
            raise ValueError("Les charges fixes ne peuvent pas être négatives.")
        if ca <= 0:
            raise ValueError("Le chiffre d'affaires doit être positif.")
        if cv < 0 or cv > ca:
            raise ValueError("Les coûts variables doivent être compris entre 0 et le CA.")
        tmsvc = (ca - cv) / ca
        seuil_ca = cf / tmsvc if tmsvc > 0 else float("inf")
        marge_securite = (ca - seuil_ca) / ca * 100 if tmsvc > 0 else 0.0
        return {
            "charges_fixes": round(cf, 2),
            "ca": round(ca, 2),
            "couts_variables": round(cv, 2),
            "tmsvc_pct": round(tmsvc * 100, 2),
            "seuil_ca": round(seuil_ca, 2) if seuil_ca != float("inf") else None,
            "marge_securite_pct": round(marge_securite, 2),
            "rentable": ca >= seuil_ca if tmsvc > 0 else False,
            "formule": "CA* = Charges fixes / TMSVC ; TMSVC = (CA - CV) / CA",
        }


class MoteurSensibilite:
    """Analyse de sensibilité type Tornado : impact de chaque facteur sur le résultat net.
    Chaque facteur est perturbé isolément (one-at-a-time), les autres restent à leur base."""

    @staticmethod
    def tornado(ca: float, taux_marge_pct: float, charges_fixes: float,
                variations: dict | None = None) -> list[dict]:
        """variations: {'ca': pct, 'prix': pct, 'matieres_premieres': pct, 'charges_fixes': pct}"""
        ca, tm, cf = float(ca), float(taux_marge_pct), float(charges_fixes)
        if not all(math.isfinite(x) for x in (ca, tm, cf)):
            raise ValueError("Les paramètres Tornado doivent être finis.")
        if ca <= 0 or cf < 0:
            raise ValueError("CA doit être positif et charges fixes non négatives.")
        if not (0 <= tm <= 100):
            raise ValueError("Le taux de marge doit être entre 0 et 100 %.")
        variations = variations or {"ca": 10, "prix": 5, "matieres_premieres": 15, "charges_fixes": 10}

        def resultat(ca_v=ca, tm_v=tm, cf_v=cf):
            return ca_v * tm_v / 100 - cf_v

        base = resultat()
        out = []
        specs = [
            ("Volume CA", "ca", lambda pct: resultat(ca_v=ca * (1 + pct / 100))),
            ("Prix de vente (via marge)", "prix", lambda pct: resultat(tm_v=tm + pct)),
            ("Matières premières (via marge)", "matieres_premieres", lambda pct: resultat(tm_v=tm - pct * 0.6)),
            ("Charges fixes", "charges_fixes", lambda pct: resultat(cf_v=cf * (1 + pct / 100))),
        ]
        for label, key, fn in specs:
            pct = float(variations.get(key, 0) or 0)
            if pct == 0:
                continue
            impact_plus = fn(+pct) - base
            impact_moins = fn(-pct) - base
            out.append({
                "facteur": label, "cle": key, "variation_pct": pct,
                "impact_plus": round(impact_plus, 2), "impact_moins": round(impact_moins, 2),
                "amplitude": round(abs(impact_plus) + abs(impact_moins), 2),
            })
        out.sort(key=lambda x: x["amplitude"], reverse=True)
        return out


class MoteurKPI:
    """Ratios de gestion standard (formules documentées, ISO 9001:2015 §9.1 / 9001:2026 —
    pilotage par indicateurs). Chaque KPI expose sa formule (traçabilité)."""

    @staticmethod
    def dso(creances: float, ca_annuel: float) -> float | None:
        """Délai Moyen de Paiement client (jours) = Créances / CA × 365."""
        if ca_annuel <= 0:
            return None
        return round(float(creances) / float(ca_annuel) * 365, 1)

    @staticmethod
    def bfr(creances: float, stocks: float, dettes_fournisseurs: float) -> float:
        """Besoin en Fonds de Roulement ≈ Créances + Stocks - Dettes fournisseurs."""
        return round(float(creances) + float(stocks) - float(dettes_fournisseurs), 2)

    @staticmethod
    def taux_recouvrement(encaisse: float, ca_facture: float) -> float | None:
        if ca_facture <= 0:
            return None
        return round(float(encaisse) / float(ca_facture) * 100, 1)


class MoteurOEE:
    """OEE / TRS (Taux de Rendement Synthétique) — définition standard :
    OEE = Disponibilité × Performance × Qualité.
    Disponibilité = temps de fonctionnement / temps ouvert ;
    Performance = (takt théorique × pièces produites) / temps de fonctionnement ;
    Qualité = pièces bonnes / pièces produites.
    Seuil « world-class » 85 % : convention industrielle usuelle (Dispo 90 % × Perf 95 % × Qual 99,5 %)."""

    @staticmethod
    def from_log(temps_ouvert_min: float, temps_arret_min: float, takt_theorique_min: float,
                 pieces_bonnes: float, pieces_rebut: float) -> dict:
        to, ta, takt, pb, pr = (float(x or 0) for x in
                                (temps_ouvert_min, temps_arret_min, takt_theorique_min, pieces_bonnes, pieces_rebut))
        if not all(math.isfinite(x) for x in (to, ta, takt, pb, pr)):
            raise ValueError("Les valeurs OEE doivent être finies.")
        if to <= 0:
            raise ValueError("Le temps ouvert doit être positif.")
        if ta < 0 or ta > to:
            raise ValueError("Les arrêts doivent être compris entre 0 et le temps ouvert.")
        if takt <= 0:
            raise ValueError("Le takt théorique doit être positif.")
        if pb < 0 or pr < 0:
            raise ValueError("Les pièces (bonnes et rebut) doivent être positives ou nulles.")
        produites = pb + pr
        dispo = (to - ta) / to
        tf = to - ta
        perf = (takt * produites / tf) if tf > 0 and produites > 0 else 0.0
        perf = min(perf, 1.0)
        qual = (pb / produites) if produites > 0 else 0.0
        oee = dispo * perf * qual
        return {"dispo_pct": round(dispo * 100, 2), "perf_pct": round(perf * 100, 2),
                "qual_pct": round(qual * 100, 2), "oee_pct": round(oee * 100, 2),
                "statut": "WORLD_CLASS" if oee >= 0.85 else ("BON" if oee >= 0.65 else ("FAIBLE" if oee >= 0.45 else "CRITIQUE"))}


class MoteurAsset:
    """Score heuristique de triage, non prédictif et à calibrer avec l'entreprise.

    L'intervalle fourni est calendaire entre correctifs, pas un MTBF (heures de fonctionnement
    indisponibles dans le modèle actuel). Ses coefficients sont des règles indicatives locales.
    """

    @staticmethod
    def sante(nb_correctives: int, intervalle_correctif_jours: float, mttr_heures: float) -> dict:
        nb, intervalle, mttr = int(nb_correctives or 0), float(intervalle_correctif_jours or 0), float(mttr_heures or 0)
        score = 100.0
        score -= min(40, nb * 8)                     # fréquence observée, sans probabilité de panne
        if intervalle > 0:
            score -= min(25, max(0, (90 - intervalle) * 0.25))  # proxy calendaire, à contextualiser
        score -= min(20, max(0, (mttr - 4) * 2))     # réparations longues pénalisent
        score = max(0, round(score, 1))
        return {"score_sante": score,
                "statut": "BON" if score >= 75 else ("SURVEILLER" if score >= 50 else "URGENT"),
                "recommandation": ("Maintenance préventive renforcée" if score < 50 else
                                   ("Planifier préventive rapprochée" if score < 75 else "Poursuivre le plan actuel"))}


class MoteurTakt:
    """Takt time = temps disponible / demande client (rythme synchro sur la demande)."""

    @staticmethod
    def takt(temps_ouvert_min: float, demande_pieces: float) -> dict:
        t, d = float(temps_ouvert_min or 0), float(demande_pieces or 0)
        if not (math.isfinite(t) and math.isfinite(d)):
            raise ValueError("Le temps disponible et la demande doivent être finis.")
        if t <= 0:
            raise ValueError("Le temps disponible doit être positif.")
        if d <= 0:
            raise ValueError("La demande doit être positive.")
        return {"takt_min_piece": round(t / d, 2),
                "pieces_capables_jour": round(t / (t / d), 0),
                "formule": "Takt = Temps disponible / Demande client"}


class MoteurCarbone:
    """Intensité carbone (Industrie 5.0 — durabilité). CO2 = kWh × facteur du réseau.
    Le facteur est PARAMÉTRABLE (settings 'facteur_co2_kg_kwh') : la valeur par défaut 0,5
    kgCO2e/kWh est un ORDRE DE GRANDEUR à faire valider par le régisseur (Base Carbone ADEME) —
    le facteur exact du réseau algérien ne peut pas être confirmé par ce logiciel."""

    @staticmethod
    def emissions(kwh: float, facteur_kgco2_kwh: float, gaz_m3: float = 0, facteur_gaz_kgco2_m3: float = 2.0) -> dict:
        k, f, g = float(kwh or 0), float(facteur_kgco2_kwh or 0), float(gaz_m3 or 0)
        fg = float(facteur_gaz_kgco2_m3 or 0)
        if not all(math.isfinite(x) for x in (k, f, g, fg)):
            raise ValueError("Les consommations et facteurs doivent être finis.")
        if k < 0 or f < 0 or g < 0 or fg < 0:
            raise ValueError("Les consommations et facteurs doivent être positifs ou nuls.")
        co2_kwh = k * f
        co2_gaz = g * fg
        return {"co2_electricite_kg": round(co2_kwh, 1), "co2_gaz_kg": round(co2_gaz, 1),
                "co2_total_kg": round(co2_kwh + co2_gaz, 1)}
````

### `app/api.py`

````python
# -*- coding: utf-8 -*-
"""API ISSINDUST-SPI v9.4.0 TAKT : authentification, pilotage, CRUD, moteurs, exports."""
from __future__ import annotations

import csv
import io
import math
import os
import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Request, Response

from .config import Config
from .db import DB
from .engines import (MoteurABC, MoteurAsset, MoteurBATNA, MoteurBreakeven, MoteurCarbone,
                      MoteurCashflow, MoteurEquipement, MoteurFinancier, MoteurKPI,
                      MoteurOEE, MoteurPortfolio, MoteurSensibilite, MoteurTakt, MoteurVerre,
                      run_monte_carlo)
from .models import MODELS
from .security import Security, guard

router = APIRouter(prefix="/api")

MODULE_OF = {name: spec["module"] for name, spec in MODELS.items()}


# ---------- helpers ----------

def current_user(db: DB, request: Request) -> dict | None:
    token = request.cookies.get("issindust_session")
    if not token:
        return None
    rows = db.rows("SELECT s.username, s.expires_at, u.role, u.nom, u.must_change_pwd FROM sessions s JOIN utilisateurs u ON u.username=s.username WHERE s.token=? AND u.actif=1", (token,))
    if not rows:
        return None
    sess = rows[0]
    try:
        exp = datetime.fromisoformat(sess["expires_at"])
        if exp < datetime.utcnow():
            db.execute("DELETE FROM sessions WHERE token=?", (token,))
            return None
    except ValueError:
        return None
    return {"username": sess["username"], "role": sess["role"], "nom": sess["nom"],
            "must_change_pwd": bool(sess["must_change_pwd"])}


def require(db: DB, request: Request, module: str | None = None, perm: str = "can_view",
            allow_locked: bool = False) -> dict:
    user = current_user(db, request)
    if not user:
        raise HTTPException(401, "Non authentifié")
    if user["must_change_pwd"] and not allow_locked:
        raise HTTPException(403, "Changement de mot de passe requis avant toute autre action")
    if module is None or user["role"] == "ADMIN":
        return user
    rows = db.rows("SELECT can_view, can_create, can_edit, can_delete FROM user_permissions WHERE username=? AND module=?", (user["username"], module))
    if not rows or not rows[0][perm]:
        raise HTTPException(403, f"Accès refusé au module {module}")
    return user


def sanitize(model: str, data: dict) -> dict:
    """Whitelist des champs du registre + typage stricte (v9.1 : rejet explicite 400 des
    valeurs non numériques, non finies (nan/inf) et des dates invalides — tests stress)."""
    fields = MODELS[model]["fields"]
    out = {}
    for name, spec in fields.items():
        if name not in data or spec["type"] == "password":
            continue
        val = data[name]
        if spec["type"] == "number" and val not in (None, ""):
            try:
                val = float(val)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Valeur numérique invalide pour « {name} » : {val!r}")
            if not math.isfinite(val):
                raise HTTPException(400, f"Valeur non finie (nan/infini) interdite pour « {name} »")
        if spec["type"] == "date" and val not in (None, ""):
            try:
                date.fromisoformat(str(val))
            except (TypeError, ValueError):
                raise HTTPException(400, f"Date invalide pour « {name} » (format attendu AAAA-MM-JJ) : {val!r}")
        if spec["type"] == "bool" and val not in (None, ""):
            if val in (True, 1, "1", "true", "True"):
                val = 1
            elif val in (False, 0, "0", "false", "False"):
                val = 0
            else:
                raise HTTPException(400, f"Valeur booléenne invalide pour « {name} » : utiliser 0 ou 1.")
        if spec["type"] == "combo" and val not in (None, "") and spec.get("options"):
            if str(val) not in {str(option) for option in spec["options"]}:
                raise HTTPException(400, f"Valeur invalide pour « {name} » : choix admis {', '.join(map(str, spec['options']))}.")
        out[name] = val
    return out


def validate_references(db: DB, model: str, data: dict) -> None:
    """Vérifie les références déclarées avant écriture (SQLite ne les contraint pas)."""
    for name, spec in MODELS[model]["fields"].items():
        value = data.get(name)
        target = spec.get("ref_model")
        if spec.get("type") != "ref" or not target or value in (None, ""):
            continue
        if db.scalar(f"SELECT COUNT(*) FROM {target} WHERE id=?", (str(value),)) == 0:
            raise HTTPException(400, f"Référence invalide pour « {name} » : {value!r} n'existe pas dans {target}.")


def _jours_fenetre(jours: int) -> int:
    """Fenêtre d'analyse bornée : 1..3650 jours (rejet des valeurs non exploitables)."""
    j = int(jours or 0)
    if j < 1 or j > 3650:
        raise HTTPException(400, "Paramètre « jours » invalide : fournir une valeur entre 1 et 3650.")
    return j


def _finite_number(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{label} doit être numérique.")
    if not math.isfinite(number):
        raise HTTPException(400, f"{label} doit être une valeur finie.")
    return number


def _oee_garde(db: DB, model: str, item_id, data: dict) -> None:
    """v9.1 : validation métier des relevés OEE À L'ÉCRITURE (create/update).
    Auparavant, un relevé incohérent (arrêts > temps ouvert, pièces négatives) était
    accepté silencieusement avec un OEE NULL — faussant les moyennes d'atelier."""
    if model != "oee_logs":
        return
    keys = ("temps_ouvert_min", "temps_arret_min", "takt_theorique_min", "pieces_bonnes", "pieces_rebut")
    cur = db.rows("SELECT * FROM oee_logs WHERE id=?", (str(item_id),)) if item_id else []
    base = cur[0] if cur else {}
    vals = [data.get(k, base.get(k)) for k in keys]
    if any(v is None or v == "" for v in vals):
        return  # saisie incomplète : le calcul auto sera tenté en _after_write
    try:
        MoteurOEE.from_log(*vals)
    except ValueError as e:
        raise HTTPException(400, f"Relevé OEE refusé : {e}")


def _energy_garde(model: str, data: dict) -> None:
    """Relevés d'énergie négatifs refusés à l'écriture (kwh/gaz/m² ≥ 0)."""
    if model != "energy_readings":
        return
    for k in ("kwh", "m2_produits", "gaz_m3"):
        v = data.get(k)
        if v is not None and v != "" and float(v) < 0:
            raise HTTPException(400, f"Relevé d'énergie refusé : « {k} » doit être positif ou nul.")


def _stock_garde(db: DB, model: str, data: dict) -> None:
    """Empêche les mouvements négatifs et les sorties qui créeraient un stock négatif."""
    if model != "mouvements_stock":
        return
    quantity = float(data.get("quantite", 0) or 0)
    if quantity < 0:
        raise HTTPException(400, "Mouvement de stock refusé : la quantité doit être positive ou nulle.")
    kind = data.get("type_mouvement")
    if kind in ("SORTIE", "AJUSTEMENT-"):
        article_id = data.get("article_id")
        if not article_id:
            return
        current = float(db.scalar("SELECT COALESCE(stock_actuel,0) FROM articles WHERE id=?", (str(article_id),)) or 0)
        if quantity > current:
            raise HTTPException(409, f"Stock insuffisant : disponible {current:g}, sortie demandée {quantity:g}.")


def _invoice_totals_garde(db: DB, item_id: str, data: dict, *, creating: bool = False) -> None:
    """Les trois montants d'une facture doivent être cohérents avant publication."""
    keys = ("montant_ht", "montant_tva", "montant_ttc")
    base = {}
    if not creating:
        rows = db.rows("SELECT montant_ht, montant_tva, montant_ttc, statut FROM factures WHERE id=?", (item_id,))
        if rows:
            base = rows[0]
    values = {key: data.get(key, base.get(key)) for key in keys}
    present = [v is not None and v != "" for v in values.values()]
    status = data.get("statut", base.get("statut"))
    posted = status in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD")
    if any(present) and not all(present):
        raise HTTPException(400, "Facture : fournir les trois montants HT, TVA et TTC ensemble.")
    if posted and not all(present):
        raise HTTPException(400, "Émission refusée : renseigner les montants ou les lignes de facture avant comptabilisation.")
    if all(present):
        ht, tva, ttc = (float(values[key]) for key in keys)
        if not math.isclose(round(ht + tva, 2), round(ttc, 2), abs_tol=0.01):
            raise HTTPException(400, "Facture incohérente : le montant TTC doit être égal à HT + TVA.")


def _invoice_transition_garde(db: DB, item_id: str, data: dict) -> None:
    """Les factures comptabilisées s'annulent par contrepassation, jamais par retour en brouillon."""
    next_status = data.get("statut")
    row = db.rows("SELECT statut FROM factures WHERE id=?", (item_id,))
    if not row:
        return
    posted = ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD")
    current = row[0]["statut"]
    if current == "ANNULÉE" and any(k not in ("observations", "statut") for k in data):
        raise HTTPException(409, "Facture annulée : données comptables figées; seule une note peut être modifiée.")
    if next_status is None:
        return
    if current in posted and next_status not in posted and next_status != "ANNULÉE":
        raise HTTPException(409, "Facture comptabilisée : retour en brouillon interdit. Utilisez ANNULÉE pour conserver une contrepassation.")
    if current == "ANNULÉE" and next_status in posted:
        raise HTTPException(409, "Facture annulée irréversible : créez une nouvelle facture plutôt que de réactiver l'écriture.")


def _training_action_close_garde(db: DB, model: str, item_id: str, data: dict) -> None:
    """Une formation réalisée doit conserver date et évaluation humaine, sans promotion automatique."""
    if model != "training_actions":
        return
    current = db.rows("SELECT * FROM training_actions WHERE id=?", (str(item_id),)) if item_id else []
    previous_status = current[0].get("statut") if current else None
    next_status = data.get("statut", previous_status)
    if previous_status == "TERMINE" and next_status != "TERMINE":
        raise HTTPException(409, "Action de formation terminée immuable; créez une action de suivi pour compléter le parcours.")
    if next_status != "TERMINE":
        return
    merged = {**(current[0] if current else {}), **data}
    if not str(merged.get("date_realisee") or "").strip() or not str(merged.get("preuve") or "").strip():
        raise HTTPException(400, "Clôture refusée : renseigner la date réalisée et une preuve d'évaluation.")
    if merged.get("resultat") in (None, "", "A_EVALUER"):
        raise HTTPException(400, "Clôture refusée : saisir le résultat de l'évaluation humaine.")


def _delete_garde(db: DB, model: str, item_id: str) -> None:
    """Préserve la traçabilité comptable, stock et maintenance."""
    if model == "maintenance_work_orders":
        raise HTTPException(409, "Ordre de travail tracé : suppression interdite. Annulez-le et ajoutez une note de justification.")
    if model == "training_actions" and db.scalar("SELECT statut FROM training_actions WHERE id=?", (str(item_id),)) == "TERMINE":
        raise HTTPException(409, "Action de formation réalisée : suppression interdite pour préserver la preuve et l'historique.")
    if model == "factures":
        n = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
        if n:
            raise HTTPException(409, "Facture comptabilisée : suppression interdite pour préserver le journal. Passez son statut à ANNULÉE.")
    if model == "mouvements_stock":
        raise HTTPException(409, "Mouvement de stock tracé : suppression interdite. Enregistrez un mouvement inverse pour corriger le stock.")
    if model == "countermeasures" and item_id:
        rows = db.rows("SELECT ref_origine FROM countermeasures WHERE id=?", (item_id,))
        if rows:
            nc = db.rows("SELECT statut, resultat FROM quality_controls WHERE id=?", (str(rows[0]["ref_origine"]),))
            if nc and nc[0]["statut"] == "CLOS" and nc[0]["resultat"] == "NON_CONFORME":
                raise HTTPException(409, "Contre-mesure rattachée à une non-conformité close : suppression interdite (preuve d'action).")


# ---------- auth ----------

@router.post("/auth/login")
def login(payload: dict, response: Response, request: Request):
    db: DB = request.app.state.db
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""
    remaining = guard.is_locked(username)
    if remaining:
        db.log(username or "?", "LOGIN_VERROUILLE", details=f"{remaining}s restantes")
        raise HTTPException(429, f"Compte temporairement verrouillé. Réessayez dans {remaining // 60 + 1} min.")
    rows = db.rows("SELECT username, password_hash, role, nom, must_change_pwd FROM utilisateurs WHERE username=? AND actif=1", (username,))
    if not rows or not Security.verify_password(password, rows[0]["password_hash"]):
        guard.record_failure(username)
        db.log(username or "?", "LOGIN_ECHEC")
        raise HTTPException(401, "Identifiants invalides")  # message unique : pas d'énumération de comptes
    guard.reset(username)
    u = rows[0]
    token = Security.new_session_token()
    expires = (datetime.utcnow().replace(microsecond=0).__str__())
    from datetime import timedelta
    expires = (datetime.utcnow() + timedelta(hours=Config.SESSION_TTL_HOURS)).isoformat()
    db.execute("INSERT INTO sessions (token, username, expires_at) VALUES (?,?,?)", (token, u["username"], expires))
    db.log(u["username"], "LOGIN_OK")
    response.set_cookie("issindust_session", token, httponly=True, samesite="strict")
    return {"username": u["username"], "role": u["role"], "nom": u["nom"], "must_change_pwd": bool(u["must_change_pwd"])}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    db: DB = request.app.state.db
    token = request.cookies.get("issindust_session")
    if token:
        db.execute("DELETE FROM sessions WHERE token=?", (token,))
    response.delete_cookie("issindust_session")
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    db: DB = request.app.state.db
    user = require(db, request, allow_locked=True)
    perms = db.rows("SELECT module, can_view, can_create, can_edit, can_delete FROM user_permissions WHERE username=?", (user["username"],))
    settings = {r["key"]: r["value"] for r in db.rows("SELECT key, value FROM settings")}
    return {"user": user, "permissions": perms, "settings": settings, "version": Config.VERSION, "codename": Config.CODENAME}


@router.post("/auth/change-password")
def change_password(payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, allow_locked=True)
    new = payload.get("new_password") or ""
    err = Security.policy_error(new, user["username"])
    if err:
        raise HTTPException(400, err)
    rows = db.rows("SELECT password_hash FROM utilisateurs WHERE username=?", (user["username"],))
    if not Security.verify_password(payload.get("old_password") or "", rows[0]["password_hash"]):
        raise HTTPException(403, "Ancien mot de passe incorrect")
    db.execute("UPDATE utilisateurs SET password_hash=?, must_change_pwd=0 WHERE username=?",
               (Security.hash_password(new), user["username"]))
    db.log(user["username"], "CHANGE_PWD")
    return {"ok": True}


# ---------- registry ----------

@router.get("/models")
def models(request: Request):
    db: DB = request.app.state.db
    require(db, request)
    return MODELS


# ---------- finance ----------

@router.get("/finance/plan")
def finance_plan(request: Request):
    db: DB = request.app.state.db
    require(db, request, "finance")
    return {"plan": db.rows("SELECT * FROM plan_financier ORDER BY annee"),
            "journal": db.rows("SELECT * FROM journal_entries ORDER BY id DESC LIMIT 50")}


@router.get("/finance/kpis")
def finance_kpis(request: Request):
    """Tableau de bord de gestion (ratios standard, formules exposées pour audit ISO)."""
    db: DB = request.app.state.db
    require(db, request, "finance")
    ca = db.scalar("SELECT COALESCE(SUM(montant_ht),0) FROM factures WHERE statut NOT IN ('ANNULÉE','BROUILLON')") or 0
    encaisse = db.scalar("SELECT COALESCE(SUM(montant_paye),0) FROM factures") or 0
    creances = max(0.0, float(ca) - float(encaisse))
    dettes = db.scalar("SELECT COALESCE(SUM(solde_restant),0) FROM fournisseurs WHERE solde_restant>0") or 0
    valeur_stock = db.scalar("SELECT COALESCE(SUM(stock_actuel*prix_achat),0) FROM articles WHERE actif=1") or 0
    nb_articles = db.scalar("SELECT COUNT(*) FROM articles WHERE actif=1") or 0
    articles_ok = db.scalar("SELECT COUNT(*) FROM articles WHERE actif=1 AND (stock_min<=0 OR stock_actuel>stock_min)") or 0
    nc = db.scalar("SELECT COUNT(*) FROM quality_controls") or 0
    nc_ko = db.scalar("SELECT COUNT(*) FROM quality_controls WHERE resultat='NON_CONFORME'") or 0
    annee = date.today().year
    plan = db.rows("SELECT ca_ht, resultat_net FROM plan_financier WHERE annee=?", (annee,))
    ca_cible = float(plan[0]["ca_ht"]) if plan else 0.0
    kpis = [
        {"kpi": "CA facturé (HT)", "valeur": round(ca, 2), "unite": "DA", "cible": ca_cible,
         "formule": "Σ montant_ht factures (hors ANNULÉE/BROUILLON)"},
        {"kpi": "Taux de recouvrement", "valeur": MoteurKPI.taux_recouvrement(encaisse, ca), "unite": "%",
         "cible": 90.0, "formule": "Encaissé / CA facturé × 100"},
        {"kpi": "DSO (délai clients)", "valeur": MoteurKPI.dso(creances, ca), "unite": "jours",
         "cible": 45.0, "formule": "Créances / CA × 365"},
        {"kpi": "Créances clients", "valeur": round(creances, 2), "unite": "DA", "cible": 0.0,
         "formule": "CA facturé - Encaissé (≥ 0)"},
        {"kpi": "Dettes fournisseurs", "valeur": round(dettes, 2), "unite": "DA", "cible": None,
         "formule": "Σ solde_restant fournisseurs"},
        {"kpi": "BFR (approx.)", "valeur": MoteurKPI.bfr(creances, valeur_stock, dettes), "unite": "DA",
         "cible": None, "formule": "Créances + Stocks - Dettes fournisseurs"},
        {"kpi": "Valeur du stock", "valeur": round(valeur_stock, 2), "unite": "DA", "cible": None,
         "formule": "Σ stock_actuel × prix_achat (articles actifs)"},
        {"kpi": "Taux de service stock", "valeur": round(articles_ok / nb_articles * 100, 1) if nb_articles else None,
         "unite": "%", "cible": 95.0, "formule": "Articles au-dessus du minimum / articles actifs × 100"},
        {"kpi": "Taux de non-conformité", "valeur": round(nc_ko / nc * 100, 1) if nc else None,
         "unite": "%", "cible": 2.0, "formule": "CQ NON_CONFORME / contrôles × 100"},
    ]
    return {"annee": annee, "kpis": kpis}


@router.get("/finance/breakeven")
def finance_breakeven(request: Request, charges_fixes: float = 0, ca: float = 0, couts_variables: float = 0):
    """Seuil de rentabilité : CA* = CF / TMSVC. Valeurs par défaut = dernière année du plan."""
    db: DB = request.app.state.db
    require(db, request, "finance")
    if charges_fixes <= 0 or ca <= 0:
        row = db.rows("SELECT * FROM plan_financier ORDER BY annee DESC LIMIT 1")
        if not row:
            raise HTTPException(400, "Fournissez charges_fixes, ca et couts_variables (aucun plan financier disponible)")
        ebitda = float(row[0]["ebitda"] or 0)
        ca = ca or float(row[0]["ca_ht"] or 0)
        charges_fixes = charges_fixes or max(0.0, -ebitda) + (ebitda if ebitda > 0 else 0)
        charges_fixes = charges_fixes or 799000  # BEP annuel du plan (799 000 DA/an)
        couts_variables = couts_variables or round(ca * (1 - float(row[0]["marge_brute_pct"] or 72) / 100), 2)
    try:
        return MoteurBreakeven.seuil(charges_fixes, ca, couts_variables)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/finance/tornado")
def finance_tornado(payload: dict, request: Request):
    """Analyse de sensibilité (Tornado) : facteurs classés par impact sur le résultat."""
    db: DB = request.app.state.db
    require(db, request, "finance")
    ca = payload.get("ca")
    if ca is not None:
        try:
            ca = float(ca)
        except (TypeError, ValueError):
            raise HTTPException(400, "CA numérique attendu.")
        if ca <= 0:
            raise HTTPException(400, "Le CA doit être strictement positif.")
    if not ca:
        row = db.rows("SELECT ca_ht FROM plan_financier ORDER BY annee LIMIT 1")
        ca = float(row[0]["ca_ht"]) if row else 0
    tm = payload.get("taux_marge_pct")
    tm = 25 if tm is None else tm
    cf = payload.get("charges_fixes")
    cf = 60000 * 12 if cf is None else cf
    try:
        facteurs = MoteurSensibilite.tornado(ca, tm, cf, payload.get("variations"))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, f"Paramètres Tornado invalides : {e}")
    return {"ca": ca, "resultat_base": round(ca * tm / 100 - cf, 2),
            "facteurs": facteurs}


# ---------- dashboard ----------

@router.get("/dashboard/summary")
def dashboard(request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "dashboard")
    ca = db.scalar("SELECT COALESCE(SUM(montant_ttc),0) FROM factures WHERE statut NOT IN ('ANNULÉE','BROUILLON')") or 0
    enc = db.scalar("SELECT COALESCE(SUM(montant_paye),0) FROM factures") or 0
    dettes = db.scalar("SELECT COALESCE(SUM(solde_restant),0) FROM fournisseurs WHERE solde_restant>0") or 0
    stocks_crit = db.scalar("SELECT COUNT(*) FROM articles WHERE actif=1 AND stock_min>0 AND stock_actuel<=stock_min") or 0
    risques_crit = db.scalar("SELECT COUNT(*) FROM risques WHERE score>=15 AND statut!='Clos'") or 0
    impayes = db.scalar("SELECT COUNT(*) FROM factures WHERE statut IN ('ÉMISE','PARTIELLEMENT_PAYÉE','EN_RETARD')") or 0
    of_ouverts = db.scalar("SELECT COUNT(*) FROM ordres_fabrication WHERE statut IN ('BROUILLON','LANCÉ','EN_COURS')") or 0
    nc_ouvertes = db.scalar("SELECT COUNT(*) FROM quality_controls WHERE resultat='NON_CONFORME'") or 0
    andon_rouges = db.scalar("SELECT COUNT(*) FROM andon_signals WHERE niveau='ROUGE' AND COALESCE(statut,'OUVERT') != 'RESOLU'") or 0
    oee_moyen = db.scalar("SELECT AVG(oee_pct) FROM oee_logs WHERE date_releve >= date('now','-30 days')")
    capa = db.rows("SELECT atelier, cap_nominale, hara_hachi_bu, unite FROM capacites_ateliers ORDER BY atelier")
    projets = db.rows("SELECT titre, date_debut, date_fin, progress_pct, statut FROM project_milestones ORDER BY date_debut")
    recent = db.rows("SELECT ts, user, action, entity, entity_id FROM logs ORDER BY id DESC LIMIT 12")
    j = db.rows("SELECT action, COUNT(*) n FROM logs WHERE ts >= date('now','-7 days') GROUP BY action ORDER BY n DESC LIMIT 6")
    return {"ca_facture": ca, "encaisse": enc, "creances": round(ca - enc, 2), "dettes_fournisseurs": dettes,
            "stocks_critiques": stocks_crit, "risques_critiques": risques_crit, "factures_impayees": impayes,
            "of_ouverts": of_ouverts, "non_conformites": nc_ouvertes, "capacites": capa,
            "andon_rouges": andon_rouges,
            "oee_moyen_30j": round(oee_moyen, 1) if oee_moyen is not None else None,
            "jalons": projets, "activite_recente": recent, "activite_7j": j}


@router.get("/management/daily")
def management_daily(request: Request):
    """Revue quotidienne SQCDP: alertes factuelles, priorité, responsable suggéré et lien d'action.

    Les seuils sont des règles d'exploitation explicites; ce n'est pas une certification,
    ni un diagnostic prédictif. Les éléments sans saisie sont signalés comme données manquantes.
    """
    db: DB = request.app.state.db
    require(db, request, "dashboard")
    active_andons = db.rows("SELECT id, atelier, niveau, motif, date_signal, signal_par FROM andon_signals "
                            "WHERE COALESCE(statut,'OUVERT')!='RESOLU' ORDER BY "
                            "CASE niveau WHEN 'ROUGE' THEN 4 WHEN 'ORANGE' THEN 3 WHEN 'JAUNE' THEN 2 ELSE 1 END DESC, date_signal")
    stock_low = db.rows("SELECT id, designation, stock_actuel, stock_min, unite FROM articles "
                        "WHERE actif=1 AND stock_min>0 AND COALESCE(stock_actuel,0)<=stock_min ORDER BY stock_actuel-stock_min")
    nc_open = db.rows("SELECT id, reference, atelier, defaut, statut, date_controle FROM quality_controls "
                      "WHERE resultat='NON_CONFORME' AND COALESCE(statut,'OUVERT')!='CLOS' ORDER BY date_controle")
    hse_open = db.rows("SELECT id, date_event, atelier, type_event, gravite, description, mesure_immediate, responsable "
                       "FROM safety_events WHERE COALESCE(statut,'OUVERT')!='CLOS' ORDER BY "
                       "CASE gravite WHEN 'CRITIQUE' THEN 4 WHEN 'GRAVE' THEN 3 WHEN 'MODÉRÉE' THEN 2 ELSE 1 END DESC, date_event")
    kaizen_losses = db.rows("SELECT id, categorie_perte, description, cout_estime, responsable FROM l99_actions "
                            "WHERE COALESCE(statut,'OUVERT')!='CLOS' AND COALESCE(cout_estime,0)>0 ORDER BY cout_estime DESC")
    late_of = db.rows("SELECT id, designation, atelier, date_livraison_prevue, statut FROM ordres_fabrication "
                      "WHERE date_livraison_prevue < date('now') AND statut!='TERMINÉ' ORDER BY date_livraison_prevue")
    high_risks = db.rows("SELECT id, description, score, plan_mitigation FROM risques WHERE score>=15 AND statut!='Clos' ORDER BY score DESC")
    training_overdue = db.rows("SELECT id, operateur, atelier, competence, date_prevue, responsable "
                               "FROM training_actions WHERE statut IN ('PLANIFIE','EN_COURS') AND date_prevue<date('now') "
                               "ORDER BY date_prevue, atelier, operateur")
    maintenance_attention = db.rows("SELECT w.id, w.equipement_id, w.priorite, w.date_prevue, w.statut, w.symptome, e.designation "
                                     "FROM maintenance_work_orders w JOIN equipements e ON e.id=w.equipement_id "
                                     "WHERE w.statut NOT IN ('TERMINE','ANNULE') AND (w.priorite='P1' OR w.date_prevue<date('now')) "
                                     "ORDER BY CASE w.priorite WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END, w.date_prevue")
    oee = db.scalar("SELECT AVG(oee_pct) FROM oee_logs WHERE date_releve>=date('now','-30 days')")
    open_of = db.scalar("SELECT COUNT(*) FROM ordres_fabrication WHERE statut IN ('BROUILLON','LANCÉ','EN_COURS')") or 0
    invoice_receivables = db.scalar("SELECT COALESCE(SUM(MAX(0,montant_ttc-COALESCE(montant_paye,0))),0) FROM factures "
                                    "WHERE statut IN ('ÉMISE','PARTIELLEMENT_PAYÉE','EN_RETARD')") or 0
    actions = []
    if active_andons:
        for signal in active_andons:
            actions.append({"priorite": "P1" if signal["niveau"] == "ROUGE" else "P2" if signal["niveau"] == "ORANGE" else "P3",
                            "categorie": "SÉCURITÉ / QUALITÉ / DÉLAI", "titre": f"Andon {signal['niveau']} — {signal['atelier']}",
                            "detail": signal["motif"], "prochaine_action": "Affecter un responsable, sécuriser le poste et consigner la contre-mesure.",
                            "responsable": signal["signal_par"], "route": "m/andon_signals", "id": signal["id"]})
    if nc_open:
        for nc in nc_open:
            actions.append({"priorite": "P1", "categorie": "QUALITÉ", "titre": f"NC ouverte — {nc['reference'] or nc['id']}",
                            "detail": nc["defaut"] or f"Atelier {nc['atelier'] or 'non renseigné'} · statut {nc['statut'] or 'OUVERT'}",
                            "prochaine_action": "Documenter cause racine et contre-mesure; clôture soumise à preuve.",
                            "responsable": None, "route": "m/quality_controls", "id": nc["id"]})
    if hse_open:
        for event in hse_open:
            priority = "P1" if event["gravite"] in ("CRITIQUE", "GRAVE") else "P2"
            actions.append({"priorite": priority, "categorie": "SÉCURITÉ / HSE",
                            "titre": f"Événement {event['type_event']} — {event['gravite']}",
                            "detail": f"{event['atelier'] or 'Atelier non précisé'} · {event['description']} · mesure immédiate : {event['mesure_immediate'] or 'à renseigner'}",
                            "prochaine_action": "Confirmer la mise en sécurité sur le terrain, affecter le suivi et documenter la prévention.",
                            "responsable": event["responsable"], "route": "m/safety_events", "id": event["id"]})
    if kaizen_losses:
        for loss in kaizen_losses:
            actions.append({"priorite": "P2", "categorie": "KAIZEN / PERTES",
                            "titre": loss["description"] or "Perte à analyser",
                            "detail": f"Coût estimé {loss['cout_estime']} DZD · catégorie {loss['categorie_perte'] or 'à qualifier'}",
                            "prochaine_action": "Valider l'estimation, rechercher la cause racine et définir une contre-mesure mesurable.",
                            "responsable": loss["responsable"], "route": "m/l99_actions", "id": loss["id"]})
    if late_of:
        for order in late_of:
            actions.append({"priorite": "P1", "categorie": "DÉLAI CLIENT", "titre": f"OF en retard — {order['id']}",
                            "detail": f"Échéance {order['date_livraison_prevue']} · {order['designation'] or ''}",
                            "prochaine_action": "Replanifier la capacité, identifier le goulot et informer le commercial.",
                            "responsable": None, "route": "m/ordres_fabrication", "id": order["id"]})
    if stock_low:
        for item in stock_low:
            actions.append({"priorite": "P1" if float(item["stock_actuel"] or 0) <= 0 else "P2", "categorie": "APPROVISIONNEMENT",
                            "titre": f"Stock sous seuil — {item['designation']}",
                            "detail": f"Disponible {item['stock_actuel'] or 0:g} {item['unite'] or ''} · mini {item['stock_min']:g}",
                            "prochaine_action": "Vérifier les besoins OF et déclencher une revue de réapprovisionnement.",
                            "responsable": None, "route": "m/articles", "id": item["id"]})
    if high_risks:
        for risk in high_risks:
            actions.append({"priorite": "P2", "categorie": "RISQUE", "titre": f"Risque élevé — {risk['description']}",
                            "detail": f"Score P×I {risk['score']}", "prochaine_action": risk["plan_mitigation"] or "Nommer un propriétaire et définir une mitigation mesurable.",
                            "responsable": None, "route": "m/risques", "id": risk["id"]})
    if maintenance_attention:
        for order in maintenance_attention:
            actions.append({"priorite": "P1" if order["priorite"] == "P1" else "P2",
                            "categorie": "MAINTENANCE", "titre": f"OT maintenance en retard — {order['id']}",
                            "detail": f"{order['designation']} · {order['symptome']} · échéance {order['date_prevue']}",
                            "prochaine_action": "Confirmer l'état machine, le risque d'impact et la nouvelle date avec le responsable maintenance.",
                            "responsable": None, "route": "m/maintenance_work_orders", "id": order["id"]})
    if training_overdue:
        for training in training_overdue:
            actions.append({"priorite": "P3", "categorie": "PERSONNES / FORMATION",
                            "titre": f"Action de formation échue — {training['competence']}",
                            "detail": f"{training['operateur']} · {training['atelier'] or 'atelier non précisé'} · échéance {training['date_prevue']}",
                            "prochaine_action": "Replanifier avec la personne et son tuteur; ne pas conclure à une compétence acquise sans évaluation.",
                            "responsable": training["responsable"], "route": "m/training_actions", "id": training["id"]})
    priority_order = {"P1": 1, "P2": 2, "P3": 3}
    actions.sort(key=lambda action: priority_order[action["priorite"]])
    data_gaps = []
    if oee is None:
        data_gaps.append({"domaine": "Production", "message": "Aucun relevé OEE sur 30 jours.", "route": "m/oee_logs"})
    if db.scalar("SELECT COUNT(*) FROM energy_readings WHERE date_releve>=date('now','-30 days')") == 0:
        data_gaps.append({"domaine": "Énergie", "message": "Aucun relevé énergétique sur 30 jours.", "route": "m/energy_readings"})
    if db.scalar("SELECT COUNT(*) FROM skills_matrix") == 0:
        data_gaps.append({"domaine": "Compétences", "message": "Matrice opérateurs non renseignée.", "route": "m/skills_matrix"})
    summary = {"andon_actifs": len(active_andons), "nc_ouvertes": len(nc_open), "evenements_hse_ouverts": len(hse_open),
               "pertes_kaizen_ouvertes": len(kaizen_losses), "ordres_maintenance_a_traiter": len(maintenance_attention),
               "formations_en_retard": len(training_overdue),
               "of_en_retard": len(late_of),
               "stocks_sous_seuil": len(stock_low), "risques_eleves": len(high_risks), "of_ouverts": open_of,
               "creances_dzd": round(float(invoice_receivables), 2), "oee_30j_pct": round(oee, 1) if oee is not None else None}
    return {"date": datetime.now().astimezone().isoformat(timespec="minutes"), "cadence": "REVUE QUOTIDIENNE",
            "summary": summary, "actions": actions, "lacunes_de_donnees": data_gaps,
            "note": "Aide au pilotage basée sur les enregistrements présents; vérifier la source avant décision opérationnelle."}


@router.get("/management/scorecard")
def management_scorecard(request: Request, jours: int = 30):
    """Carte de performance équilibrée: finance, flux industriel, qualité, humain, durabilité, OKR."""
    db: DB = request.app.state.db
    require(db, request, "dashboard")
    jours = _jours_fenetre(jours)
    invoice_period = (f"-{jours} days",)
    ca = float(db.scalar("SELECT COALESCE(SUM(montant_ht),0) FROM factures "
                         "WHERE statut NOT IN ('ANNULÉE','BROUILLON') AND date_facture>=date('now', ?) AND date_facture<=date('now')",
                         invoice_period) or 0)
    ca_ttc = float(db.scalar("SELECT COALESCE(SUM(montant_ttc),0) FROM factures "
                             "WHERE statut NOT IN ('ANNULÉE','BROUILLON') AND date_facture>=date('now', ?) AND date_facture<=date('now')",
                             invoice_period) or 0)
    encaisse = float(db.scalar("SELECT COALESCE(SUM(montant_paye),0) FROM factures "
                               "WHERE statut NOT IN ('ANNULÉE','BROUILLON') AND date_facture>=date('now', ?) AND date_facture<=date('now')",
                               invoice_period) or 0)
    recouvrement = round(encaisse / ca_ttc * 100, 1) if ca_ttc > 0 else None
    oee_rows = db.rows("SELECT atelier, COUNT(*) n, AVG(oee_pct) valeur FROM oee_logs "
                       "WHERE date_releve>=date('now', ?) GROUP BY atelier ORDER BY atelier", (f"-{jours} days",))
    oee_total_n = sum(int(row["n"] or 0) for row in oee_rows)
    oee_avg = (sum(float(row["valeur"] or 0) * int(row["n"] or 0) for row in oee_rows) / oee_total_n) if oee_total_n else None
    ncs = int(db.scalar("SELECT COUNT(*) FROM quality_controls WHERE date_controle>=date('now', ?)", (f"-{jours} days",)) or 0)
    nc_bad = int(db.scalar("SELECT COUNT(*) FROM quality_controls WHERE date_controle>=date('now', ?) AND resultat='NON_CONFORME'", (f"-{jours} days",)) or 0)
    nc_pct = round(nc_bad / ncs * 100, 1) if ncs else None
    people = int(db.scalar("SELECT COUNT(DISTINCT operateur) FROM skills_matrix") or 0)
    training = int(db.scalar("SELECT COUNT(*) FROM skills_matrix WHERE besoin_formation=1") or 0)
    factor = _finite_number(db.scalar("SELECT value FROM settings WHERE key='facteur_co2_kg_kwh'") or 0.5, "facteur_co2_kg_kwh")
    energy_rows = db.rows("SELECT COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(gaz_m3),0) gaz, COALESCE(SUM(m2_produits),0) m2 "
                          "FROM energy_readings WHERE date_releve>=date('now', ?)", (f"-{jours} days",))
    energy = energy_rows[0]
    co2 = MoteurCarbone.emissions(max(0, float(energy["kwh"] or 0)), max(0, factor), max(0, float(energy["gaz"] or 0)))
    intensity = round(co2["co2_total_kg"] / float(energy["m2"]), 3) if float(energy["m2"] or 0) > 0 else None
    metrics = [
        {"axe": "FINANCE", "indicateur": f"CA facturé HT ({jours} j)", "valeur": round(ca, 2), "unite": "DZD", "cible": None,
         "formule": "Σ HT des factures datées dans la fenêtre, hors brouillon/annulées", "source": "Date facture", "etat": "MESURÉ"},
        {"axe": "FINANCE", "indicateur": "Recouvrement enregistré — factures période", "valeur": recouvrement, "unite": "%", "cible": None,
         "formule": "Montant payé saisi / TTC des factures émises dans la fenêtre × 100; date de paiement distincte non disponible",
         "source": "Factures de la période", "etat": "MESURÉ" if recouvrement is not None else "DONNÉE INSUFFISANTE"},
        {"axe": "FLUX INDUSTRIEL", "indicateur": f"OEE / TRS ({jours} j)", "valeur": round(oee_avg, 1) if oee_avg is not None else None,
         "unite": "%", "cible": 85.0, "formule": "Disponibilité × Performance × Qualité; référence usuelle, pas une garantie universelle",
         "source": "Relevés OEE", "etat": "MESURÉ" if oee_avg is not None else "DONNÉE INSUFFISANTE"},
        {"axe": "QUALITÉ", "indicateur": "Taux de NC", "valeur": nc_pct, "unite": "%", "cible": None,
         "formule": "Contrôles NON_CONFORME / contrôles enregistrés × 100", "source": "Contrôles qualité", "etat": "MESURÉ" if nc_pct is not None else "DONNÉE INSUFFISANTE"},
        {"axe": "HUMAIN", "indicateur": "Opérateurs cartographiés", "valeur": people, "unite": "personnes", "cible": None,
         "formule": "Nombre distinct dans la matrice de compétences", "source": "Matrice compétences", "etat": "MESURÉ" if people else "DONNÉE INSUFFISANTE"},
        {"axe": "HUMAIN", "indicateur": "Besoins de formation déclarés", "valeur": training, "unite": "compétences", "cible": None,
         "formule": "Lignes avec besoin_formation=1", "source": "Matrice compétences", "etat": "MESURÉ"},
        {"axe": "DURABILITÉ", "indicateur": "Intensité carbone énergie", "valeur": intensity, "unite": "kgCO₂e/m²", "cible": None,
         "formule": "(kWh × facteur paramétré + gaz × facteur gaz) / m²", "source": f"Énergie; facteur réseau {factor:g} kgCO₂e/kWh (à valider)",
         "etat": "MESURÉ" if intensity is not None else "DONNÉE INSUFFISANTE"},
    ]
    objectives = db.rows("SELECT id, axe, objectif, indicateur, valeur_initiale, valeur_cible, valeur_actuelle, unite, date_echeance, responsable, cadence_revue, statut, preuve "
                         "FROM strategic_objectives WHERE COALESCE(statut,'') NOT IN ('ATTEINT','ABANDONNÉ') ORDER BY date_echeance, id")
    for goal in objectives:
        start, target, actual = goal["valeur_initiale"], goal["valeur_cible"], goal["valeur_actuelle"]
        progress = None
        if start is not None and target is not None and actual is not None and float(target) != float(start):
            progress = round((float(actual) - float(start)) / (float(target) - float(start)) * 100, 1)
        goal["progression_pct"] = progress
        goal["source_valeur_actuelle"] = "Saisie responsable — à vérifier contre la preuve" if actual is not None else "Valeur actuelle à renseigner"
    return {"periode_jours": jours, "metrics": metrics, "objectifs_actifs": objectives,
            "objectifs_en_retard": sum(1 for g in objectives if g["date_echeance"] and g["date_echeance"] < date.today().isoformat() and g["statut"] != "ABANDONNÉ"),
            "principes": ["Aucun objectif d'entreprise n'est présumé: définir les cibles avec les responsables.",
                          "OEE 85 % est une référence industrielle usuelle, à contextualiser par atelier et mix produit.",
                          "Les KPI reflètent les données saisies; ils ne constituent ni certification, ni avis comptable/fiscal."]}


# ---------- moteurs / calculs ----------

@router.post("/compute/cutting")
def compute_cutting(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    try:
        return MoteurVerre.plan_stats(payload.get("largeur_feuille_mm", 0), payload.get("hauteur_feuille_mm", 0),
                                      payload.get("pieces") or [], payload.get("cout_m2", 0), payload.get("marge_pct", 35))
    except (ValueError, TypeError, KeyError) as e:
        raise HTTPException(400, f"Plan de découpe invalide : {e}")


@router.post("/compute/equipment-score")
def compute_equipment_score(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "equipements")
    return MoteurEquipement.score_offres(payload.get("offres", []))


@router.post("/compute/batna")
def compute_batna(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "achats")
    # v9.1 : rejet explicite des valeurs nulles/non numériques/hors échelle (0..5)
    critères = {}
    for k in MoteurBATNA.WEIGHTS:
        v = payload.get(k, 3)
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise HTTPException(400, f"Critère BATNA « {k} » : valeur numérique attendue (échelle 0-5).")
        if not (0 <= v <= 5):
            raise HTTPException(400, f"Critère BATNA « {k} » : {v} hors échelle (0-5).")
        critères[k] = v
    s = MoteurBATNA.score(**critères)
    return {"score": s, "decision": MoteurBATNA.decision(s)}


@router.post("/compute/portfolio")
def compute_portfolio(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "finance")
    weights = MoteurPortfolio.optimiser(payload.get("fournisseurs", []))
    return [{"fournisseur": f.get("nom", f"F{i+1}"), "poids": round(w, 4)} for i, (f, w) in enumerate(zip(payload.get("fournisseurs", []), weights))]


@router.post("/compute/abc")
def compute_abc(request: Request):
    db: DB = request.app.state.db
    require(db, request, "stocks")
    rows = db.rows("SELECT id, stock_actuel, prix_achat FROM articles WHERE actif=1")
    classes = MoteurABC.classifier([(r["id"], float(r["stock_actuel"] or 0) * float(r["prix_achat"] or 0)) for r in rows])
    return {"classes": classes, "detail": [{"id": r["id"], "classe": classes.get(r["id"])} for r in rows]}


@router.post("/compute/montecarlo")
def compute_montecarlo(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "finance")
    # v9.1 : bornage des itérations (protection mémoire/proc — la machine cible est un HP 340 G1)
    try:
        it = int(payload.get("iterations", 2000) or 2000)
    except (TypeError, ValueError):
        raise HTTPException(400, "« iterations » doit être un entier.")
    if not (100 <= it <= 500_000):
        raise HTTPException(400, "« iterations » doit être compris entre 100 et 500 000.")
    try:
        res = run_monte_carlo(payload.get("ca_base", 0), payload.get("marge_pct", 25),
                              payload.get("resultat_net_base", 0), it)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    if res is None:
        return {"disponible": False, "message": "numpy non installé (pip install numpy)"}
    import numpy as np
    return {"disponible": True, "p10": round(float(np.percentile(res, 10)), 2),
            "p50": round(float(np.percentile(res, 50)), 2), "p90": round(float(np.percentile(res, 90)), 2),
            "moyenne": round(float(res.mean()), 2)}


@router.get("/compute/cashflow")
def compute_cashflow(request: Request, ca_mensuel: float = 400000, marge_pct: float = 25, charges_fixes: float = 60000):
    db: DB = request.app.state.db
    require(db, request, "finance")
    ca_mensuel = _finite_number(ca_mensuel, "ca_mensuel")
    marge_pct = _finite_number(marge_pct, "marge_pct")
    charges_fixes = _finite_number(charges_fixes, "charges_fixes")
    try:
        return MoteurCashflow.previsionnel_12_mois(ca_mensuel, marge_pct, charges_fixes)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- MES lean / Industrie 5.0 (v9 TAKT) ----------

@router.get("/mes/andon")
def mes_andon(request: Request):
    """Board Andon : signaux actifs par atelier (pattern lean — le fil rouge de la ligne)."""
    db: DB = request.app.state.db
    require(db, request, "production")
    actifs = db.rows("SELECT * FROM andon_signals WHERE COALESCE(statut,'OUVERT') != 'RESOLU' ORDER BY date_signal DESC, id DESC")
    resolus = db.rows("SELECT COUNT(*) n, AVG(julianday(date_resolution) - julianday(date_signal)) delai_moyen_j FROM andon_signals WHERE statut='RESOLU' AND date_resolution IS NOT NULL")
    par_atelier = {}
    for s in actifs:
        par_atelier.setdefault(s["atelier"], []).append(s)
    comptes = {"ROUGE": 0, "ORANGE": 0, "JAUNE": 0, "VERT": 0}
    for s in actifs:
        comptes[s["niveau"]] = comptes.get(s["niveau"], 0) + 1
    return {"actifs": actifs, "par_atelier": par_atelier, "comptes": comptes,
            "delai_resolution_moyen_j": round(resolus[0]["delai_moyen_j"], 1) if resolus and resolus[0]["delai_moyen_j"] else None}


@router.get("/mes/oee")
def mes_oee(request: Request, jours: int = 30):
    """OEE/TRS par atelier + tendance globale (définition standard Dispo × Perf × Qual)."""
    db: DB = request.app.state.db
    require(db, request, "production")
    jours = _jours_fenetre(jours)
    par_atelier = db.rows(
        "SELECT atelier, COUNT(*) n_releves, AVG(dispo_pct) dispo, AVG(perf_pct) perf, AVG(qual_pct) qual, AVG(oee_pct) oee "
        "FROM oee_logs WHERE date_releve >= date('now', ?) GROUP BY atelier ORDER BY atelier", (f"-{int(jours)} days",))
    tendance = db.rows(
        "SELECT date_releve, AVG(oee_pct) oee FROM oee_logs WHERE date_releve >= date('now', ?) "
        "GROUP BY date_releve ORDER BY date_releve", (f"-{int(jours)} days",))
    motifs = db.rows(
        "SELECT arret_motif, SUM(temps_arret_min) total_min FROM oee_logs WHERE date_releve >= date('now', ?) "
        "AND temps_arret_min > 0 GROUP BY arret_motif ORDER BY total_min DESC", (f"-{int(jours)} days",))
    total_rows = sum(int(row["n_releves"] or 0) for row in par_atelier)
    oee_moyen = (round(sum(float(row["oee"] or 0) * int(row["n_releves"] or 0) for row in par_atelier) / total_rows, 1)
                 if total_rows else None)
    return {"jours": jours, "par_atelier": par_atelier, "tendance": tendance,
            "pertes_par_motif": motifs, "oee_moyen": oee_moyen,
            "repere_indicatif_pct": 85.0,
            "note": "Le repère de 85 % est indicatif, non universel; définir une cible par atelier et contexte."}


@router.get("/mes/asset-operations")
def mes_asset_operations(request: Request):
    """Reliability board: work-order backlog, traceable history and explicit evidence-based cues.

    This is a deterministic triage, not predictive maintenance: no machine telemetry or
    failure probability is inferred where sensors and calibrated history are absent.
    """
    db: DB = request.app.state.db
    require(db, request, "equipements")
    assets = db.rows("SELECT id, designation, atelier, etat, criticite FROM equipements ORDER BY criticite DESC, designation")
    open_orders = db.rows("SELECT id, equipement_id, andon_id, type_ordre, priorite, date_ouverture, date_prevue, statut, symptome, technicien "
                          "FROM maintenance_work_orders WHERE statut NOT IN ('TERMINE','ANNULE') "
                          "ORDER BY CASE priorite WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END, COALESCE(date_prevue,'9999-12-31'), id")
    today = date.today().isoformat()
    by_asset = {}
    for order in open_orders:
        by_asset.setdefault(order["equipement_id"], []).append(order)
    result = []
    cues = []
    for asset in assets:
        history = db.rows("SELECT type_operation, date_operation, duree_arret_heures, cout, observations "
                          "FROM maintenances_equipements WHERE equipement_id=? ORDER BY date_operation DESC, id DESC", (asset["id"],))
        correctives = [h for h in history if h["type_operation"] == "CORRECTIVE"]
        durations = []
        for row in correctives:
            try:
                hours = float(row["duree_arret_heures"] or 0)
                if math.isfinite(hours) and hours > 0:
                    durations.append(hours)
            except (TypeError, ValueError):
                continue
        mttr = round(sum(durations) / len(durations), 1) if durations else None
        age_since_corrective = None
        if correctives and correctives[0]["date_operation"]:
            try:
                age_since_corrective = max(0, (date.today() - date.fromisoformat(str(correctives[0]["date_operation"]))).days)
            except ValueError:
                pass
        reliability = MoteurAsset.sante(len(correctives), 0, mttr or 0)
        asset_orders = by_asset.get(asset["id"], [])
        asset_signals = []
        if asset["etat"] == "EN_PANNE":
            asset_signals.append({"priorite": "P1", "motif": "Équipement déclaré EN_PANNE", "preuve": "Fiche équipement", "action": "Sécuriser selon procédure locale et ouvrir/affecter un ordre correctif."})
        if reliability["statut"] == "URGENT":
            asset_signals.append({"priorite": "P1", "motif": "Historique correctif à examiner", "preuve": f"{len(correctives)} intervention(s) corrective(s); MTTR observé {mttr if mttr is not None else 'n/d'} h", "action": "Vérifier le dossier terrain et définir une action de fiabilisation."})
        elif reliability["statut"] == "SURVEILLER":
            asset_signals.append({"priorite": "P2", "motif": "Tendance de maintenance à surveiller", "preuve": f"{len(correctives)} intervention(s) corrective(s); MTTR observé {mttr if mttr is not None else 'n/d'} h", "action": "Revoir le plan préventif avec le technicien."})
        for order in asset_orders:
            overdue = bool(order["date_prevue"] and order["date_prevue"] < today)
            if overdue or order["priorite"] == "P1":
                asset_signals.append({"priorite": "P1" if order["priorite"] == "P1" else "P2",
                                      "motif": f"OT {order['id']} {order['statut']}" + (" — échéance dépassée" if overdue else ""),
                                      "preuve": f"Échéance {order['date_prevue'] or 'non définie'} · {order['symptome']}",
                                      "action": "Réaffecter, confirmer les pièces et replanifier en revue atelier."})
        result.append({**asset, "criticite": asset["criticite"], "nb_correctives": len(correctives),
                       "mttr_heures": mttr, "dernier_correctif": correctives[0]["date_operation"] if correctives else None,
                       "jours_depuis_correctif": age_since_corrective, "score_sante_heuristique": reliability["score_sante"],
                       "etat_fiabilite": reliability["statut"], "ordres_ouverts": asset_orders, "alertes": asset_signals})
        for cue in asset_signals:
            cues.append({**cue, "equipement_id": asset["id"], "equipement": asset["designation"], "atelier": asset["atelier"]})
    cues.sort(key=lambda cue: (0 if cue["priorite"] == "P1" else 1, cue["equipement"]))
    return {"date": today, "equipements": result, "ordres_ouverts": open_orders, "alertes": cues,
            "methodologie": "Règles explicites sur état déclaré, ordres ouverts et historique correctif. Score heuristique non calibré, non prédictif; confirmer chaque alerte sur le terrain. Aucun seuil d'échéance automatique n'est inventé."}


@router.get("/mes/assets")
def mes_assets(request: Request):
    """Fiabilité descriptive des actifs; le vrai MTBF nécessite des heures de fonctionnement fiables."""
    db: DB = request.app.state.db
    require(db, request, "equipements")
    equipements = db.rows("SELECT id, designation AS nom, etat AS etat_equipement FROM equipements")
    out = []
    for e in equipements:
        mnts = db.rows("SELECT type_operation, duree_arret_heures, date_operation FROM maintenances_equipements WHERE equipement_id=? ORDER BY date_operation", (e["id"],))
        correctives = [m for m in mnts if m["type_operation"] == "CORRECTIVE"]
        dated = []
        for m in correctives:
            try:
                dated.append((date.fromisoformat(str(m["date_operation"])), m))
            except (TypeError, ValueError):
                continue
        dated.sort(key=lambda pair: pair[0])
        durations = [float(m["duree_arret_heures"] or 0) for m in correctives if float(m["duree_arret_heures"] or 0) > 0]
        mttr = round(sum(durations) / len(durations), 1) if durations else None
        interval_proxy = None
        if len(dated) >= 2:
            interval_proxy = round((dated[-1][0] - dated[0][0]).days / (len(dated) - 1), 1)
        sante = MoteurAsset.sante(len(correctives), interval_proxy or 0, mttr or 0)
        out.append({"equipement_id": e["id"], "nom": e["nom"], "etat_equipement": e["etat_equipement"],
                    "statut": sante["statut"], "nb_pannes": len(correctives),
                    "nb_interventions_correctives": len(correctives),
                    "intervalle_calendaire_correctifs_proxy_jours": interval_proxy,
                    "mtbf_jours": None, "mttr_heures": mttr, **sante})
    out.sort(key=lambda x: x["score_sante"])
    return {"equipements": out, "urgents": [e for e in out if e["statut"] == "URGENT"],
            "note": "Le MTBF n'est pas calculé : les heures de fonctionnement ne sont pas reliées aux pannes. L'intervalle calendaire affiché est un proxy, pas un MTBF ni une prédiction."}


@router.get("/i5/carbon")
def i5_carbon(request: Request, jours: int = 90):
    """Énergie & carbone par atelier (Industrie 5.0 — durabilité). Facteur CO2 paramétrable
    dans Administration → Paramètres (clé facteur_co2_kg_kwh)."""
    db: DB = request.app.state.db
    require(db, request, "i5")
    jours = _jours_fenetre(jours)
    facteur = float(db.scalar("SELECT value FROM settings WHERE key='facteur_co2_kg_kwh'") or 0.5)
    rows = db.rows(
        "SELECT atelier, SUM(kwh) kwh, SUM(m2_produits) m2, SUM(gaz_m3) gaz FROM energy_readings "
        "WHERE date_releve >= date('now', ?) GROUP BY atelier ORDER BY atelier", (f"-{int(jours)} days",))
    out = []
    for r in rows:
        # v9.1 : bornage défensif (des données legacy négatives ne doivent pas faire planter le module)
        kwh = max(0.0, float(r["kwh"] or 0))
        gaz = max(0.0, float(r["gaz"] or 0))
        m2 = max(0.0, float(r["m2"] or 0))
        co2 = MoteurCarbone.emissions(kwh, max(0.0, facteur), gaz)
        intensite = round(co2["co2_total_kg"] / m2, 3) if m2 else None
        out.append({"atelier": r["atelier"], "kwh": round(kwh, 1), "m2": round(m2, 2),
                    **co2, "co2_par_m2_kg": intensite})
    total_co2 = sum(o["co2_total_kg"] for o in out)
    total_m2 = sum(o["m2"] for o in out)
    return {"jours": jours, "facteur_co2_kg_kwh": facteur, "ateliers": out,
            "co2_total_kg": round(total_co2, 1),
            "intensite_globale_kg_m2": round(total_co2 / total_m2, 3) if total_m2 else None,
            "note": "Facteur CO2 = ordre de grandeur par défaut (0,5 kgCO2e/kWh) — à faire valider par le régisseur (Base Carbone ADEME)."}


@router.get("/i5/skills")
def i5_skills(request: Request):
    """Matrice de compétences (Industrie 5.0 — human-centric) : polyvalence et couverture."""
    db: DB = request.app.state.db
    require(db, request, "i5")
    rows = db.rows("SELECT * FROM skills_matrix ORDER BY atelier, operateur, competence")
    operateurs = sorted({r["operateur"] for r in rows})
    polyvalents = sum(1 for o in operateurs if sum(1 for r in rows if r["operateur"] == o and r["niveau"] in ("2_AUTONOME", "3_REFERENT", "4_FORMATEUR")) >= 3)
    besoins = [r for r in rows if r["besoin_formation"]]
    par_niveau = {}
    for r in rows:
        par_niveau[r["niveau"]] = par_niveau.get(r["niveau"], 0) + 1
    return {"matrice": rows, "nb_operateurs": len(operateurs),
            "polyvalents_ge3_competences": polyvalents,
            "taux_polyvalence_pct": round(polyvalents / len(operateurs) * 100, 1) if operateurs else None,
            "besoins_formation": besoins, "repartition_niveaux": par_niveau}


@router.get("/i5/development")
def i5_development(request: Request):
    """Parcours de progression human-centric: besoins déclarés → action → évaluation documentée."""
    db: DB = request.app.state.db
    require(db, request, "i5")
    gaps = db.rows("SELECT id, operateur, atelier, competence, niveau, date_eval, observations "
                    "FROM skills_matrix WHERE besoin_formation=1 ORDER BY atelier, operateur, competence")
    actions = db.rows("SELECT * FROM training_actions ORDER BY CASE statut WHEN 'PLANIFIE' THEN 1 WHEN 'EN_COURS' THEN 2 ELSE 3 END, date_prevue, id")
    open_actions = [a for a in actions if a["statut"] not in ("TERMINE", "ANNULE")]
    for gap in gaps:
        gap["action_existante"] = any(a["operateur"] == gap["operateur"] and a["competence"] == gap["competence"]
                                       and a["statut"] not in ("TERMINE", "ANNULE") for a in actions)
    today = date.today().isoformat()
    overdue = [a for a in open_actions if a["date_prevue"] and a["date_prevue"] < today]
    eligible = [a for a in actions if a["statut"] != "ANNULE"]
    completed = sum(1 for a in eligible if a["statut"] == "TERMINE")
    return {"date": today, "besoins_declares": gaps, "actions": actions,
            "summary": {"besoins_declares": len(gaps), "actions_ouvertes": len(open_actions),
                        "actions_en_retard": len(overdue), "actions_terminees": completed,
                        "taux_cloture_pct": round(completed / len(eligible) * 100, 1) if eligible else None},
            "note": "Un besoin de formation doit être discuté avec la personne et son responsable. Une action terminée exige une preuve et une évaluation humaine; la matrice de compétences n'est jamais mise à jour automatiquement.",
            "etat_donnees": "DONNEES_SAISIES" if gaps or actions else "AUCUNE_ACTION_ENREGISTREE"}


@router.post("/mes/takt")
def mes_takt(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    try:
        return MoteurTakt.takt(payload.get("temps_ouvert_min", 0), payload.get("demande_pieces", 0))
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- exports & BI ----------

@router.get("/analytics/operations.csv")
def export_operations_analytics(request: Request, jours: int = 90):
    """CSV en format long pour BI: agrégats locaux, sans noms d'opérateurs ni données clients.

    Seuls les domaines pour lesquels l'utilisateur a can_view sont exportés; aucun connecteur
    Power BI/cloud n'est appelé. Grain et sources sont explicités ligne par ligne.
    """
    db: DB = request.app.state.db
    user = require(db, request, "dashboard")
    jours = _jours_fenetre(jours)
    accessible = {}
    for module in ("production", "qms", "i5", "equipements", "ventes"):
        try:
            require(db, request, module, "can_view")
            accessible[module] = True
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
    if not accessible:
        raise HTTPException(403, "Aucun accès aux domaines analytiques exportables.")
    facts = []
    def add(period, atelier, domain, metric, value, unit, count, source):
        if value is None:
            return
        facts.append({"date_periode": period or "", "atelier": atelier or "Non renseigné", "domaine": domain,
                      "indicateur": metric, "valeur": round(float(value), 3), "unite": unit,
                      "enregistrements": int(count or 0), "source": source})
    window = (f"-{jours} days",)
    if accessible.get("production"):
        logs = db.rows("SELECT date_releve, atelier, COUNT(*) n, AVG(oee_pct) oee, SUM(temps_arret_min) arret, "
                       "SUM(pieces_bonnes) bonnes, SUM(pieces_rebut) rebut FROM oee_logs "
                       "WHERE date_releve>=date('now', ?) GROUP BY date_releve, atelier ORDER BY date_releve, atelier", window)
        for r in logs:
            add(r["date_releve"], r["atelier"], "PRODUCTION", "OEE_TRS", r["oee"], "%", r["n"], "oee_logs")
            add(r["date_releve"], r["atelier"], "PRODUCTION", "Temps_arret", r["arret"], "min", r["n"], "oee_logs")
            add(r["date_releve"], r["atelier"], "PRODUCTION", "Pieces_bonnes", r["bonnes"], "pieces", r["n"], "oee_logs")
            add(r["date_releve"], r["atelier"], "PRODUCTION", "Pieces_rebut", r["rebut"], "pieces", r["n"], "oee_logs")
        signals = db.rows("SELECT date_signal, atelier, COUNT(*) n, SUM(CASE WHEN niveau='ROUGE' THEN 1 ELSE 0 END) rouge, "
                          "SUM(CASE WHEN niveau='ORANGE' THEN 1 ELSE 0 END) orange FROM andon_signals "
                          "WHERE date_signal>=date('now', ?) GROUP BY date_signal, atelier ORDER BY date_signal, atelier", window)
        for r in signals:
            add(r["date_signal"], r["atelier"], "FLUX", "Signaux_Andon", r["n"], "signaux", r["n"], "andon_signals")
            add(r["date_signal"], r["atelier"], "FLUX", "Signaux_Andon_rouges", r["rouge"], "signaux", r["n"], "andon_signals")
            add(r["date_signal"], r["atelier"], "FLUX", "Signaux_Andon_oranges", r["orange"], "signaux", r["n"], "andon_signals")
    if accessible.get("qms"):
        quality = db.rows("SELECT date_controle, atelier, COUNT(*) n, "
                          "SUM(CASE WHEN resultat='NON_CONFORME' THEN 1 ELSE 0 END) nc FROM quality_controls "
                          "WHERE date_controle>=date('now', ?) GROUP BY date_controle, atelier ORDER BY date_controle, atelier", window)
        for r in quality:
            add(r["date_controle"], r["atelier"], "QUALITE", "Controles", r["n"], "controles", r["n"], "quality_controls")
            add(r["date_controle"], r["atelier"], "QUALITE", "Non_conformites", r["nc"], "NC", r["n"], "quality_controls")
            add(r["date_controle"], r["atelier"], "QUALITE", "Taux_NC", 100 * r["nc"] / r["n"] if r["n"] else None,
                "%", r["n"], "quality_controls")
    if accessible.get("i5"):
        energy = db.rows("SELECT date_releve, atelier, COUNT(*) n, SUM(kwh) kwh, SUM(gaz_m3) gaz, SUM(m2_produits) m2 "
                         "FROM energy_readings WHERE date_releve>=date('now', ?) "
                         "GROUP BY date_releve, atelier ORDER BY date_releve, atelier", window)
        for r in energy:
            add(r["date_releve"], r["atelier"], "ENERGIE", "Electricite", r["kwh"], "kWh", r["n"], "energy_readings")
            add(r["date_releve"], r["atelier"], "ENERGIE", "Gaz", r["gaz"], "m3", r["n"], "energy_readings")
            add(r["date_releve"], r["atelier"], "ENERGIE", "Surface_produite", r["m2"], "m2", r["n"], "energy_readings")
    if accessible.get("ventes"):
        invoices = db.rows("SELECT date_facture, COUNT(*) n, SUM(montant_ht) ht, SUM(montant_ttc) ttc, SUM(montant_paye) paye "
                           "FROM factures WHERE statut NOT IN ('ANNULÉE','BROUILLON') "
                           "AND date_facture>=date('now', ?) AND date_facture<=date('now') "
                           "GROUP BY date_facture ORDER BY date_facture", window)
        for r in invoices:
            add(r["date_facture"], "Tous ateliers", "FINANCE", "CA_facture_HT", r["ht"], "DZD", r["n"], "factures/date_facture")
            add(r["date_facture"], "Tous ateliers", "FINANCE", "Facture_TTC", r["ttc"], "DZD", r["n"], "factures/date_facture")
            add(r["date_facture"], "Tous ateliers", "FINANCE", "Montant_paye_saisi_factures", r["paye"], "DZD", r["n"], "factures/date_facture (total saisi par facture; ni encaissement bancaire ni échéancier)")
    if accessible.get("equipements"):
        maintenance = db.rows("SELECT w.date_cloture, e.atelier, COUNT(*) n, SUM(w.duree_arret_heures) arret, SUM(w.cout_da) cout "
                             "FROM maintenance_work_orders w JOIN equipements e ON e.id=w.equipement_id "
                             "WHERE w.statut='TERMINE' AND w.date_cloture>=date('now', ?) "
                             "GROUP BY w.date_cloture, e.atelier ORDER BY w.date_cloture, e.atelier", window)
        for r in maintenance:
            add(r["date_cloture"], r["atelier"], "MAINTENANCE", "Temps_arret_OT", r["arret"], "h", r["n"], "maintenance_work_orders")
            add(r["date_cloture"], r["atelier"], "MAINTENANCE", "Cout_OT", r["cout"], "DZD", r["n"], "maintenance_work_orders")
    headers = ("date_periode", "atelier", "domaine", "indicateur", "valeur", "unite", "enregistrements", "source")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers)
    writer.writeheader()
    def safe_cell(value):
        if isinstance(value, str) and value.lstrip(" \t\r\n\ufeff")[:1] in ("=", "+", "-", "@"):
            return "'" + value
        return value
    writer.writerows([{key: safe_cell(value) for key, value in row.items()} for row in facts])
    content = buffer.getvalue()
    filename = f"operations_bi_{jours}j_{date.today().isoformat()}.csv"
    export_path = os.path.join(Config.PATHS.export_dir, filename)
    with open(export_path, "w", newline="", encoding="utf-8-sig") as file:
        file.write(content)
    db.log(user["username"], "EXPORT_BI", "operations", details=f"jours={jours}; lignes={len(facts)}")
    return Response(content=content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@router.get("/exports/{model}.csv")
def export_csv(model: str, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    require(db, request, MODELS[model]["module"], "can_view")
    rows = db.rows(f"SELECT * FROM {model}")
    if not rows:
        raise HTTPException(404, "Aucune donnée")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    # v9.1 : neutralisation de l'injection de formules CSV (OWASPS) — une cellule
    # texte commençant par = + @ ou tab est préfixée d'une apostrophe.
    def _safe_cell(v):
        if isinstance(v, str):
            # Ignore leading whitespace/control characters while detecting formula
            # prefixes; otherwise a cell like "  =HYPERLINK(...)" bypasses the guard.
            candidate = v.lstrip(" \t\r\n\ufeff")
            if candidate[:1] in ("=", "+", "-", "@") or v[:1] in ("\t", "\r", "\n"):
                return "'" + v
        return v
    w.writerows([{k: _safe_cell(v) for k, v in r.items()} for r in rows])
    out = os.path.join(Config.PATHS.export_dir, f"{model}_{date.today().isoformat()}.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        f.write(buf.getvalue())
    db.log(current_user(db, request)["username"], "EXPORT", model)
    return Response(content=buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={model}.csv"})


# ---------- administration ----------

@router.post("/admin/backup")
def admin_backup(request: Request):
    db: DB = request.app.state.db
    require(db, request, "admin", "can_edit")
    return {"path": db.backup()}


@router.get("/admin/audit-verify")
def admin_audit_verify(request: Request):
    """Vérifie la chaîne de hachage du journal d'audit (preuve d'intégrité, pattern
    « evidence-first » — cf. SECURITY.md)."""
    db: DB = request.app.state.db
    require(db, request, "admin", "can_edit")
    return db.verify_audit_chain()


@router.get("/admin/permissions/{username}")
def get_permissions(username: str, request: Request):
    db: DB = request.app.state.db
    require(db, request, "admin")
    return db.rows("SELECT module, can_view, can_create, can_edit, can_delete FROM user_permissions WHERE username=?", (username,))


@router.post("/admin/permissions/{username}")
def set_permissions(username: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    from .config import Config as C
    perms = payload.get("permissions", {})
    for module, p in perms.items():
        if module not in C.MODULES:
            continue
        db.execute("INSERT INTO user_permissions (username, module, can_view, can_create, can_edit, can_delete) VALUES (?,?,?,?,?,?) "
                   "ON CONFLICT(username, module) DO UPDATE SET can_view=excluded.can_view, can_create=excluded.can_create, can_edit=excluded.can_edit, can_delete=excluded.can_delete",
                   (username, module, int(p.get("can_view", 1)), int(p.get("can_create", 0)), int(p.get("can_edit", 0)), int(p.get("can_delete", 0))))
    db.log(user["username"], "PERMISSIONS", "utilisateurs", username)
    return {"ok": True}


@router.post("/admin/settings")
def set_settings(payload: dict, request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    for k, v in payload.items():
        if k == "facteur_co2_kg_kwh":
            factor = _finite_number(v, k)
            if factor < 0:
                raise HTTPException(400, "Le facteur CO₂ doit être positif ou nul.")
            v = factor
        db.execute("INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
    db.log(user["username"], "SETTINGS", details=str(list(payload.keys())))
    return {"ok": True}


@router.post("/admin/import-legacy")
def import_legacy(request: Request):
    db: DB = request.app.state.db
    user = require(db, request, "admin", "can_edit")
    src = Config.PATHS.legacy_db_path
    if not os.path.exists(src):
        raise HTTPException(404, f"Base v6.5.2 introuvable: {src}")
    conn = sqlite3.connect(src)
    conn.row_factory = sqlite3.Row
    imported = {}
    try:
        for table, cols_map in {
            "clients": {"raison_sociale": "raison_sociale", "type_client": "type_client", "contact": "contact",
                        "telephone": "telephone", "email": "email", "adresse": "adresse", "ville": "ville",
                        "nif": "nif", "nrc": "nrc", "conditions_paiement": "conditions_paiement"},
            "fournisseurs": {"nom": "nom_fournisseur", "types_produits": "types_produits", "contact_service": "contact_service",
                             "email_service": "email_service", "adresse": "adresse", "pays": "pays", "nif": "nif",
                             "nrc": "nrc", "statut_paiement": "statut_paiement", "montant_total": "montant_total",
                             "montant_paye": "montant_paye", "solde_restant": "solde_restant"},
            "articles": {"designation": "designation", "categorie": "categorie", "unite": "unite",
                         "prix_achat": "prix_achat", "prix_vente": "prix_vente", "stock_actuel": "stock_actuel",
                         "stock_min": "stock_min", "emplacement": "emplacement"},
            "factures": {"client_id": "client_id", "date_facture": "date_facture", "statut": "statut",
                         "montant_ht": "montant_ht", "montant_tva": "montant_tva", "montant_ttc": "montant_ttc",
                         "montant_paye": "montant_paye", "mode_paiement": "mode_paiement"},
        }.items():
            try:
                src_rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            except sqlite3.OperationalError:
                continue
            n = 0
            for r in src_rows:
                if db.scalar(f"SELECT COUNT(*) FROM {table} WHERE id=?", (r["id"],)):
                    continue
                values = {dst: r[orig] for dst, orig in cols_map.items() if orig in r.keys()}
                if not values:
                    continue
                cols = list(values.keys())
                db.execute(f"INSERT INTO {table} (id, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})",
                           (r["id"], *values.values()))
                n += 1
            imported[table] = n
        db.log(user["username"], "IMPORT_LEGACY", details=str(imported))
    finally:
        conn.close()
    return {"imported": imported, "source": src}
# ---------- generic CRUD ----------

@router.get("/{model}")
def list_model(model: str, request: Request, q: str = "", limit: int = 200, offset: int = 0, order_by: str = "id"):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, f"Modèle inconnu: {model}")
    require(db, request, MODELS[model]["module"], "can_view")
    if limit < 1 or limit > 1000:
        raise HTTPException(400, "Paramètre « limit » invalide : fournir une valeur entre 1 et 1000.")
    if offset < 0:
        raise HTTPException(400, "Paramètre « offset » invalide : fournir une valeur supérieure ou égale à 0.")
    where, params = "1=1", []
    if q:
        title = MODELS[model].get("title_field", "id")
        where = f"{title} LIKE ? OR id LIKE ?"
        params = [f"%{q}%", f"%{q}%"]
    if order_by not in MODELS[model]["fields"] and order_by != "id":
        order_by = "id"
    rows = db.rows(f"SELECT * FROM {model} WHERE {where} ORDER BY {order_by} DESC LIMIT ? OFFSET ?", (*params, limit, offset))
    total = db.scalar(f"SELECT COUNT(*) FROM {model} WHERE {where}", tuple(params))
    return {"items": rows, "total": total}


@router.get("/{model}/{item_id}")
def get_item(model: str, item_id: str, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    require(db, request, MODELS[model]["module"], "can_view")
    rows = db.rows(f"SELECT * FROM {model} WHERE id=?", (item_id,))
    if not rows:
        raise HTTPException(404, "Introuvable")
    item = rows[0]
    lines_spec = MODELS[model].get("lines")
    item["lines"] = db.rows(f"SELECT * FROM {lines_spec['table']} WHERE {lines_spec['fk']}=?", (item_id,)) if lines_spec else []
    return item


def _nc_close_garde(db: DB, model: str, item_id: str, data: dict) -> None:
    """Une non-conformité ne se clôture pas sans contre-mesure permanente enregistrée."""
    if model != "quality_controls" or data.get("statut") != "CLOS":
        return
    rows = db.rows("SELECT resultat FROM quality_controls WHERE id=?", (item_id,))
    resultat = rows[0]["resultat"] if rows else data.get("resultat")
    if resultat != "NON_CONFORME":
        return
    cm = db.scalar("SELECT COUNT(*) FROM countermeasures WHERE ref_origine=?", (str(item_id),))
    if not cm:
        raise HTTPException(400, "Clôture refusée : enregistrer d'abord une contre-mesure permanente (module Qualité → Contre-mesures, réf. origine = " + str(item_id) + ")")


def _maintenance_order_close_garde(db: DB, model: str, item_id: str, data: dict) -> None:
    """Clôture d'un ordre maintenance = tâche réalisée + sécurité revue + preuve vérifiée."""
    if model != "maintenance_work_orders":
        return
    current = db.rows("SELECT * FROM maintenance_work_orders WHERE id=?", (str(item_id),)) if item_id else []
    previous_status = current[0].get("statut") if current else None
    next_status = data.get("statut", previous_status)
    if previous_status == "TERMINE" and next_status != "TERMINE":
        raise HTTPException(409, "Ordre terminé immuable : créez un ordre de suivi distinct plutôt que de le rouvrir.")
    if next_status != "TERMINE":
        return
    merged = {**(current[0] if current else {}), **data}
    required = {
        "action_realisee": "décrire les travaux réalisés",
        "securite_intervention": "documenter les mesures de sécurité ou justifier « sans objet »",
        "date_cloture": "renseigner la date de clôture",
        "critere_verification": "définir le critère de remise en service",
        "preuve_verification": "saisir la preuve/résultat de vérification",
    }
    missing = [label for key, label in required.items() if not str(merged.get(key) or "").strip()]
    if missing:
        raise HTTPException(400, "Clôture refusée : " + "; ".join(missing) + ".")
    opened, closed = merged.get("date_ouverture"), merged.get("date_cloture")
    if opened and closed and closed < opened:
        raise HTTPException(400, "La date de clôture ne peut pas précéder la date d'ouverture.")


def _after_write(db: DB, model: str, item_id: str, data: dict, user: dict) -> None:
    if model == "mouvements_stock":
        sign = {"ENTRÉE": +1, "RETOUR": +1, "AJUSTEMENT+": +1, "SORTIE": -1, "AJUSTEMENT-": -1}.get(data.get("type_mouvement"), 0)
        if sign and "quantite" in data:
            db.execute("UPDATE articles SET stock_actuel = COALESCE(stock_actuel,0) + ? WHERE id=?",
                       (sign * float(data["quantite"]), data.get("article_id")))
    if model == "factures":
        statut = data.get("statut") or db.scalar("SELECT statut FROM factures WHERE id=?", (item_id,))
        if statut == "ANNULÉE":
            originals = db.rows("SELECT compte, libelle, debit, credit FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
            has_reversal = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture_annulation' AND ref_id=?", (item_id,))
            if originals and not has_reversal:
                for entry in originals:
                    db.execute("INSERT INTO journal_entries (compte, libelle, debit, credit, ref_type, ref_id, user) VALUES (?,?,?,?,?,?,?)",
                               (entry["compte"], f"Contrepassation — {entry['libelle']}", entry["credit"], entry["debit"],
                                "facture_annulation", item_id, user["username"]))
        if statut in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD"):
            # Montants et client relus depuis la base (un PATCH de statut seul
            # ne doit ni créer des écritures à zéro, ni laisser un journal obsolète).
            fr = db.rows("SELECT client_id, montant_ht, montant_tva, montant_ttc FROM factures WHERE id=?", (item_id,))
            if fr:
                montant_ht, montant_tva, montant_ttc = float(fr[0]["montant_ht"] or 0), float(fr[0]["montant_tva"] or 0), float(fr[0]["montant_ttc"] or 0)
                client_id = fr[0]["client_id"]
            else:
                montant_ht, montant_tva, montant_ttc = float(data.get("montant_ht", 0)), float(data.get("montant_tva", 0)), float(data.get("montant_ttc", 0))
                client_id = data.get("client_id")
            client = db.rows("SELECT raison_sociale FROM clients WHERE id=?", (client_id,)) if client_id else []
            lib = f"Facture {item_id} - {client[0]['raison_sociale'] if client else '?'}"
            entries = (("411", montant_ttc, 0), ("44571", 0, montant_tva), ("70x", 0, montant_ht))
            for compte, debit, credit in entries:
                existing = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=? AND compte=?", (item_id, compte))
                if existing:
                    db.execute("UPDATE journal_entries SET libelle=?, debit=?, credit=?, user=? WHERE ref_type='facture' AND ref_id=? AND compte=?",
                               (lib, debit, credit, user["username"], item_id, compte))
                else:
                    db.execute("INSERT INTO journal_entries (compte, libelle, debit, credit, ref_type, ref_id, user) VALUES (?,?,?,?,?,?,?)",
                               (compte, lib, debit, credit, "facture", item_id, user["username"]))
    if model == "risques":
        row = db.rows("SELECT probabilite, impact FROM risques WHERE id=?", (item_id,))
        if row:
            p = float(data.get("probabilite", row[0]["probabilite"] if row[0]["probabilite"] is not None else 3))
            i = float(data.get("impact", row[0]["impact"] if row[0]["impact"] is not None else 3))
            db.execute("UPDATE risques SET score=? WHERE id=?", (p * i, item_id))
    if model == "oee_logs":
        # v9 TAKT : calcul automatique OEE = Dispo × Perf × Qual (pattern MES — aucune saisie manuelle du résultat)
        row = db.rows("SELECT temps_ouvert_min, temps_arret_min, takt_theorique_min, pieces_bonnes, pieces_rebut FROM oee_logs WHERE id=?", (item_id,))
        if row:
            try:
                o = MoteurOEE.from_log(row[0]["temps_ouvert_min"], row[0]["temps_arret_min"], row[0]["takt_theorique_min"],
                                       row[0]["pieces_bonnes"], row[0]["pieces_rebut"])
                db.execute("UPDATE oee_logs SET dispo_pct=?, perf_pct=?, qual_pct=?, oee_pct=? WHERE id=?",
                           (o["dispo_pct"], o["perf_pct"], o["qual_pct"], o["oee_pct"], item_id))
            except ValueError:
                pass
    if model == "andon_signals" and data.get("statut") == "RESOLU":
        db.execute("UPDATE andon_signals SET date_resolution=COALESCE(date_resolution, date('now')) WHERE id=?", (item_id,))


@router.post("/{model}")
def create_item(model: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    spec = MODELS[model]
    user = require(db, request, spec["module"], "can_create")
    if spec.get("read_only"):
        raise HTTPException(403, "Modèle en lecture seule")
    data = sanitize(model, payload)
    validate_references(db, model, data)
    _stock_garde(db, model, data)
    # v9 : valeurs par défaut du registre appliquées serveur (ERPNext-like) —
    # évite les statuts NULL lors des créations via API.
    for fname, fspec in spec["fields"].items():
        if fname not in data and fspec.get("default") is not None and fspec["type"] != "password":
            data[fname] = fspec["default"]
    if model == "factures":
        _invoice_totals_garde(db, "", data, creating=True)
    # v9.1 : identifiant candidat calculé AVANT les gardes (validation OEE en création)
    item_id = payload.get("id") or ("" if model == "utilisateurs" else db.next_num(spec["naming"], model))
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _nc_close_garde(db, model, str(item_id), data)
    _maintenance_order_close_garde(db, model, str(item_id), data)
    _training_action_close_garde(db, model, str(item_id), data)
    # 0 est une valeur valide (pièces_bonnes=0, kwh=0…) — seuls None/chaîne vide manquent
    missing = [f for f, s in spec["fields"].items()
               if s["required"] and (data.get(f) is None or (isinstance(data.get(f), str) and not data.get(f).strip()))]
    if missing:
        raise HTTPException(400, f"Champs obligatoires manquants: {', '.join(missing)}")
    if model == "utilisateurs":
        if data.get("role") and data["role"] not in Config.ROLES:
            raise HTTPException(400, f"Rôle invalide : {data['role']}. Rôles admis : {', '.join(Config.ROLES)}.")
        pwd = payload.get("password") or ""
        err = Security.policy_error(pwd, str(data.get("username") or ""))
        if err:
            raise HTTPException(400, err)
        data["password_hash"] = Security.hash_password(pwd)
    try:
        if model == "utilisateurs":
            cols = list(data.keys())
            db.execute(f"INSERT INTO {model} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", tuple(data.values()))
            item_id = db.scalar("SELECT last_insert_rowid()")
        else:
            cols = list(data.keys())
            db.execute(f"INSERT INTO {model} (id, {', '.join(cols)}) VALUES (?{', ?' * len(cols)})", (item_id, *data.values()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Identifiant déjà existant : {item_id}")
    db.log(user["username"], "CREATE", model, str(item_id))
    _after_write(db, model, str(item_id), data, user)
    return {"id": item_id}


@router.patch("/{model}/{item_id}")
def update_item(model: str, item_id: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model == "utilisateurs" and str(item_id).isdigit():
        item_id = int(item_id)
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    spec = MODELS[model]
    user = require(db, request, spec["module"], "can_edit")
    if spec.get("read_only"):
        raise HTTPException(403, "Modèle en lecture seule")
    if not db.scalar(f"SELECT COUNT(*) FROM {model} WHERE id=?", (item_id,)):
        raise HTTPException(404, "Introuvable")
    data = sanitize(model, payload)
    validate_references(db, model, data)
    if model == "factures":
        _invoice_totals_garde(db, item_id, data)
        _invoice_transition_garde(db, item_id, data)
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _nc_close_garde(db, model, item_id, data)
    _maintenance_order_close_garde(db, model, item_id, data)
    _training_action_close_garde(db, model, item_id, data)
    if model == "utilisateurs":
        if data.get("role") and data["role"] not in Config.ROLES:
            raise HTTPException(400, f"Rôle invalide : {data['role']}. Rôles admis : {', '.join(Config.ROLES)}.")
        if payload.get("password"):
            current_username = db.scalar("SELECT username FROM utilisateurs WHERE id=?", (item_id,)) or ""
            err = Security.policy_error(payload["password"], str(data.get("username", current_username)))
            if err:
                raise HTTPException(400, err)
            data["password_hash"] = Security.hash_password(payload["password"])
        data.pop("id", None)
    if not data:
        raise HTTPException(400, "Aucune donnée à mettre à jour")
    sets = ", ".join(f"{k}=?" for k in data)
    db.execute(f"UPDATE {model} SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE id=?", (*data.values(), item_id))
    db.log(user["username"], "UPDATE", model, item_id, str(list(data.keys())))
    _after_write(db, model, item_id, data, user)
    return {"id": item_id, "updated": list(data.keys())}


@router.delete("/{model}/{item_id}")
def delete_item(model: str, item_id: str, request: Request):
    db: DB = request.app.state.db
    if model == "utilisateurs" and str(item_id).isdigit():
        item_id = int(item_id)
    if model not in MODELS:
        raise HTTPException(404, "Modèle inconnu")
    spec = MODELS[model]
    user = require(db, request, spec["module"], "can_delete")
    if spec.get("read_only"):
        raise HTTPException(403, "Modèle en lecture seule")
    if not db.scalar(f"SELECT COUNT(*) FROM {model} WHERE id=?", (item_id,)):
        raise HTTPException(404, "Introuvable")
    _delete_garde(db, model, str(item_id))
    lines = spec.get("lines")
    if lines:
        db.execute(f"DELETE FROM {lines['table']} WHERE {lines['fk']}=?", (item_id,))
    db.execute(f"DELETE FROM {model} WHERE id=?", (item_id,))
    db.log(user["username"], "DELETE", model, item_id)
    return {"ok": True}


# ---------- lignes de documents ----------

@router.post("/{model}/{item_id}/lines")
def set_lines(model: str, item_id: str, payload: dict, request: Request):
    db: DB = request.app.state.db
    if model not in MODELS or not MODELS[model].get("lines"):
        raise HTTPException(404, "Modèle sans lignes")
    user = require(db, request, MODELS[model]["module"], "can_edit")
    if not db.scalar(f"SELECT COUNT(*) FROM {model} WHERE id=?", (item_id,)):
        raise HTTPException(404, "Document introuvable")
    lines = payload.get("lines") or []
    lines_spec = MODELS[model]["lines"]
    fk = lines_spec["fk"]
    # v9.1 : validation stricte des lignes (types numériques, quantités/prix ≥ 0,
    # remise 0-100 %, taux TVA 0-1) — avant toute écriture, aucun état partiel.
    clean = []
    for l in lines:
        try:
            q = float(l.get("quantite", 0) or 0)
            pu = float(l.get("prix_unitaire", 0) or 0)
            rp = float(l.get("remise_pct", 0) or 0)
            tv = float(l.get("tva_taux", 0.19) or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Ligne invalide : quantité, prix unitaire, remise et taux TVA doivent être numériques.")
        if not (math.isfinite(q) and math.isfinite(pu) and math.isfinite(rp) and math.isfinite(tv)):
            raise HTTPException(400, "Ligne invalide : valeurs non finies (nan/infini) interdites.")
        if q < 0 or pu < 0:
            raise HTTPException(400, "Ligne invalide : quantités et prix unitaires négatifs interdits.")
        if not (0 <= rp <= 100):
            raise HTTPException(400, "Ligne invalide : la remise doit être comprise entre 0 et 100 %.")
        if not (0 <= tv <= 1):
            raise HTTPException(400, "Ligne invalide : le taux de TVA doit être un taux décimal (ex. 0.19 ou 0.09).")
        clean.append({"designation": l.get("designation", ""), "q": q, "pu": pu, "rp": rp, "tv": tv})
    normalized = [{"quantite": l["q"], "prix_unitaire": l["pu"],
                   "remise_pct": l["rp"], "tva_taux": l["tv"]} for l in clean]
    totals = MoteurFinancier.totaux_document(normalized)
    # Remplacement en une transaction : une erreur d'écriture ne doit pas effacer
    # les anciennes lignes ni laisser un document partiellement recalculé.
    with db.lock:
        try:
            db.cur.execute(f"DELETE FROM {lines_spec['table']} WHERE {fk}=?", (item_id,))
            db.cur.executemany(
                f"INSERT INTO {lines_spec['table']} ({fk}, designation, quantite, prix_unitaire, remise_pct, tva_taux, total_ht) VALUES (?,?,?,?,?,?,?)",
                [(item_id, l["designation"], l["q"], l["pu"], l["rp"], l["tv"],
                  MoteurFinancier.ligne_ht(l["q"], l["pu"], l["rp"])) for l in clean])
            db.cur.execute(f"UPDATE {model} SET montant_ht=?, montant_tva=?, montant_ttc=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                           (totals["montant_ht"], totals["montant_tva"], totals["montant_ttc"], item_id))
            db.conn.commit()
        except Exception:
            db.conn.rollback()
            raise
    if model == "factures":
        invoice = db.rows("SELECT statut FROM factures WHERE id=?", (item_id,))
        if invoice and invoice[0]["statut"] in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD"):
            _after_write(db, model, item_id, {"statut": invoice[0]["statut"]}, user)
    db.log(user["username"], "LINES", model, item_id, f"{len(lines)} lignes")
    return totals
````

### `app/main.py`

````python
# -*- coding: utf-8 -*-
"""Point d'entrée applicatif ISSINDUST-SPI v9.4.0 TAKT."""
from __future__ import annotations

import os
import threading
import webbrowser

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import router as api_router
from .config import Config
from .db import DB

app = FastAPI(title="ISSINDUST-SPI", version=Config.VERSION)
app.state.db = DB()
app.include_router(api_router)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# --- En-têtes de sécurité (durcissement v8 ; cf. SECURITY.md) ---
# CSP : script-src 'self' (aucun JS externe, compatible hors-ligne),
# style-src 'unsafe-inline' requis par les styles dynamiques de la SPA.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "version": Config.VERSION, "codename": Config.CODENAME}


def run() -> int:
    import uvicorn
    url = f"http://{Config.HOST}:{Config.PORT}"
    print(f"ISSINDUST-SPI v{Config.VERSION} '{Config.CODENAME}' → {url}")
    print("Connexion : admin / admin (à changer immédiatement — le logiciel l'exige).")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=Config.HOST, port=Config.PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
````

### `app/static/index.html`

````html
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ISSINDUST-SPI v9.4.0 TAKT</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body data-theme="dark">
<div id="app">
  <div id="login-view" class="login-wrap hidden">
    <div class="login-card">
      <div class="login-logo"><img src="/static/logo_issindust.png" alt="Logo ISSINDUST"></div>
      <h1>ISSINDUST-SPI</h1>
      <p class="login-sub">v9.4.0 TAKT — Système de Pilotage Industriel</p>
      <form id="login-form">
        <input type="text" id="login-user" placeholder="Identifiant" autocomplete="username" required>
        <input type="password" id="login-pass" placeholder="Mot de passe" autocomplete="current-password" required>
        <button type="submit" class="btn btn-primary btn-block">Connexion</button>
        <p id="login-error" class="error hidden"></p>
      </form>
      <p class="login-foot">Pilotage industriel · Lean · Industrie 5.0</p>
    </div>
  </div>

  <div id="main-view" class="hidden">
    <button id="sidebar-backdrop" class="sidebar-backdrop" aria-label="Fermer le menu" tabindex="-1"></button>
    <aside id="sidebar" aria-label="Navigation principale">
      <div class="side-head">
        <img class="side-logo" src="/static/logo_issindust.png" alt="ISSINDUST">
        <div class="side-head-row">
          <span class="side-title">ISSINDUST<b>SPI</b></span>
          <span class="side-version" id="side-version"></span>
        </div>
      </div>
      <nav id="side-nav" aria-label="Modules"></nav>
      <div class="side-foot">
        <button id="btn-theme" class="btn btn-ghost btn-sm" title="Thème clair/sombre">◐ Thème</button>
        <button id="btn-pwd" class="btn btn-ghost btn-sm">Mot de passe</button>
        <button id="btn-logout" class="btn btn-ghost btn-sm">Quitter</button>
      </div>
    </aside>
    <main id="main">
      <header id="topbar">
        <button id="btn-menu" class="btn btn-ghost btn-sm" aria-label="Ouvrir le menu" aria-expanded="false">☰</button>
        <button id="btn-palette" class="btn btn-ghost btn-sm" title="Palette de commandes (Ctrl+K)">⌘ Recherche <kbd>Ctrl K</kbd></button>
        <span id="topbar-user" class="topbar-user"></span>
      </header>
      <div id="content" aria-live="polite" aria-busy="false"></div>
    </main>
  </div>

  <div id="palette" class="palette-wrap hidden">
    <div class="palette">
      <input type="text" id="palette-input" placeholder="Aller à… (module, modèle, action)">
      <div id="palette-results"></div>
    </div>
  </div>

  <div id="modal" class="modal-wrap hidden">
    <div class="modal-card" id="modal-card">
      <div class="modal-head"><h3 id="modal-title"></h3><button id="modal-close" class="btn btn-ghost">✕</button></div>
      <div id="modal-body" class="modal-body"></div>
    </div>
  </div>

  <div id="toast" class="hidden"></div>
</div>
<script src="/static/app.js"></script>
</body>
</html>
````

### `app/static/app.js`

````javascript
/* ISSINDUST-SPI v9 TAKT — frontend SPA zéro-dépendance (hors-ligne) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const fmtDA = (v) => new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 0 }).format(v || 0) + " DA";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { me: null, models: null, theme: localStorage.getItem("theme") || "dark", listState: {} };
document.body.dataset.theme = state.theme;

function setSidebarOpen(open) {
  document.body.classList.toggle("sidebar-open", Boolean(open));
  const button = $("#btn-menu");
  if (button) button.setAttribute("aria-expanded", String(Boolean(open)));
}
$("#btn-menu").addEventListener("click", () => setSidebarOpen(!document.body.classList.contains("sidebar-open")));
$("#sidebar-backdrop").addEventListener("click", () => setSidebarOpen(false));
window.addEventListener("resize", () => { if (window.innerWidth > 760) setSidebarOpen(false); });

async function api(path, opts = {}) {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401) { showLogin(); throw new Error("Session expirée"); }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch {}
    if (res.status === 403 && msg.includes("Changement de mot de passe requis")) {
      $("#btn-pwd").click();  // v8 : le logiciel force le changement du mot de passe initial
    }
    throw new Error(msg);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("json") ? res.json() : res.text();
}

function toast(msg, kind = "") {
  const t = $("#toast");
  t.textContent = msg;
  t.className = kind;
  clearTimeout(t._tm);
  t._tm = setTimeout(() => t.classList.add("hidden"), 3200);
}

async function downloadCsv(model) {
  try {
    const res = await fetch(`/api/exports/${model}.csv`);
    if (!res.ok) throw new Error("Export impossible");
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${model}.csv`;
    a.click();
    toast("Export CSV généré", "ok");
  } catch (e) { toast(e.message, "err"); }
}

/* ================= AUTH ================= */
function showLogin() { $("#login-view").classList.remove("hidden"); $("#main-view").classList.add("hidden"); }
function showMain() { $("#login-view").classList.add("hidden"); $("#main-view").classList.remove("hidden"); }

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    state.me = await api("/auth/login", { method: "POST", body: { username: $("#login-user").value, password: $("#login-pass").value } });
    await boot();
  } catch (err) {
    const el = $("#login-error");
    el.textContent = err.message;
    el.classList.remove("hidden");
  }
});

$("#btn-logout").addEventListener("click", async () => { await api("/auth/logout", { method: "POST" }); state.me = null; showLogin(); });

$("#btn-theme").addEventListener("click", () => {
  state.theme = state.theme === "dark" ? "light" : "dark";
  document.body.dataset.theme = state.theme;
  localStorage.setItem("theme", state.theme);
  route();
});

$("#btn-pwd").addEventListener("click", () => {
  openModal("Changer mon mot de passe", `
    <label>Ancien mot de passe</label><input type="password" id="pwd-old">
    <label>Nouveau mot de passe (8 caractères min.)</label><input type="password" id="pwd-new">
    <div class="form-actions"><button class="btn btn-primary" id="pwd-save">Enregistrer</button></div>`);
  $("#pwd-save").onclick = async () => {
    try {
      await api("/auth/change-password", { method: "POST", body: { old_password: $("#pwd-old").value, new_password: $("#pwd-new").value } });
      closeModal(); toast("Mot de passe modifié", "ok");
    } catch (e) { toast(e.message, "err"); }
  };
});

/* ================= NAVIGATION ================= */
const MODULE_LABELS = {
  dashboard: "Command Center", ventes: "Ventes", achats: "Achats", stocks: "Stocks",
  production: "Production verre", equipements: "Équipements", finance: "Finance",
  gouvernance: "Gouvernance", qms: "Qualité & HSE", i5: "Industrie 5.0", admin: "Administration",
};
const MODULE_ICONS = { dashboard: "⚡", ventes: "🧾", achats: "🤝", stocks: "📦", production: "🏭", equipements: "⚙️", finance: "📈", gouvernance: "🧭", qms: "🏅", i5: "🌱", admin: "🔐" };

function buildNav() {
  const groups = {};
  for (const [name, spec] of Object.entries(state.models)) {
    (groups[spec.module] = groups[spec.module] || []).push([name, spec]);
  }
  const order = ["dashboard", ...Object.keys(MODULE_LABELS).filter((m) => m !== "dashboard")];
  const nav = $("#side-nav");
  nav.innerHTML = "";
  for (const mod of order) {
    const items = mod === "dashboard" ? [] : groups[mod] || [];
    if (mod !== "dashboard" && !items.length) continue;
    const g = document.createElement("div");
    g.className = "nav-group";
    g.innerHTML = `<div class="nav-group-title">${MODULE_ICONS[mod]} ${MODULE_LABELS[mod]}</div>`;
    if (mod === "dashboard") {
      g.innerHTML += `<button class="nav-item" data-route="dashboard"><span class="nav-ico">⚡</span>Command Center</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/daily_management_view"><span class="nav-ico">🧭</span>Revue quotidienne SQCDP</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/management_scorecard_view"><span class="nav-ico">🎯</span>Scorecard stratégique</button>`;
    }
    for (const [name, spec] of items) {
      g.innerHTML += `<button class="nav-item" data-route="m/${name}"><span class="nav-ico">${spec.icon || "•"}</span>${esc(spec.label)}</button>`;
    }
    if (mod === "finance") {
      g.innerHTML += `<button class="nav-item" data-route="m/finance_view"><span class="nav-ico">📊</span>Plan & simulations</button>`;
    }
    if (mod === "equipements") {
      g.innerHTML += `<button class="nav-item" data-route="m/asset_operations_view"><span class="nav-ico">🛠️</span>Fiabilité & ordres maintenance</button>`;
    }
    if (mod === "production") {
      g.innerHTML += `<button class="nav-item" data-route="m/mes_andon_view"><span class="nav-ico">🚨</span>Board Andon</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/mes_oee_view"><span class="nav-ico">📈</span>OEE / TRS</button>`;
    }
    if (mod === "i5") {
      g.innerHTML += `<button class="nav-item" data-route="m/i5_carbon_view"><span class="nav-ico">🌱</span>Carbone & énergie</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/i5_skills_view"><span class="nav-ico">🧑‍🏭</span>Compétences (I5.0)</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/i5_development_view"><span class="nav-ico">🎓</span>Parcours de formation</button>`;
    }
    nav.appendChild(g);
  }
  $$(".nav-item", nav).forEach((b) => (b.onclick = () => { setSidebarOpen(false); location.hash = "#/" + b.dataset.route; }));
}

async function boot() {
  state.me = await api("/me").then((r) => { state.me = { ...state.me, ...r.user, permissions: r.permissions, settings: r.settings }; return state.me; });
  state.models = await api("/models");
  $("#side-version").textContent = `v${(await api("/health").catch(() => ({ version: "9.0" }))).version || ""}`;
  $("#topbar-user").textContent = `${state.me.nom || state.me.username} · ${state.me.role}`;
  buildNav();
  showMain();
  route();
}

window.addEventListener("hashchange", route);

async function route() {
  if (!state.me) return;
  setSidebarOpen(false);
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.route === location.hash.replace(/^#\//, "")));
  const h = location.hash.replace(/^#\//, "");
  const c = $("#content");
  c.setAttribute("aria-busy", "true");
  c.innerHTML = `<div class="card">Chargement…</div>`;
  try {
    if (!h || h === "dashboard") await renderDashboard(c);
    else if (h === "m/daily_management_view") await renderDailyManagement(c);
    else if (h === "m/management_scorecard_view") await renderScorecard(c);
    else if (h === "m/asset_operations_view") await renderAssetOperations(c);
    else if (h === "m/finance_view") await renderFinance(c);
    else if (h === "m/mes_andon_view") await renderAndon(c);
    else if (h === "m/mes_oee_view") await renderOEE(c);
    else if (h === "m/i5_carbon_view") await renderCarbon(c);
    else if (h === "m/i5_skills_view") await renderSkills(c);
    else if (h === "m/i5_development_view") await renderDevelopment(c);
    else if (h.startsWith("m/")) await renderModel(c, h.slice(2));
    else c.innerHTML = `<div class="card">Vue inconnue</div>`;
  } catch (e) { c.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p></div>`; }
  finally { c.setAttribute("aria-busy", "false"); }
}

/* ================= DASHBOARD ================= */
async function renderDashboard(c) {
  const d = await api("/dashboard/summary");
  const kpi = (label, value, hint, cls = "") => `<div class="kpi ${cls}"><div class="kpi-label">${label}</div><div class="kpi-value">${value}</div><div class="kpi-hint">${hint || ""}</div></div>`;
  const jalonRow = (j) => {
    const start = new Date(j.date_debut || "2026-01-01"), end = new Date(j.date_fin || "2026-12-31");
    const now = Date.now();
    const total = end - start || 1;
    const done = Math.min(1, Math.max(0, (now - start) / total));
    const left = done * 100 * (1 - (j.progress_pct || 0) / 100);
    return `<div class="gantt-row"><span class="gantt-label" title="${esc(j.titre)}">${esc(j.titre)}</span>
      <div class="gantt-track"><div class="gantt-bar" style="left:${(j.progress_pct || 0) / 2}%;width:${Math.max(3, (j.progress_pct || 0) / 2)}%;"></div>
      <div class="gantt-bar" style="left:${(j.progress_pct || 0) / 2 + left / 2}%;width:${Math.max(0, left / 2)}%;background:var(--i-border);"></div></div>
      <span class="gantt-pct">${j.progress_pct || 0}%</span></div>`;
  };
  c.innerHTML = `
    <div class="page-head"><h2>⚡ Command Center</h2><span class="spacer"></span>
      <button class="btn btn-sm" id="dash-backup">💾 Sauvegarde DB</button>
      <button class="btn btn-sm" id="dash-audit">🛡 Intégrité audit</button>
      <button class="btn btn-sm" id="dash-bi-export">⬇ CSV BI agrégé · 90 j</button>
      <button class="btn btn-sm" id="dash-refresh">↻ Actualiser</button></div>
    <div class="kpi-grid">
      ${kpi("CA facturé", fmtDA(d.ca_facture), "hors brouillons/annulés")}
      ${kpi("Encaissé", fmtDA(d.encaisse), "paiements clients reçus", "ok")}
      ${kpi("Créances", fmtDA(d.creances), `${d.factures_impayees} facture(s) impayée(s)`, d.creances > 0 ? "warn" : "ok")}
      ${kpi("Dettes fournisseurs", fmtDA(d.dettes_fournisseurs), "soldes restants", d.dettes_fournisseurs > d.encaisse ? "bad" : "")}
      ${kpi("Stocks critiques", d.stocks_critiques, "articles ≤ stock min", d.stocks_critiques ? "warn" : "ok")}
      ${kpi("Risques critiques", d.risques_critiques, "score P×I ≥ 15", d.risques_critiques ? "bad" : "ok")}
      ${kpi("OF en cours", d.of_ouverts, "ordres de fabrication ouverts")}
      ${kpi("Non-conformités", d.non_conformites, "CQ enregistrés NC", d.non_conformites ? "warn" : "ok")}
      ${kpi("OEE moyen 30 j", d.oee_moyen_30j === null ? "n/d" : d.oee_moyen_30j + " %", "Dispo × Perf × Qual", d.oee_moyen_30j !== null && d.oee_moyen_30j < 65 ? "bad" : "ok")}
      ${kpi("Andon rouge", d.andon_rouges, "signaux actifs", d.andon_rouges ? "bad" : "ok")}
    </div>
    <div class="dash-grid">
      <div class="card full"><h3>🚩 Jalons projet (avancement réel vs plan)</h3>
        ${d.jalons.map(jalonRow).join("") || "Aucun jalon"}</div>
      <div class="card"><h3>📊 Charge ateliers — capacité vs HARA HACHI BU (80 %)</h3>
        ${svgBars(d.capacites.map((x) => ({ label: x.atelier, a: x.cap_nominale, b: x.hara_hachi_bu, unit: x.unite })))}</div>
      <div class="card"><h3>🧭 Activité 7 jours (audit trail)</h3>
        ${d.activite_7j.map((x) => `<div class="gantt-row"><span class="gantt-label">${esc(x.action)}</span><div class="gantt-track"><div class="gantt-bar" style="width:${Math.min(100, x.n * 12)}%"></div></div><span class="gantt-pct">${x.n}</span></div>`).join("") || "Aucune activité"}</div>
      <div class="card full"><h3>🕘 Traçabilité récente</h3><div class="table-wrap"><table>
        <thead><tr><th>Horodatage</th><th>Utilisateur</th><th>Action</th><th>Entité</th><th>ID</th></tr></thead>
        <tbody>${d.activite_recente.map((r) => `<tr><td>${esc(r.ts)}</td><td>${esc(r.user)}</td><td><span class="badge info">${esc(r.action)}</span></td><td>${esc(r.entity)}</td><td>${esc(r.entity_id)}</td></tr>`).join("")}</tbody>
      </table></div></div>
    </div>`;
  $("#dash-audit").onclick = async () => {
    try { const r = await api("/admin/audit-verify"); toast(r.message, r.integre ? "ok" : "err"); }
    catch (e) { toast(e.message, "err"); }
  };
  $("#dash-refresh").onclick = route;
  $("#dash-bi-export").onclick = () => { window.location.href = "/api/analytics/operations.csv?jours=90"; };
  $("#dash-backup").onclick = async () => {
    try { const r = await api("/admin/backup", { method: "POST" }); toast("Sauvegarde : " + r.path, "ok"); }
    catch (e) { toast(e.message, "err"); }
  };
}

async function renderAssetOperations(c) {
  const d = await api("/mes/asset-operations");
  const pClass = (p) => p === "P1" ? "bad" : p === "P2" ? "warn" : "info";
  const down = d.equipements.filter((e) => e.etat === "EN_PANNE").length;
  const noHistory = d.equipements.filter((e) => !e.nb_correctives).length;
  c.innerHTML = `
    <div class="page-head"><h2>🛠️ Fiabilité des actifs & ordres de maintenance</h2><span class="spacer"></span>
      <button class="btn btn-primary btn-sm" id="asset-order-new">＋ Nouvel ordre de travail</button>
      <button class="btn btn-sm" id="asset-refresh">↻ Actualiser</button></div>
    <p class="management-note">Vue inspirée des workflows maintenance et de l'évaluation par preuves : événement observé → priorité → ordre de travail → critère de remise en service → preuve. Les alertes utilisent les fiches saisies; elles ne prédisent pas les pannes et ne remplacent ni diagnostic technique ni procédure HSE.</p>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Équipements recensés</div><div class="kpi-value">${d.equipements.length}</div><div class="kpi-hint">registre des actifs</div></div>
      <div class="kpi ${down ? "bad" : ""}"><div class="kpi-label">Déclarés en panne</div><div class="kpi-value">${down}</div><div class="kpi-hint">état saisi dans la fiche équipement</div></div>
      <div class="kpi ${d.ordres_ouverts.some((o) => o.priorite === "P1") ? "warn" : ""}"><div class="kpi-label">Ordres ouverts</div><div class="kpi-value">${d.ordres_ouverts.length}</div><div class="kpi-hint">dont P1 : ${d.ordres_ouverts.filter((o) => o.priorite === "P1").length}</div></div>
      <div class="kpi"><div class="kpi-label">Historique correctif absent</div><div class="kpi-value">${noHistory}</div><div class="kpi-hint">n/d ≠ aucun risque</div></div>
    </div>
    <div class="card"><div class="management-section-head"><h3>Signaux à examiner — règles explicites, non prédictives</h3><span class="badge">${d.alertes.length} signal(aux)</span></div>
      ${d.alertes.length ? `<div class="action-list">${d.alertes.map((a, i) => `<article class="action-row ${pClass(a.priorite)}">
        <div class="action-priority"><span class="badge ${pClass(a.priorite)}">${esc(a.priorite)}</span><small>${esc(a.equipement)} · ${esc(a.atelier || "atelier n/d")}</small></div>
        <div class="action-copy"><b>${esc(a.motif)}</b><p>${esc(a.preuve)}</p><small>À vérifier : ${esc(a.action)}</small></div>
        <button class="btn btn-sm asset-create-order" data-index="${i}">Créer OT →</button></article>`).join("")}</div>`
        : `<p class="empty-state">Aucun signal de maintenance calculé à partir des données présentes. Cela ne remplace pas l'inspection planifiée de l'atelier.</p>`}</div>
    <div class="card"><div class="management-section-head"><h3>Parc équipement</h3><span class="management-footnote">Score heuristique transparent, non calibré et non prédictif.</span></div>
      ${d.equipements.length ? `<div class="table-wrap"><table><thead><tr><th>Actif / atelier</th><th>État saisi</th><th>Criticité déclarée</th><th>OT ouverts</th><th>Pannes correctives enregistrées</th><th>Dernier correctif</th><th>Score indicatif</th><th>Fiabilité</th></tr></thead><tbody>
      ${d.equipements.map((a) => `<tr class="asset-edit-row" data-id="${esc(a.id)}"><td><b>${esc(a.designation)}</b><small>${esc(a.atelier || "Atelier non renseigné")}</small></td><td>${esc(a.etat || "n/d")}</td><td>${esc(a.criticite ?? "n/d")}/5</td><td>${a.ordres_ouverts.length}</td><td>${a.nb_correctives}</td><td>${esc(a.dernier_correctif || "n/d")}</td><td>${a.score_sante_heuristique}/100</td><td><span class="badge ${a.etat_fiabilite === "URGENT" ? "bad" : a.etat_fiabilite === "SURVEILLER" ? "warn" : "info"}">${esc(a.etat_fiabilite)}</span></td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty-state">Aucun équipement enregistré.</p>`}</div>
    <div class="card"><div class="management-section-head"><h3>Backlog des ordres de travail</h3><button class="btn btn-sm" id="asset-order-list">Ouvrir le registre →</button></div>
      ${d.ordres_ouverts.length ? `<div class="table-wrap"><table><thead><tr><th>OT</th><th>Actif</th><th>Type</th><th>Priorité</th><th>Échéance</th><th>État</th><th>Motif</th></tr></thead><tbody>
      ${d.ordres_ouverts.map((o) => `<tr class="work-order-row" data-id="${esc(o.id)}"><td><b>${esc(o.id)}</b></td><td>${esc(d.equipements.find((a) => a.id === o.equipement_id)?.designation || o.equipement_id)}</td><td>${esc(o.type_ordre)}</td><td><span class="badge ${pClass(o.priorite)}">${esc(o.priorite)}</span></td><td>${esc(o.date_prevue || "Non planifiée")}</td><td>${esc(o.statut)}</td><td>${esc(o.symptome)}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty-state">Aucun ordre ouvert enregistré.</p>`}</div>
    <p class="management-footnote">${esc(d.methodologie)}</p>`;
  $("#asset-order-new").onclick = () => formModal("maintenance_work_orders", null, { date_ouverture: d.date, type_ordre: "PREVENTIF", priorite: "P2", statut: "PLANIFIE" });
  $("#asset-refresh").onclick = route;
  $("#asset-order-list").onclick = () => { location.hash = "#/m/maintenance_work_orders"; };
  $$(".asset-create-order", c).forEach((button) => button.addEventListener("click", (event) => {
    event.stopPropagation();
    const alert = d.alertes[Number(button.dataset.index)];
    formModal("maintenance_work_orders", null, { equipement_id: alert.equipement_id, date_ouverture: d.date,
      type_ordre: "CORRECTIF", priorite: alert.priorite, statut: "PLANIFIE", symptome: `${alert.motif} — ${alert.preuve}` });
  }));
  $$(".asset-edit-row", c).forEach((row) => row.addEventListener("click", () => formModal("equipements", row.dataset.id)));
  $$(".work-order-row", c).forEach((row) => row.addEventListener("click", () => formModal("maintenance_work_orders", row.dataset.id)));
}

async function renderDailyManagement(c) {
  const d = await api("/management/daily");
  const kpi = (label, value, hint, cls = "") => `<div class="kpi ${cls}"><div class="kpi-label">${esc(label)}</div><div class="kpi-value">${esc(value)}</div><div class="kpi-hint">${esc(hint || "")}</div></div>`;
  const priorityClass = (p) => p === "P1" ? "bad" : p === "P2" ? "warn" : "info";
  c.innerHTML = `
    <div class="page-head"><h2>🧭 Revue quotidienne — SQCDP</h2><span class="spacer"></span>
      <span class="badge info">${esc(d.cadence)} · ${esc(d.date)}</span><button class="btn btn-sm" id="daily-refresh">↻ Actualiser</button></div>
    <p class="management-note">Rituel de pilotage basé sur les faits enregistrés : Sécurité, Qualité, Coût, Délai, Personnes. Chaque alerte doit être confirmée sur le terrain et affectée à un responsable.</p>
    <div class="kpi-grid">
      ${kpi("Andon actifs", d.summary.andon_actifs, "signal atelier", d.summary.andon_actifs ? "bad" : "ok")}
      ${kpi("NC ouvertes", d.summary.nc_ouvertes, "NON_CONFORME non clôturées", d.summary.nc_ouvertes ? "warn" : "ok")}
      ${kpi("Événements HSE ouverts", d.summary.evenements_hse_ouverts, "événements à suivre", d.summary.evenements_hse_ouverts ? "bad" : "ok")}
      ${kpi("OF en retard", d.summary.of_en_retard, "échéance passée", d.summary.of_en_retard ? "bad" : "ok")}
      ${kpi("OT maintenance P1 / en retard", d.summary.ordres_maintenance_a_traiter, "prioritaire ou échéance dépassée", d.summary.ordres_maintenance_a_traiter ? "warn" : "ok")}
      ${kpi("Formations à replanifier", d.summary.formations_en_retard, "action échue, revue avec la personne", d.summary.formations_en_retard ? "warn" : "ok")}
      ${kpi("Stocks sous seuil", d.summary.stocks_sous_seuil, "mini de réapprovisionnement", d.summary.stocks_sous_seuil ? "warn" : "ok")}
      ${kpi("OEE / TRS 30 j", d.summary.oee_30j_pct === null ? "n/d" : `${d.summary.oee_30j_pct} %`, "pondéré par les relevés disponibles")}
      ${kpi("Créances ouvertes", fmtDA(d.summary.creances_dzd), "factures émises non soldées")}
    </div>
    <div class="card"><div class="management-section-head"><h3>File d'actions priorisées</h3><span class="badge">${d.actions.length} action(s)</span></div>
      ${d.actions.length ? `<div class="action-list">${d.actions.map((a) => `<article class="action-row ${priorityClass(a.priorite)}">
        <div class="action-priority"><span class="badge ${priorityClass(a.priorite)}">${esc(a.priorite)}</span><small>${esc(a.categorie)}</small></div>
        <div class="action-copy"><b>${esc(a.titre)}</b><p>${esc(a.detail)}</p><small>Prochaine étape : ${esc(a.prochaine_action)}</small></div>
        <button class="btn btn-sm action-open" data-route="${esc(a.route)}">Ouvrir →</button></article>`).join("")}</div>`
        : `<p class="empty-state">Aucune alerte métier détectée dans les données saisies. Cela ne remplace pas la tournée terrain.</p>`}</div>
    ${d.lacunes_de_donnees.length ? `<div class="card"><h3>Couverture des données à renforcer</h3><p class="management-note">Une absence de relevé signifie « inconnu », pas « conforme ».</p>
      <div class="data-gap-list">${d.lacunes_de_donnees.map((g) => `<button class="data-gap" data-route="${esc(g.route)}"><b>${esc(g.domaine)}</b><span>${esc(g.message)}</span><i>Compléter →</i></button>`).join("")}</div></div>` : ""}
    <p class="management-footnote">${esc(d.note)}</p>`;
  $("#daily-refresh").onclick = route;
  $$("[data-route]", c).forEach((button) => button.addEventListener("click", () => { location.hash = `#/${button.dataset.route}`; }));
}

async function renderScorecard(c) {
  const d = await api("/management/scorecard?jours=30");
  const formatMetric = (m) => {
    if (m.valeur === null || m.valeur === undefined) return "n/d";
    if (m.unite === "DZD") return fmtDA(m.valeur);
    return `${new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 2 }).format(m.valeur)} ${m.unite}`;
  };
  const axisClass = (axis) => ({ FINANCE: "score-finance", "FLUX INDUSTRIEL": "score-flow", QUALITÉ: "score-quality", HUMAIN: "score-people", DURABILITÉ: "score-green" }[axis] || "");
  c.innerHTML = `
    <div class="page-head"><h2>🎯 Scorecard stratégique — modèle équilibré</h2><span class="spacer"></span>
      <button class="btn btn-primary btn-sm" id="objective-new">＋ Nouvel objectif</button><button class="btn btn-sm" id="scorecard-refresh">↻ Actualiser</button></div>
    <p class="management-note">Lecture direction : performance financière et valeur créée, fluidité industrielle, qualité, développement des personnes et impact environnemental. Les données manquantes restent explicitement « n/d ».</p>
    <div class="scorecard-grid">${d.metrics.map((m) => `<article class="scorecard-card ${axisClass(m.axe)}">
      <div class="scorecard-axis">${esc(m.axe)}</div><h3>${esc(m.indicateur)}</h3><div class="scorecard-value">${esc(formatMetric(m))}</div>
      <div class="scorecard-meta">${m.cible === null ? "Cible à définir par la direction" : `Référence indicative : ${m.cible} ${esc(m.unite)}`}</div>
      <p>${esc(m.formule)}</p><small>Source : ${esc(m.source)} · ${esc(m.etat)}</small></article>`).join("")}</div>
    <div class="card"><div class="management-section-head"><h3>Objectifs stratégiques actifs — Hoshin / OKR</h3>
      <span class="badge ${d.objectifs_en_retard ? "warn" : "info"}">${d.objectifs_actifs.length} actifs · ${d.objectifs_en_retard} en retard</span></div>
      ${d.objectifs_actifs.length ? `<div class="table-wrap"><table><thead><tr><th>Axe</th><th>Objectif</th><th>Indicateur</th><th>Départ</th><th>Cible</th><th>Actuel</th><th>Progression</th><th>Échéance</th><th>Responsable</th><th>État</th></tr></thead><tbody>
      ${d.objectifs_actifs.map((o) => `<tr data-id="${esc(o.id)}" class="objective-row"><td>${esc(o.axe)}</td><td><b>${esc(o.objectif)}</b></td><td>${esc(o.indicateur || "")}</td>
        <td>${o.valeur_initiale ?? "n/d"} ${esc(o.unite || "")}</td><td>${o.valeur_cible ?? "n/d"} ${esc(o.unite || "")}</td><td>${o.valeur_actuelle ?? "n/d"} ${esc(o.unite || "")}</td>
        <td>${o.progression_pct === null ? "n/d" : `${o.progression_pct} %`}</td><td>${esc(o.date_echeance || "—")}</td><td>${esc(o.responsable || "À affecter")}</td><td><span class="badge ${o.statut === "À_RISQUE" ? "warn" : "info"}">${esc(o.statut || "À_DÉMARRER")}</span></td></tr>`).join("")}</tbody></table></div>`
        : `<p class="empty-state">Aucun objectif actif. Créez des objectifs mesurables, avec propriétaire, échéance, source de preuve et cadence de revue.</p>`}</div>
    <div class="card scorecard-principles"><h3>Règles de gouvernance des indicateurs</h3><ul>${d.principes.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>`;
  $("#objective-new").onclick = () => formModal("strategic_objectives", null);
  $("#scorecard-refresh").onclick = route;
  $$(".objective-row", c).forEach((row) => row.addEventListener("click", () => formModal("strategic_objectives", row.dataset.id)));
}

/* ---------- mini-charts SVG zéro-dépendance ---------- */
function svgBars(data) {
  if (!data.length) return "Aucune donnée";
  const max = Math.max(...data.map((d) => Math.max(d.a || 0, d.b || 0))) || 1;
  const rows = data.map((d) => {
    const w1 = ((d.a || 0) / max) * 70, w2 = ((d.b || 0) / max) * 70;
    return `<div class="gantt-row"><span class="gantt-label">${esc(d.label)} <span style="color:var(--i-muted)">${esc(d.unit || "")}</span></span>
      <div class="gantt-track" style="height:16px"><div class="gantt-bar" style="width:${w1}%;background:var(--i-accent)"></div>
      <div class="gantt-bar" style="width:${w2}%;background:var(--i-warn);top:6px;height:4px"></div></div>
      <span class="gantt-pct">${d.a || 0}</span></div>`;
  });
  return rows.join("") + `<div class="chart-legend"><span><span class="dot" style="background:var(--i-accent)"></span>Capacité nominale</span><span><span class="dot" style="background:var(--i-warn)"></span>Charge optimale 80 % (HARA HACHI BU)</span></div>`;
}

/* ================= MODÈLES GÉNÉRIQUES ================= */
async function renderModel(c, model) {
  const spec = state.models[model];
  if (!spec) { c.innerHTML = `<div class="card">Modèle inconnu</div>`; return; }
  const view = state.listState[model] || (state.listState[model] = { q: "", offset: 0 });
  const q = view.q;
  const pageSize = 50;
  const offset = view.offset;
  const data = await api(`/${model}?q=${encodeURIComponent(q)}&limit=${pageSize}&offset=${offset}`);
  const fields = Object.entries(spec.fields).filter(([k, f]) => f.type !== "textarea" && f.type !== "password");
  const cols = fields.slice(0, 7);
  const refNames = await loadRefNames(model, data.items);

  c.innerHTML = `
    <div class="page-head"><h2>${spec.icon || "•"} ${esc(spec.label)}</h2>
      <input id="m-search" placeholder="Rechercher…" value="${esc(q)}" style="max-width:220px">
      <span class="spacer"></span>
      <span class="badge info">${data.total} enregistrement(s)</span>
      <button class="btn btn-sm" id="m-export">⬇ CSV</button>
      ${spec.read_only ? "" : `<button class="btn btn-primary btn-sm" id="m-new">＋ Nouveau</button>`}
    </div>
    ${modelToolbar(model)}
    <div class="table-wrap"><table><thead><tr>
      <th>ID</th>${cols.map(([k, f]) => `<th>${esc(f.label)}</th>`).join("")}<th></th></tr></thead>
      <tbody>${data.items.map((row) => `<tr data-id="${esc(row.id)}">
        <td><b>${esc(row.id)}</b></td>
        ${cols.map(([k]) => `<td>${fmtCell(model, k, row[k], refNames)}</td>`).join("")}
        <td>›</td></tr>`).join("") || `<tr><td colspan="9" style="color:var(--i-muted)">Aucun enregistrement</td></tr>`}</tbody>
    </table></div>
    <div class="table-pagination">
      <span>Affichage ${data.total ? offset + 1 : 0}–${Math.min(offset + data.items.length, data.total)} sur ${data.total}</span>
      <div><button class="btn btn-sm" id="m-prev" ${offset <= 0 ? "disabled" : ""}>← Précédent</button>
      <button class="btn btn-sm" id="m-next" ${offset + data.items.length >= data.total ? "disabled" : ""}>Suivant →</button></div>
    </div>`;

  $("#m-export").onclick = () => downloadCsv(model);
  if ($("#m-new")) $("#m-new").onclick = () => formModal(model, null);
  $("#m-search").oninput = debounce((e) => { view.q = e.target.value; view.offset = 0; route(); }, 350);
  $("#m-prev").onclick = () => { view.offset = Math.max(0, offset - pageSize); route(); };
  $("#m-next").onclick = () => { if (offset + data.items.length < data.total) { view.offset = offset + pageSize; route(); } };
  $$("tbody tr[data-id]", c).forEach((tr) => (tr.onclick = () => formModal(model, tr.dataset.id)));
  attachToolbar(model, c);
}

function modelToolbar(model) {
  const bars = {
    cutting_plans: `<div class="card"><h3>✂️ Optimiseur de coupe</h3>
      <div class="form-2col">
        <div><label>Largeur feuille (mm)</label><input id="cut-w" type="number" value="3210"></div>
        <div><label>Hauteur feuille (mm)</label><input id="cut-h" type="number" value="2250"></div>
        <div><label>Coût matière DA/m²</label><input id="cut-cost" type="number" value="0"></div>
        <div><label>Marge %</label><input id="cut-margin" type="number" value="35"></div>
      </div>
      <label>Pièces (une par ligne : largeur, hauteur, quantité)</label>
      <textarea id="cut-pieces" rows="3" placeholder="1200,600,4&#10;900,450,2"></textarea>
      <div class="form-actions"><button class="btn btn-primary" id="cut-run">Calculer rendement</button></div>
      <div id="cut-result"></div></div>`,
    equipement_devis: `<div class="card"><h3>⚖️ Comparaison multicritère des devis (score /100)</h3>
      <p style="color:var(--i-muted);margin-bottom:8px">Ouvre un devis enregistré puis clique « Comparer tous les devis » (pondération 25 % prix · 20 % qualité · 18 % efficacité · 15 % SAV · 10 % délai · 7 % garantie · 5 % énergie).</p>
      <div class="form-actions"><button class="btn btn-primary" id="eq-compare">Comparer tous les devis</button></div>
      <div id="eq-result"></div></div>`,
    supplier_offers: `<div class="card"><h3>🤝 Score BATNA</h3>
      <div class="form-2col">
        ${["technique", "prix", "sav", "garantie", "pieces", "delai", "formation", "references", "paiement"].map((k) => `<div><label>${k} /5</label><input type="number" min="0" max="5" step="0.5" value="3" id="batna-${k}"></div>`).join("")}
      </div>
      <div class="form-actions"><button class="btn btn-primary" id="batna-run">Calculer score & décision</button></div>
      <div id="batna-result"></div></div>`,
    articles: `<div class="card"><h3>📚 Classification ABC (valeur de stock)</h3>
      <div class="form-actions"><button class="btn btn-primary" id="abc-run">Classifier</button></div>
      <div id="abc-result"></div></div>`,
  };
  return bars[model] || "";
}

function attachToolbar(model, c) {
  const on = (id, fn) => { const el = $(id, c); if (el) el.onclick = fn; };
  if (model === "cutting_plans") {
    on("#cut-run", async () => {
      const pieces = $("#cut-pieces").value.trim().split("\n").filter(Boolean).map((l) => {
        const [w, h, q] = l.split(",").map((x) => parseFloat(x.trim()));
        return { largeur: w, hauteur: h, quantite: q || 1 };
      });
      try {
        const r = await api("/compute/cutting", { method: "POST", body: { largeur_feuille_mm: +$("#cut-w").value, hauteur_feuille_mm: +$("#cut-h").value, pieces, cout_m2: +$("#cut-cost").value, marge_pct: +$("#cut-margin").value } });
        $("#cut-result").innerHTML = `<div class="table-wrap"><table class="score-table"><tbody>
          <tr><td>Surface utile</td><td class="num">${r.surface_utile} m²</td><td>Feuilles nécessaires</td><td class="num">${r.nb_feuilles}</td></tr>
          <tr><td>Rendement matière</td><td class="num"><b>${r.rendement_pct} %</b></td><td>Chutes</td><td class="num">${r.surface_chute} m²</td></tr>
          <tr><td>Coût matière</td><td class="num">${fmtDA(r.cout_matiere)}</td><td>Prix recommandé</td><td class="num"><b>${fmtDA(r.prix_recommande)}</b></td></tr>
          <tr><td>Statut</td><td colspan="3"><span class="badge ${r.rendement_pct >= 88 ? "ok" : r.rendement_pct >= 75 ? "warn" : "bad"}">${r.statut}</span></td></tr>
        </tbody></table></div>`;
      } catch (e) { toast(e.message, "err"); }
    });
  }
  if (model === "equipement_devis") {
    on("#eq-compare", async () => {
      const all = await api("/equipement_devis?q=");
      try {
        const r = await api("/compute/equipment-score", { method: "POST", body: { offres: all.items } });
        $("#eq-result").innerHTML = `<div class="table-wrap"><table class="score-table"><thead><tr><th>Fournisseur</th><th>Coût total TTC</th><th>Délai (j)</th><th>Score</th><th>Décision</th></tr></thead><tbody>
          ${r.map((o) => `<tr><td>${esc(o.fournisseur_nom || o.fournisseur_id)}</td><td class="num">${fmtDA(o.cout_total)}</td><td class="num">${o.delai_jours}</td><td class="num"><b>${o.score_global}</b></td><td><span class="badge ${o.score_global >= 75 ? "ok" : o.score_global >= 60 ? "warn" : "bad"}">${o.decision}</span></td></tr>`).join("")}
        </tbody></table></div>`;
      } catch (e) { toast(e.message, "err"); }
    });
  }
  if (model === "supplier_offers") {
    on("#batna-run", async () => {
      const body = {};
      ["technique", "prix", "sav", "garantie", "pieces", "delai", "formation", "references", "paiement"].forEach((k) => (body[k] = +$(`#batna-${k}`).value));
      const r = await api("/compute/batna", { method: "POST", body });
      $("#batna-result").innerHTML = `<p style="margin-top:10px">Score : <b>${r.score} /5</b> — Décision : <span class="badge ${r.score >= 4.2 ? "ok" : r.score >= 3.5 ? "info" : "bad"}">${r.decision}</span></p>`;
    });
  }
  if (model === "articles") {
    on("#abc-run", async () => {
      const r = await api("/compute/abc", { method: "POST" });
      const counts = { A: 0, B: 0, C: 0 };
      r.classes && Object.values(r.classes).forEach((k) => counts[k]++);
      $("#abc-result").innerHTML = `<p style="margin-top:10px">Classe A : <b>${counts.A}</b> · Classe B : <b>${counts.B}</b> · Classe C : <b>${counts.C}</b> <span style="color:var(--i-muted)">(A = 80 % de la valeur cumulée)</span></p>`;
    });
  }
}

function fmtCell(model, key, val, refNames) {
  if (val === null || val === undefined || val === "") return "";
  if (key.endsWith("_id") && refNames[key]) return esc(refNames[key][val] || val);
  if (typeof val === "number") return `<span class="num">${new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 2 }).format(val)}</span>`;
  if (key === "statut" || key === "resultat" || key === "etat" || key === "decision") {
    const cls = /PAYÉE|ACCEPTÉ|OK|TERMINÉ|RETENIR|FAIT|DISPONIBLE|OPÉRATIONNEL|EXCELLENT|CLOS|MAÎTRISÉ|LIVRÉE/.test(val) ? "ok"
      : /PARTIEL|NÉGOCIER|EN_COURS|PLANIFIÉ|OBSERVATION|BROUILLON|ENVOYÉ|OUVERT|BON/.test(val) ? "warn" : /ANNULÉ|REFUSÉ|NON|ÉVITER|EN_PANNE|ECART|URGENTE|RETARD|BLOQUÉ|EN_RETARD|À_ANALYSER/.test(val) ? "bad" : "info";
    return `<span class="badge ${cls}">${esc(val)}</span>`;
  }
  return esc(val);
}

async function loadRefNames(model, items) {
  const spec = state.models[model];
  const refs = [...new Set(Object.entries(spec.fields).filter(([, f]) => f.type === "ref").map(([, f]) => f.ref_model))];
  const names = {};
  for (const refModel of refs) {
    const refSpec = state.models[refModel];
    if (!refSpec) continue;
    try {
      const data = await api(`/${refModel}?limit=1000`);
      const tf = refSpec.title_field;
      names[refModel] = Object.fromEntries(data.items.map((r) => [r.id, r[tf] || r.id]));
    } catch { names[refModel] = {}; }
  }
  const out = {};
  for (const [k, f] of Object.entries(spec.fields)) {
    if (f.type === "ref") out[k] = names[f.ref_model] || {};
  }
  return out;
}

/* ---------- formulaire ---------- */
function openModal(title, bodyHtml, wide) {
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML = bodyHtml;
  $("#modal-card").classList.toggle("modal-wide", Boolean(wide));
  $("#modal").classList.remove("hidden");
  const firstField = $("input, select, textarea, button", $("#modal-body"));
  if (firstField) firstField.focus();
}
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modal-close").onclick = closeModal;
$("#modal").addEventListener("click", (e) => { if (e.target === $("#modal")) closeModal(); });

async function formModal(model, id, defaults = {}) {
  const spec = state.models[model];
  const item = id ? await api(`/${model}/${id}`) : { ...defaults };
  const title = (id ? "Modifier " : "Nouveau ") + spec.label + (id ? ` — ${id}` : "");
  const refOptions = {};
  for (const [k, f] of Object.entries(spec.fields)) {
    if (f.type === "ref" && f.ref_model) {
      try {
        const data = await api(`/${f.ref_model}?limit=1000`);
        refOptions[k] = data.items.map((r) => [r.id, `${r.id} — ${(r[state.models[f.ref_model].title_field] || "")}`]);
      } catch { refOptions[k] = []; }
    }
  }
  const fieldHtml = (k, f) => {
    const v = item[k] ?? f.default ?? "";
    const req = f.required ? "required" : "";
    if (f.type === "combo")
      return `<div><label>${esc(f.label)}</label><select name="${k}" ${req}>${f.options.map((o) => `<option ${String(v) === String(o) ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></div>`;
    if (f.type === "ref")
      return `<div><label>${esc(f.label)}</label><select name="${k}" ${req}><option value="">—</option>${(refOptions[k] || []).map(([id, label]) => `<option value="${esc(id)}" ${v === id ? "selected" : ""}>${esc(label)}</option>`).join("")}</select></div>`;
    if (f.type === "bool")
      return `<div><label>${esc(f.label)}</label><select name="${k}"><option value="1" ${v == 1 ? "selected" : ""}>Oui</option><option value="0" ${v == 0 ? "selected" : ""}>Non</option></select></div>`;
    if (f.type === "textarea")
      return `<div style="grid-column:1/-1"><label>${esc(f.label)}</label><textarea name="${k}" rows="3">${esc(v)}</textarea></div>`;
    if (f.type === "password")
      return `<div><label>${esc(f.label)}</label><input name="${k}" type="password" ${id ? "" : "required"} placeholder="${id ? "(inchangé)" : ""}"></div>`;
    const t = f.type === "number" ? "number" : f.type === "date" ? "date" : "text";
    return `<div><label>${esc(f.label)}</label><input name="${k}" type="${t}" value="${esc(v)}" step="${f.step || ""}" ${req}></div>`;
  };
  const fieldsHtml = Object.entries(spec.fields).map(([k, f]) => fieldHtml(k, f)).join("");
  const linesHtml = spec.lines ? `
    <h3 style="margin-top:16px">${esc(spec.lines.label)}</h3>
    <table class="lines-table" id="lines-table"><thead><tr>
      <th>Désignation</th><th>Qté</th><th>Prix unitaire</th><th>Remise %</th><th>TVA</th><th>Total HT</th><th></th></tr></thead>
    <tbody>${(item.lines || [{}, {}, {}]).map(lineRow).join("")}</tbody></table>
    <button class="btn btn-sm" id="line-add" style="margin-top:8px">＋ Ligne</button>
    <p style="margin-top:8px" id="lines-totals"></p>` : "";

  openModal(title, `
    <form id="item-form">
      <div class="form-2col">${fieldsHtml}</div>
      ${linesHtml}
      <div class="form-actions">
        ${id && !spec.no_edit ? `<button type="button" class="btn btn-danger" id="item-delete">Supprimer</button>` : ""}
        <button type="button" class="btn btn-ghost" id="item-cancel">Annuler</button>
        <button type="submit" class="btn btn-primary">Enregistrer</button>
      </div>
    </form>`, true);

  if (spec.lines) {
    const recalc = () => {
      let ht = 0, tva = 0;
      $$("#lines-table tbody tr").forEach((tr) => {
        const q = +$("input[name=l-quantite]", tr).value || 0;
        const pu = +$("input[name=l-prix_unitaire]", tr).value || 0;
        const rem = +$("input[name=l-remise_pct]", tr).value || 0;
        const tx = +$("select[name=l-tva_taux]", tr).value || 0;
        const total = q * pu * (1 - rem / 100);
        $("td.line-total", tr).textContent = new Intl.NumberFormat("fr-DZ").format(Math.round(total * 100) / 100);
        ht += total; tva += total * tx;
      });
      $("#lines-totals").innerHTML = `Total HT : <b>${fmtDA(ht)}</b> · TVA : <b>${fmtDA(tva)}</b> · TTC : <b>${fmtDA(ht + tva)}</b>`;
    };
    $("#lines-table").addEventListener("input", recalc);
    $("#lines-table").addEventListener("change", recalc);
    $("#lines-table").addEventListener("click", (event) => {
      const remove = event.target.closest(".line-remove");
      if (remove) { remove.closest("tr").remove(); recalc(); }
    });
    $("#line-add").onclick = () => { $("#lines-table tbody").insertAdjacentHTML("beforeend", lineRow({})); recalc(); };
    recalc();
  }

  $("#item-cancel").onclick = closeModal;
  const delBtn = $("#item-delete");
  if (delBtn) delBtn.onclick = async () => {
    if (!confirm(`Supprimer ${id} définitivement ?`)) return;
    try { await api(`/${model}/${id}`, { method: "DELETE" }); closeModal(); toast("Supprimé", "ok"); route(); }
    catch (e) { toast(e.message, "err"); }
  };
  $("#item-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const body = {};
    for (const [k, f] of Object.entries(spec.fields)) {
      if (!(k in fd) && f.type !== "password") continue;
      const raw = fd.get(k);
      if (f.type === "password") { if (raw) body[k] = raw; continue; }
      if (raw === "" && f.type === "number") body[k] = 0;
      else body[k] = raw;
    }
    try {
      let itemId = id;
      if (id) { await api(`/${model}/${id}`, { method: "PATCH", body }); }
      else { const r = await api(`/${model}`, { method: "POST", body }); itemId = r.id; }
      if (spec.lines) {
        const lines = $$("#lines-table tbody tr").map((tr) => ({
          designation: $("input[name=l-designation]", tr).value,
          quantite: +$("input[name=l-quantite]", tr).value || 0,
          prix_unitaire: +$("input[name=l-prix_unitaire]", tr).value || 0,
          remise_pct: +$("input[name=l-remise_pct]", tr).value || 0,
          tva_taux: +$("select[name=l-tva_taux]", tr).value || 0,
        })).filter((l) => l.designation || l.quantite);
        const fk = spec.lines.fk;
        await api(`/${model}/${itemId}/lines`, { method: "POST", body: { lines } });
      }
      closeModal();
      toast(`${spec.label} enregistré${itemId ? " : " + itemId : ""}`, "ok");
      route();
    } catch (err) { toast(err.message, "err"); }
  };
}

function lineRow(l) {
  return `<tr>
    <td><input name="l-designation" value="${esc(l.designation || "")}" placeholder="Désignation"></td>
    <td><input name="l-quantite" type="number" step="0.01" value="${l.quantite ?? 1}" style="width:80px"></td>
    <td><input name="l-prix_unitaire" type="number" step="1" value="${l.prix_unitaire ?? 0}" style="width:120px"></td>
    <td><input name="l-remise_pct" type="number" step="1" value="${l.remise_pct ?? 0}" style="width:70px"></td>
    <td><select name="l-tva_taux" style="width:70px"><option value="0.19" ${(l.tva_taux ?? 0.19) == 0.19 ? "selected" : ""}>19%</option><option value="0.09" ${(l.tva_taux ?? 0.19) == 0.09 ? "selected" : ""}>9%</option><option value="0" ${l.tva_taux == 0 ? "selected" : ""}>0%</option></select></td>
    <td class="line-total num">0</td>
    <td><button type="button" class="btn btn-ghost btn-sm line-remove" aria-label="Supprimer la ligne">✕</button></td>
  </tr>`;
}

/* ================= MES lean — Andon / OEE ================= */
const ANDON_COLORS = { ROUGE: "var(--i-danger)", ORANGE: "#f59e0b", JAUNE: "#eab308", VERT: "var(--i-ok)" };

async function renderAndon(c) {
  const d = await api("/mes/andon");
  const card = (s) => `
    <div class="card" style="border-left:4px solid ${ANDON_COLORS[s.niveau] || "var(--i-border)"}">
      <h3 style="margin:0">${esc(s.atelier)} · <span style="color:${ANDON_COLORS[s.niveau]}">${esc(s.niveau)}</span></h3>
      <p style="margin:6px 0"><b>${esc(s.motif)}</b>${s.poste ? " · " + esc(s.poste) : ""}</p>
      <p style="color:var(--i-muted);font-size:11px;margin:0 0 6px">Signalé le ${esc(s.date_signal)} par ${esc(s.signal_par || "?")} · statut ${esc(s.statut)}</p>
      ${s.statut !== "RESOLU" ? `<button class="btn btn-sm btn-primary andon-resolve" data-id="${esc(s.id)}">✔ Marquer résolu</button>` : ""}
    </div>`;
  c.innerHTML = `
    <div class="page-head"><h2>🚨 Board Andon — signaux d'atelier en temps réel</h2><span class="spacer"></span>
      <span class="badge" style="background:${ANDON_COLORS.ROUGE};color:#fff">${d.comptes.ROUGE} rouge</span>
      <span class="badge" style="background:${ANDON_COLORS.ORANGE};color:#fff">${d.comptes.ORANGE} orange</span>
      <span class="badge" style="background:${ANDON_COLORS.JAUNE};color:#fff">${d.comptes.JAUNE} jaune</span></div>
    <div class="kpi-grid">
      <div class="kpi ${d.comptes.ROUGE ? "bad" : "ok"}"><div class="kpi-label">Signaux rouges actifs</div><div class="kpi-value">${d.comptes.ROUGE}</div><div class="kpi-hint">arrêt ligne — action immédiate</div></div>
      <div class="kpi ${d.comptes.ORANGE ? "warn" : ""}"><div class="kpi-label">Oranges actifs</div><div class="kpi-value">${d.comptes.ORANGE}</div><div class="kpi-hint">dégradation — surveillance</div></div>
      <div class="kpi"><div class="kpi-label">Délai moyen de résolution</div><div class="kpi-value">${d.delai_resolution_moyen_j === null ? "n/d" : d.delai_resolution_moyen_j + " j"}</div><div class="kpi-hint">statut RESOLU</div></div>
    </div>
    <div class="dash-grid">
      ${Object.keys(d.par_atelier).length ? Object.entries(d.par_atelier).map(([a, list]) =>
        `<div class="card full"><h3>🏭 ${esc(a)}</h3><div class="kpi-grid">${list.map(card).join("")}</div></div>`).join("")
        : `<div class="card full"><p style="color:var(--i-ok)">✔ Aucun signal actif — tous les ateliers sont au vert.</p></div>`}
    </div>
    <p style="color:var(--i-muted);font-size:11px">Règle lean (pattern Andon) : tout signal ROUGE résolu doit être couvert par une contre-mesure permanente (module Qualité → Contre-mesures) — « stop fixing the same mistake twice ».</p>`;
  $$(".andon-resolve", c).forEach((button) => {
    button.addEventListener("click", () => resolveAndon(button.dataset.id));
  });
}

window.resolveAndon = async (id) => {
  try { await api(`/andon_signals/${id}`, { method: "PATCH", body: { statut: "RESOLU" } }); toast("Signal résolu", "ok"); route(); }
  catch (e) { toast(e.message, "err"); }
};

async function renderOEE(c) {
  const d = await api("/mes/oee?jours=30");
  const gauge = (a) => {
    const oee = a.oee ?? 0, w = Math.min(100, oee);
    const color = "var(--i-accent)";
    return `<div class="gantt-row"><span class="gantt-label">${esc(a.atelier)} <span style="color:var(--i-muted)">${a.n_releves} relevé(s)</span></span>
      <div class="gantt-track" style="height:18px;position:relative">
        <div class="gantt-bar" style="width:${w}%;background:${color}"></div>
        <div style="position:absolute;left:85%;top:0;bottom:0;width:2px;background:var(--i-text)"></div>
      </div>
      <span class="gantt-pct">${oee === null ? "n/d" : oee.toFixed(1) + " %"}</span></div>`;
  };
  c.innerHTML = `
    <div class="page-head"><h2>📈 OEE / TRS — 30 derniers jours</h2></div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">OEE moyen pondéré — tous relevés</div>
        <div class="kpi-value">${d.oee_moyen === null ? "n/d" : d.oee_moyen + " %"}</div><div class="kpi-hint">calcul automatique Dispo × Perf × Qual</div></div>
      <div class="kpi"><div class="kpi-label">Repère indicatif</div><div class="kpi-value">${d.repere_indicatif_pct} %</div><div class="kpi-hint">non universel — cible à définir localement, par atelier</div></div>
    </div>
    <div class="dash-grid">
      <div class="card full"><h3>🏭 OEE par atelier (barre verticale = repère indicatif, non contractuel)</h3>
        ${d.par_atelier.length ? d.par_atelier.map(gauge).join("") : `<p style="color:var(--i-muted)">Aucun relevé — Production verre → Relevés OEE/TRS (le calcul est automatique à l'enregistrement).</p>`}</div>
      <div class="card"><h3>⏸ Pertes par motif d'arrêt (Pareto des arrêts)</h3>
        ${d.pertes_par_motif.length ? d.pertes_par_motif.map((m) => `<div class="gantt-row"><span class="gantt-label">${esc(m.arret_motif)}</span><div class="gantt-track"><div class="gantt-bar" style="width:${Math.min(100, m.total_min / 6)}%;background:var(--i-warn)"></div></div><span class="gantt-pct">${m.total_min} min</span></div>`).join("") : `<p style="color:var(--i-muted)">Aucun arrêt enregistré.</p>`}</div>
      <div class="card"><h3>📉 Tendance OEE journalière</h3>
        ${d.tendance.length ? svgBars(d.tendance.map((t) => ({ label: t.date_releve, a: t.oee || 0, b: 0, unit: "%" }))) : "Aucune donnée"}</div>
    </div>`;
}

/* ================= Industrie 5.0 — carbone / compétences ================= */
async function renderCarbon(c) {
  const d = await api("/i5/carbon?jours=90");
  c.innerHTML = `
    <div class="page-head"><h2>🌱 Carbone & énergie — 90 jours (Industrie 5.0 : durabilité)</h2></div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">CO₂ total période</div><div class="kpi-value">${new Intl.NumberFormat("fr-DZ").format(d.co2_total_kg)} kg</div><div class="kpi-hint">kWh × facteur + gaz × 2 kg/m³</div></div>
      <div class="kpi"><div class="kpi-label">Intensité globale</div><div class="kpi-value">${d.intensite_globale_kg_m2 === null ? "n/d" : d.intensite_globale_kg_m2 + " kg/m²"}</div><div class="kpi-hint">CO₂ / m² produits</div></div>
      <div class="kpi warn"><div class="kpi-label">Facteur réseau utilisé</div><div class="kpi-value" style="font-size:16px">${d.facteur_co2_kg_kwh} kgCO₂e/kWh</div><div class="kpi-hint">modifiable : Administration → Paramètres (clé facteur_co2_kg_kwh)</div></div>
    </div>
    <div class="dash-grid"><div class="card full"><h3>🏭 Par atelier</h3>
      ${d.ateliers.length ? `<div class="table-wrap"><table><thead><tr><th>Atelier</th><th>kWh</th><th>m² produits</th><th>CO₂ élec.</th><th>CO₂ gaz</th><th>CO₂ total</th><th>kg CO₂/m²</th></tr></thead>
      <tbody>${d.ateliers.map((a) => `<tr><td><b>${esc(a.atelier)}</b></td><td class="num">${a.kwh}</td><td class="num">${a.m2}</td><td class="num">${a.co2_electricite_kg}</td><td class="num">${a.co2_gaz_kg}</td><td class="num">${a.co2_total_kg}</td><td class="num">${a.co2_par_m2_kg ?? "n/d"}</td></tr>`).join("")}</tbody></table></div>`
      : `<p style="color:var(--i-muted)">Aucun relevé — Industrie 5.0 → Énergie & carbone (saisir kWh et m² produits).</p>`}</div></div>
    <p style="color:var(--i-muted);font-size:11px">⚠ ${esc(d.note)}</p>`;
}

async function renderDevelopment(c) {
  const d = await api("/i5/development");
  const needs = d.besoins_declares;
  const actions = d.actions;
  const overdue = (a) => a.statut !== "TERMINE" && a.statut !== "ANNULE" && a.date_prevue && a.date_prevue < d.date;
  c.innerHTML = `
    <div class="page-head"><h2>🎓 Parcours de formation & développement</h2><span class="spacer"></span>
      <button class="btn btn-primary btn-sm" id="training-new">＋ Nouvelle action</button><button class="btn btn-sm" id="training-refresh">↻ Actualiser</button></div>
    <p class="management-note">Parcours inspiré des systèmes d'apprentissage : besoin explicitement déclaré → objectif observable → tutorat/formation → évaluation et preuve. Les compétences ne sont jamais promues automatiquement; l'évaluation reste humaine et doit être discutée avec la personne concernée.</p>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Besoins déclarés</div><div class="kpi-value">${d.summary.besoins_declares}</div><div class="kpi-hint">depuis la matrice opérateur-compétence</div></div>
      <div class="kpi"><div class="kpi-label">Actions ouvertes</div><div class="kpi-value">${d.summary.actions_ouvertes}</div><div class="kpi-hint">planifiées ou en cours</div></div>
      <div class="kpi ${d.summary.actions_en_retard ? "warn" : ""}"><div class="kpi-label">Actions échues</div><div class="kpi-value">${d.summary.actions_en_retard}</div><div class="kpi-hint">date planifiée dépassée</div></div>
      <div class="kpi"><div class="kpi-label">Actions documentées comme terminées</div><div class="kpi-value">${d.summary.actions_terminees}</div><div class="kpi-hint">clôture avec preuve et évaluation</div></div>
    </div>
    <div class="card"><div class="management-section-head"><h3>Besoins de formation déclarés</h3><span class="badge">${needs.length}</span></div>
      ${needs.length ? `<div class="table-wrap"><table><thead><tr><th>Personne</th><th>Atelier</th><th>Compétence</th><th>Niveau saisi</th><th>Observation</th><th>Parcours</th></tr></thead><tbody>
      ${needs.map((g, i) => `<tr><td><b>${esc(g.operateur)}</b></td><td>${esc(g.atelier || "—")}</td><td>${esc(g.competence)}</td><td>${esc(g.niveau || "n/d")}</td><td>${esc(g.observations || "—")}</td><td>${g.action_existante ? `<span class="badge info">Action déjà ouverte</span>` : `<button class="btn btn-sm training-from-gap" data-index="${i}">Planifier →</button>`}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="empty-state">${d.etat_donnees === "AUCUNE_ACTION_ENREGISTREE" ? "Aucun besoin ni parcours saisi. Évaluer les compétences avec l'encadrement et les personnes concernées." : "Aucun besoin de formation actuellement marqué dans la matrice."}</p>`}</div>
    <div class="card"><div class="management-section-head"><h3>Registre des actions de développement</h3><span class="badge">${actions.length} enregistrement(s)</span></div>
      ${actions.length ? `<div class="table-wrap"><table><thead><tr><th>Personne</th><th>Compétence</th><th>Objectif</th><th>Mode</th><th>Prévue</th><th>État</th><th>Résultat</th><th>Preuve</th></tr></thead><tbody>
      ${actions.map((a) => `<tr class="training-action-row" data-id="${esc(a.id)}"><td><b>${esc(a.operateur)}</b><small>${esc(a.atelier || "")}</small></td><td>${esc(a.competence)}</td><td>${esc(a.objectif_pedagogique)}</td><td>${esc(a.mode_formation)}</td><td>${esc(a.date_prevue || "—")}${overdue(a) ? ` <span class="badge warn">ÉCHUE</span>` : ""}</td><td>${esc(a.statut)}</td><td>${esc(a.resultat || "A_EVALUER")}</td><td>${a.preuve ? "Documentée" : "À renseigner"}</td></tr>`).join("")}</tbody></table></div>`
      : `<p class="empty-state">Aucune action de formation enregistrée.</p>`}</div>
    <p class="management-footnote">${esc(d.note)}</p>`;
  $("#training-new").onclick = () => formModal("training_actions", null);
  $("#training-refresh").onclick = route;
  $$(".training-from-gap", c).forEach((button) => button.addEventListener("click", () => {
    const gap = needs[Number(button.dataset.index)];
    formModal("training_actions", null, { operateur: gap.operateur, atelier: gap.atelier, competence: gap.competence,
      objectif_pedagogique: `Développer ${gap.competence} à partir du niveau ${gap.niveau || "à évaluer"}; préciser une tâche observable et les critères de réussite.`,
      mode_formation: "TUTORAT", date_prevue: d.date, statut: "PLANIFIE" });
  }));
  $$(".training-action-row", c).forEach((row) => row.addEventListener("click", () => formModal("training_actions", row.dataset.id)));
}

async function renderSkills(c) {
  const d = await api("/i5/skills");
  const NV = { "0_AUCUN": 0, "1_INITIATION": 1, "2_AUTONOME": 2, "3_REFERENT": 3, "4_FORMATEUR": 4 };
  const heat = (n) => ["#3f3f46", "#7f1d1d", "#b45309", "#15803d", "#0e7490"][n] || "#3f3f46";
  c.innerHTML = `
    <div class="page-head"><h2>🧑‍🏭 Matrice de compétences (Industrie 5.0 : human-centric)</h2></div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Opérateurs évalués</div><div class="kpi-value">${d.nb_operateurs}</div></div>
      <div class="kpi ${d.taux_polyvalence_pct >= 50 ? "ok" : "warn"}"><div class="kpi-label">Polyvalents (≥ 3 compétences autonome+)</div>
        <div class="kpi-value">${d.taux_polyvalence_pct === null ? "n/d" : d.taux_polyvalence_pct + " %"}</div><div class="kpi-hint">résilience de l'organisation (I5.0)</div></div>
      <div class="kpi ${d.besoins_formation.length ? "warn" : "ok"}"><div class="kpi-label">Besoins formation</div><div class="kpi-value">${d.besoins_formation.length}</div></div>
    </div>
    <div class="dash-grid"><div class="card full"><h3>📋 Matrice (couleur = niveau : 0 aucun → 4 formateur)</h3>
      ${d.matrice.length ? `<div class="table-wrap"><table><thead><tr><th>Opérateur</th><th>Atelier</th><th>Compétence</th><th>Niveau</th><th>Formation ?</th></tr></thead>
      <tbody>${d.matrice.map((r) => {
        const n = NV[r.niveau] ?? 0;
        return `<tr><td><b>${esc(r.operateur)}</b></td><td>${esc(r.atelier || "")}</td><td>${esc(r.competence)}</td>
        <td><span class="badge" style="background:${heat(n)};color:#fff">${esc(r.niveau)}</span></td><td>${r.besoin_formation ? "⚠ oui" : ""}</td></tr>`;
      }).join("")}</tbody></table></div>`
      : `<p style="color:var(--i-muted)">Matrice vide — Industrie 5.0 → Matrice de compétences (évaluer chaque opérateur 0–4 par compétence).</p>`}</div></div>`;
}

/* ================= PALETTE Ctrl+K (inspiration Twenty) ================= */
$("#btn-palette").onclick = () => openPalette();
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
  if (e.key === "Escape") { $("#palette").classList.add("hidden"); closeModal(); setSidebarOpen(false); }
});
function openPalette() {
  const wrap = $("#palette");
  wrap.classList.remove("hidden");
  const inp = $("#palette-input");
  inp.value = "";
  renderPalette("");
  inp.focus();
}
function renderPalette(q) {
  const entries = [["dashboard", "Command Center", "⚡", "Vue"],
    ["m/asset_operations_view", "Fiabilité actifs & ordres maintenance", "🛠️", "Équipements"],
    ["m/i5_development_view", "Parcours de formation & développement", "🎓", "Industrie 5.0"],
    ["m/daily_management_view", "Revue quotidienne SQCDP", "🧭", "Pilotage"],
    ["m/management_scorecard_view", "Scorecard stratégique Hoshin / OKR", "🎯", "Pilotage"]];
  for (const [name, spec] of Object.entries(state.models || {})) {
    entries.push([`m/${name}`, spec.label, spec.icon || "•", MODULE_LABELS[spec.module] || spec.module]);
  }
  entries.push(["theme", "Basculer thème clair/sombre", "◐", "Action"], ["backup", "Sauvegarde base de données", "💾", "Action"]);
  const res = entries.filter(([, label, , group]) => (label + group).toLowerCase().includes(q.toLowerCase())).slice(0, 12);
  $("#palette-results").innerHTML = res.map(([r, label, ico, group], i) =>
    `<div class="palette-item ${i === 0 ? "sel" : ""}" data-route="${r}"><span class="pi-ico">${ico}</span>${esc(label)}<span class="pi-hint">${esc(group)}</span></div>`).join("");
  $$(".palette-item").forEach((el) => (el.onclick = () => { paletteGo(el.dataset.route); }));
}
function paletteGo(r) {
  $("#palette").classList.add("hidden");
  if (r === "theme") { $("#btn-theme").click(); return; }
  if (r === "backup") { $("#dash-backup") ? $("#dash-backup").click() : (async () => { try { const x = await api("/admin/backup", { method: "POST" }); toast("Sauvegarde : " + x.path, "ok"); } catch (e) { toast(e.message, "err"); } })(); return; }
  location.hash = "#/" + r;
}
$("#palette").addEventListener("click", (e) => { if (e.target === $("#palette")) $("#palette").classList.add("hidden"); });
$("#palette-input").addEventListener("input", (e) => renderPalette(e.target.value));
$("#palette-input").addEventListener("keydown", (e) => {
  const first = $(".palette-item");
  if (e.key === "Enter" && first) paletteGo(first.dataset.route);
});

function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

/* ================= FINANCE ================= */
function svgTornado(facteurs, resultatBase) {
  if (!facteurs || !facteurs.length) return "Aucun facteur";
  const maxAmp = Math.max(...facteurs.map((f) => f.amplitude)) || 1;
  const rows = facteurs.map((f) => {
    const wP = Math.abs(f.impact_plus) / maxAmp * 46;
    const wM = Math.abs(f.impact_moins) / maxAmp * 46;
    return `<div class="gantt-row"><span class="gantt-label" title="±${f.variation_pct} % sur ${esc(f.facteur)}">${esc(f.facteur)} <span style="color:var(--i-muted)">±${f.variation_pct} %</span></span>
      <div class="gantt-track" style="height:18px">
        <div class="gantt-bar" style="left:50%;width:${wP}%;background:var(--i-ok)"></div>
        <div class="gantt-bar" style="left:${50 - wM}%;width:${wM}%;background:var(--i-danger)"></div>
      </div>
      <span class="gantt-pct">${f.impact_plus >= 0 ? "+" : ""}${new Intl.NumberFormat("fr-DZ", { notation: "compact" }).format(f.impact_plus)} / ${f.impact_moins >= 0 ? "+" : ""}${new Intl.NumberFormat("fr-DZ", { notation: "compact" }).format(f.impact_moins)}</span></div>`;
  }).join("");
  return rows + `<p style="color:var(--i-muted);font-size:11px;margin-top:8px">Barre verte : facteur en hausse → effet sur le résultat · rouge : facteur en baisse · Résultat de base : <b>${fmtDA(resultatBase)}</b> · Lecture : le facteur le plus large est le plus critique (analyse de sensibilité one-at-a-time).</p>`;
}

async function renderFinance(c) {
  const [plan, mc, cf, kpis, be, tn] = await Promise.all([
    api("/finance/plan"),
    api("/compute/montecarlo", { method: "POST", body: { ca_base: 4800000, marge_pct: 25, resultat_net_base: -522000, iterations: 2000 } }).catch(() => null),
    api("/compute/cashflow?ca_mensuel=400000&marge_pct=25&charges_fixes=60000").catch(() => null),
    api("/finance/kpis").catch(() => null),
    api("/finance/breakeven").catch(() => null),
    api("/finance/tornado", { method: "POST", body: { ca: 4800000, taux_marge_pct: 25, charges_fixes: 720000 } }).catch(() => null),
  ]);
  const kpiRow = (k) => {
    const v = k.valeur === null || k.valeur === undefined ? "n/d" : (k.unite === "DA" ? fmtDA(k.valeur) : `${k.valeur} ${k.unite}`);
    const ecart = (k.cible !== null && k.cible !== undefined && k.valeur !== null && k.valeur !== undefined && k.unite === "%")
      ? `<span class="badge ${k.valeur >= k.cible ? "ok" : "warn"}">cible ${k.cible} %</span>` : "";
    return `<tr><td><b>${esc(k.kpi)}</b></td><td class="num">${v}</td><td>${ecart}</td><td style="color:var(--i-muted);font-size:11px">${esc(k.formule)}</td></tr>`;
  };
  c.innerHTML = `
    <div class="page-head"><h2>📈 Finance — pilotage, simulations, rentabilité</h2></div>
    <div class="dash-grid">
      ${kpis ? `<div class="card full"><h3>🎯 Tableau de bord de gestion ${kpis.annee} — indicateurs & formules</h3>
        <div class="table-wrap"><table><thead><tr><th>Indicateur</th><th>Valeur</th><th>Cible</th><th>Formule (auditable)</th></tr></thead>
        <tbody>${kpis.kpis.map(kpiRow).join("")}</tbody></table></div></div>` : ""}
      ${be ? `<div class="card"><h3>⚖️ Seuil de rentabilité (coût-volume-profit)</h3>
        <div class="kpi-grid">
          <div class="kpi"><div class="kpi-label">Seuil CA*</div><div class="kpi-value">${be.seuil_ca === null ? "n/d" : fmtDA(be.seuil_ca)}</div></div>
          <div class="kpi ${be.rentable ? "ok" : "bad"}"><div class="kpi-label">Position</div><div class="kpi-value" style="font-size:16px">${be.rentable ? "AU-DESSUS du seuil" : "SOUS le seuil"}</div></div>
          <div class="kpi"><div class="kpi-label">Marge de sécurité</div><div class="kpi-value">${be.marge_securite_pct} %</div></div>
        </div>
        <p style="color:var(--i-muted);font-size:11px;margin-top:8px">${esc(be.formule)} · TMSVC = ${be.tmsvc_pct} % · Hypothèses : CF ${fmtDA(be.charges_fixes)}, CA ${fmtDA(be.ca)}, CV ${fmtDA(be.couts_variables)} (plan financier — à affiner avec votre comptabilité réelle).</p></div>` : ""}
    <div class="dash-grid">
      <div class="card full"><h3>🏛️ Plan financier 2027-2031 (données initiales — hypothèses à valider)</h3>
        <div class="table-wrap"><table><thead><tr><th>Année</th><th>CA HT</th><th>EBITDA</th><th>Résultat net</th><th>Marge brute %</th><th>BEP mensuel</th><th>VAN cumulée</th><th>WACC %</th><th>TRI %</th></tr></thead>
        <tbody>${plan.plan.map((p) => `<tr><td><b>${p.annee}</b></td><td class="num">${fmtDA(p.ca_ht)}</td><td class="num">${fmtDA(p.ebitda)}</td><td class="num">${fmtDA(p.resultat_net)}</td><td class="num">${p.marge_brute_pct}</td><td class="num">${fmtDA(p.bep_mensuel)}</td><td class="num">${fmtDA(p.van_cumulee)}</td><td class="num">${p.wacc}</td><td class="num">${p.tri}</td></tr>`).join("")}</tbody></table></div></div>
      <div class="card full"><h3>🌪️ Sensibilité du résultat — diagramme Tornado (facteurs classés par criticité)</h3>
        ${svgTornado(tn && tn.facteurs, tn && tn.resultat_base)}</div>
      <div class="card"><h3>🎲 Monte Carlo — résultat net (P10 / P50 / P90)</h3>
        ${mc ? (mc.disponible ? `<div class="kpi-grid"><div class="kpi bad"><div class="kpi-label">P10 pessimiste</div><div class="kpi-value">${fmtDA(mc.p10)}</div></div>
          <div class="kpi"><div class="kpi-label">P50 médian</div><div class="kpi-value">${fmtDA(mc.p50)}</div></div>
          <div class="kpi ok"><div class="kpi-label">P90 optimiste</div><div class="kpi-value">${fmtDA(mc.p90)}</div></div></div>`
          : `<p class="error">${esc(mc.message)}</p>`) : "Calcul indisponible"}</div>
      <div class="card"><h3>💧 Cash-flow prévisionnel 12 mois (CA +2 %/mois, encaissement à 1 mois)</h3>
        <p style="color:var(--i-muted);font-size:11px;margin-bottom:8px">Hypothèse : aucun encaissement antérieur au début de la simulation (M1 = 0).</p>
        ${cf ? `<div class="table-wrap"><table><thead><tr><th>Mois</th><th>CA</th><th>Encaissement</th><th>Marge</th><th>Résultat</th></tr></thead>
        <tbody>${cf.map((m) => `<tr><td>M${m.mois}</td><td class="num">${fmtDA(m.ca)}</td><td class="num">${fmtDA(m.encaissement)}</td><td class="num">${fmtDA(m.marge)}</td><td class="num" style="color:${m.resultat >= 0 ? "var(--i-ok)" : "var(--i-danger)"}">${fmtDA(m.resultat)}</td></tr>`).join("")}</tbody></table></div>` : ""}</div>
      <div class="card full"><h3>📒 Journal comptable simplifié (écritures récentes)</h3>
        ${plan.journal.length ? `<div class="table-wrap"><table><thead><tr><th>Date</th><th>Compte</th><th>Libellé</th><th>Débit</th><th>Crédit</th></tr></thead>
        <tbody>${plan.journal.map((j) => `<tr><td>${esc(j.date_ecriture)}</td><td><span class="badge info">${esc(j.compte)}</span></td><td>${esc(j.libelle)}</td><td class="num">${fmtDA(j.debit)}</td><td class="num">${fmtDA(j.credit)}</td></tr>`).join("")}</tbody></table></div>` : `<p style="color:var(--i-muted)">Aucune écriture — les écritures se créent à l'émission des factures.</p>`}</div>
    </div>`;
}

/* démarrage */
(async () => {
  try { await boot(); }
  catch { showLogin(); }
})();
````

### `app/static/style.css`

````css
/* ISSINDUST-SPI v7 NEXUS — design tokens (inspiration Twenty : dense, calme, un accent, clair/sombre égaux, grille 4px) */
:root, [data-theme="dark"] {
  --i-bg: #0f1115; --i-panel: #161a20; --i-panel-2: #1d222a; --i-border: #272e38;
  --i-text: #e8eaed; --i-muted: #9aa3af; --i-accent: #3b82f6; --i-accent-2: #1d4ed8;
  --i-ok: #22c55e; --i-warn: #f59e0b; --i-danger: #ef4444; --i-cyan: #06b6d4;
  --i-shadow: 0 8px 24px rgba(0,0,0,.4);
}
[data-theme="light"] {
  --i-bg: #f6f7f9; --i-panel: #ffffff; --i-panel-2: #eef0f3; --i-border: #dde1e6;
  --i-text: #1a1d21; --i-muted: #5f6773; --i-accent: #2563eb; --i-accent-2: #1d4ed8;
  --i-ok: #16a34a; --i-warn: #d97706; --i-danger: #dc2626; --i-cyan: #0891b2;
  --i-shadow: 0 8px 24px rgba(0,0,0,.08);
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: "Inter", "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  font-size: 13px; color: var(--i-text); background: var(--i-bg);
  -webkit-font-smoothing: antialiased;
}
.hidden { display: none !important; }
kbd { font-size: 10px; border: 1px solid var(--i-border); border-radius: 4px; padding: 1px 4px; color: var(--i-muted); background: var(--i-panel-2); }

/* ---------- boutons / champs ---------- */
.btn { border: 1px solid var(--i-border); background: var(--i-panel-2); color: var(--i-text);
  border-radius: 8px; padding: 8px 14px; cursor: pointer; font-size: 13px; font-weight: 500; }
.btn:hover { border-color: var(--i-accent); }
.btn-primary { background: var(--i-accent); border-color: var(--i-accent); color: #fff; }
.btn-primary:hover { background: var(--i-accent-2); }
.btn-danger { color: var(--i-danger); border-color: var(--i-danger); background: transparent; }
.btn-ghost { background: transparent; border-color: transparent; color: var(--i-muted); }
.btn-ghost:hover { color: var(--i-text); border-color: var(--i-border); }
.btn-sm { padding: 5px 10px; font-size: 12px; }
.btn-block { width: 100%; }
input, select, textarea {
  width: 100%; background: var(--i-bg); color: var(--i-text); border: 1px solid var(--i-border);
  border-radius: 8px; padding: 8px 10px; font-size: 13px; font-family: inherit;
}
input:focus, select:focus, textarea:focus { outline: none; border-color: var(--i-accent); }
label { display: block; font-size: 11px; font-weight: 600; color: var(--i-muted); margin: 10px 0 4px; text-transform: uppercase; letter-spacing: .04em; }
.error { color: var(--i-danger); margin-top: 8px; font-size: 12px; }

/* ---------- login ---------- */
.login-wrap { display: flex; align-items: center; justify-content: center; min-height: 100vh;
  background: radial-gradient(1200px 600px at 50% -10%, rgba(59,130,246,.12), transparent), var(--i-bg); }
.login-card { background: var(--i-panel); border: 1px solid var(--i-border); border-radius: 16px;
  padding: 40px; width: 380px; box-shadow: var(--i-shadow); text-align: center; }
.login-logo img { width: 200px; max-width: 100%; height: auto; display: block;
  margin: 0 auto; border-radius: 10px; border: 1px solid var(--i-border); }
.login-card h1 { font-size: 22px; margin-top: 8px; letter-spacing: .02em; }
.login-sub { color: var(--i-muted); font-size: 12px; margin: 8px 0 20px; line-height: 1.6; }
.login-card input { text-align: left; margin-bottom: 10px; }
.login-foot { color: var(--i-muted); font-size: 10px; margin-top: 20px; }

/* ---------- layout ---------- */
#main-view { display: flex; min-height: 100vh; }
#sidebar { width: 230px; background: var(--i-panel); border-right: 1px solid var(--i-border);
  display: flex; flex-direction: column; position: sticky; top: 0; height: 100vh; overflow-y: auto; }
.side-head { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; padding: 16px 16px 8px; }
.side-logo { width: 112px; max-width: 100%; height: auto; display: block;
  border-radius: 6px; border: 1px solid var(--i-border); }
.side-head-row { display: flex; align-items: baseline; gap: 8px; width: 100%; }
.side-title { font-weight: 700; letter-spacing: .02em; }
.side-title b { color: var(--i-accent); }
.side-version { margin-left: auto; font-size: 10px; color: var(--i-muted); }
#side-nav { flex: 1; padding: 8px; }
.nav-group { margin-bottom: 4px; }
.nav-group-title { font-size: 10px; font-weight: 700; color: var(--i-muted); text-transform: uppercase;
  letter-spacing: .08em; padding: 10px 8px 4px; }
.nav-item { display: flex; align-items: center; gap: 8px; width: 100%; text-align: left;
  background: none; border: none; color: var(--i-text); padding: 6px 8px; border-radius: 6px;
  cursor: pointer; font-size: 13px; font-family: inherit; }
.nav-item:hover { background: var(--i-panel-2); }
.nav-item.active { background: var(--i-panel-2); color: var(--i-accent); font-weight: 600; }
.nav-item .nav-ico { width: 18px; text-align: center; }
.side-foot { padding: 12px; border-top: 1px solid var(--i-border); display: flex; flex-direction: column; gap: 4px; }

#main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
#topbar { display: flex; align-items: center; justify-content: space-between; padding: 10px 24px;
  border-bottom: 1px solid var(--i-border); background: var(--i-panel); position: sticky; top: 0; z-index: 10; }
.topbar-user { color: var(--i-muted); font-size: 12px; }
#content { padding: 24px; max-width: 1400px; width: 100%; }

/* ---------- page ---------- */
.page-head { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
.page-head h2 { font-size: 18px; font-weight: 700; }
.page-head .spacer { flex: 1; }
.card { background: var(--i-panel); border: 1px solid var(--i-border); border-radius: 12px; padding: 16px; margin-bottom: 16px; }
.card h3 { font-size: 13px; font-weight: 700; margin-bottom: 12px; color: var(--i-text); }

/* ---------- KPI ---------- */
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; margin-bottom: 16px; }
.kpi { background: var(--i-panel); border: 1px solid var(--i-border); border-radius: 12px; padding: 14px 16px; }
.kpi .kpi-label { font-size: 11px; color: var(--i-muted); font-weight: 600; text-transform: uppercase; letter-spacing: .05em; }
.kpi .kpi-value { font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
.kpi .kpi-hint { font-size: 11px; color: var(--i-muted); margin-top: 2px; }
.kpi.ok .kpi-value { color: var(--i-ok); } .kpi.warn .kpi-value { color: var(--i-warn); } .kpi.bad .kpi-value { color: var(--i-danger); }
.dash-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.dash-grid .full { grid-column: 1 / -1; }
@media (max-width: 1000px) { .dash-grid { grid-template-columns: 1fr; } }

/* ---------- table ---------- */
.table-wrap { background: var(--i-panel); border: 1px solid var(--i-border); border-radius: 12px; overflow: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
thead th { text-align: left; font-size: 11px; font-weight: 600; color: var(--i-muted); text-transform: uppercase;
  letter-spacing: .05em; padding: 10px 12px; border-bottom: 1px solid var(--i-border); white-space: nowrap; position: sticky; top: 0; background: var(--i-panel); }
tbody td { padding: 8px 12px; border-bottom: 1px solid var(--i-border); white-space: nowrap; max-width: 260px; overflow: hidden; text-overflow: ellipsis; }
tbody tr { cursor: pointer; }
tbody tr:hover { background: var(--i-panel-2); }
.num { font-variant-numeric: tabular-nums; text-align: right; }
.badge { display: inline-block; font-size: 10px; font-weight: 700; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--i-border); }
.badge.ok { color: var(--i-ok); border-color: var(--i-ok); }
.badge.warn { color: var(--i-warn); border-color: var(--i-warn); }
.badge.bad { color: var(--i-danger); border-color: var(--i-danger); }
.badge.info { color: var(--i-cyan); border-color: var(--i-cyan); }

/* ---------- modal ---------- */
.modal-wrap { position: fixed; inset: 0; background: rgba(0,0,0,.5); display: flex; align-items: center;
  justify-content: center; z-index: 100; }
.modal-card { background: var(--i-panel); border: 1px solid var(--i-border); border-radius: 14px;
  width: 640px; max-width: 95vw; max-height: 90vh; display: flex; flex-direction: column; box-shadow: var(--i-shadow); }
.modal-head { display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; border-bottom: 1px solid var(--i-border); }
.modal-head h3 { font-size: 15px; }
.modal-body { padding: 8px 18px 18px; overflow-y: auto; }
.form-2col { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; }
.form-actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 18px; }
.lines-table input { padding: 5px 8px; font-size: 12px; }

/* ---------- palette ---------- */
.palette-wrap { position: fixed; inset: 0; background: rgba(0,0,0,.45); display: flex; justify-content: center; z-index: 200; }
.palette { margin-top: 12vh; width: 520px; max-width: 92vw; background: var(--i-panel); border: 1px solid var(--i-border);
  border-radius: 12px; box-shadow: var(--i-shadow); overflow: hidden; height: fit-content; }
.palette input { border: none; border-bottom: 1px solid var(--i-border); border-radius: 0; padding: 14px 16px; font-size: 14px; }
#palette-results { max-height: 320px; overflow-y: auto; }
.palette-item { display: flex; gap: 10px; padding: 9px 16px; cursor: pointer; align-items: center; }
.palette-item:hover, .palette-item.sel { background: var(--i-panel-2); }
.palette-item .pi-ico { width: 20px; text-align: center; }
.palette-item .pi-hint { margin-left: auto; color: var(--i-muted); font-size: 11px; }

/* ---------- toast ---------- */
#toast { position: fixed; bottom: 24px; right: 24px; background: var(--i-panel); color: var(--i-text);
  border: 1px solid var(--i-border); border-left: 3px solid var(--i-accent); border-radius: 10px;
  padding: 12px 18px; box-shadow: var(--i-shadow); z-index: 300; font-size: 13px; }
#toast.err { border-left-color: var(--i-danger); }
#toast.ok { border-left-color: var(--i-ok); }

/* ---------- charts ---------- */
.chart-legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 11px; color: var(--i-muted); margin-top: 8px; }
.chart-legend .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
.gantt-row { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 12px; }
.gantt-label { width: 200px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gantt-track { flex: 1; height: 10px; background: var(--i-panel-2); border-radius: 999px; position: relative; }
.gantt-bar { position: absolute; top: 0; bottom: 0; border-radius: 999px; background: var(--i-accent); opacity: .85; }
.gantt-pct { width: 40px; text-align: right; color: var(--i-muted); }
score-table td, .score-table th { font-size: 12px; }
/* ISSINDUST-SPI TAKT — responsive polish & accessibility layer */
:root { color-scheme: dark; }
[data-theme="light"] { color-scheme: light; }
html { scroll-behavior: smooth; }
body { line-height: 1.5; }
button, input, select, textarea { transition: border-color .16s ease, background-color .16s ease, color .16s ease, box-shadow .16s ease, transform .16s ease; }
button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--i-accent) 48%, transparent); outline-offset: 2px;
}
::selection { background: color-mix(in srgb, var(--i-accent) 38%, transparent); }
.btn { min-height: 34px; }
.btn-primary { box-shadow: 0 4px 12px color-mix(in srgb, var(--i-accent) 22%, transparent); }
.btn-primary:hover { transform: translateY(-1px); }
.card, .kpi, .table-wrap, .modal-card, .login-card { box-shadow: 0 12px 28px rgba(0,0,0,.08); }
[data-theme="dark"] .card, [data-theme="dark"] .kpi, [data-theme="dark"] .table-wrap { box-shadow: 0 10px 28px rgba(0,0,0,.12); }
#content { max-width: 1600px; }
.page-head { align-items: center; }
.page-head h2 { letter-spacing: -.02em; }
.nav-item { min-height: 36px; }
.nav-item.active { box-shadow: inset 2px 0 var(--i-accent); }
.table-wrap { scrollbar-color: var(--i-border) transparent; }
tbody tr { transition: background-color .12s ease; }
.modal-card.modal-wide { width: 960px; }
.sidebar-backdrop { display: none; }

@media (max-width: 760px) {
  #main-view { min-height: 100dvh; }
  #sidebar {
    position: fixed; z-index: 42; inset: 0 auto 0 0; width: min(290px, 86vw); height: 100dvh;
    transform: translateX(-105%); transition: transform .22s ease; box-shadow: var(--i-shadow);
  }
  body.sidebar-open #sidebar { transform: translateX(0); }
  .sidebar-backdrop { display: block; position: fixed; z-index: 41; inset: 0; width: 100%; height: 100%;
    border: 0; border-radius: 0; background: rgba(4,8,15,.58); opacity: 0; pointer-events: none; }
  body.sidebar-open .sidebar-backdrop { opacity: 1; pointer-events: auto; }
  #btn-menu { display: inline-flex; align-items: center; justify-content: center; min-width: 38px; }
  #topbar { gap: 8px; padding: 9px 12px; }
  #topbar-user { max-width: 34vw; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  #content { padding: 16px 12px 28px; }
  .page-head { gap: 8px; margin-bottom: 14px; }
  .page-head h2 { width: 100%; font-size: 17px; }
  .page-head input { max-width: none !important; flex: 1; }
  .kpi-grid { grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 9px; }
  .kpi { padding: 12px; }
  .kpi .kpi-value { font-size: 19px; }
  .dash-grid { grid-template-columns: 1fr; gap: 10px; }
  .dash-grid .full { grid-column: auto; }
  .card { padding: 13px; margin-bottom: 11px; }
  .modal-wrap { align-items: flex-end; }
  .modal-card, .modal-card.modal-wide { width: 100%; max-width: 100%; max-height: 92dvh; border-radius: 16px 16px 0 0; }
  .modal-body { padding: 10px 14px 20px; }
  .form-2col { grid-template-columns: 1fr; }
  .form-2col > div[style*="grid-column"] { grid-column: auto !important; }
  .gantt-label { width: 125px; }
  .table-wrap { max-width: calc(100vw - 24px); }
  .login-card { width: min(420px, 92vw); padding: 28px 22px; }
}

@media (max-width: 420px) {
  #btn-palette { padding: 5px 8px; font-size: 11px; }
  #btn-palette kbd { display: none; }
  .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .kpi .kpi-value { font-size: 17px; }
  .form-actions { flex-wrap: wrap; }
  .form-actions .btn { flex: 1; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; transition-duration: .01ms !important; animation-duration: .01ms !important; }
}
.table-pagination { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 4px; color: var(--i-muted); font-size: 12px; }
.table-pagination > div { display: flex; gap: 6px; }
.table-pagination button:disabled { opacity: .45; cursor: not-allowed; }
.sidebar-open { overflow: hidden; }
@media (min-width: 761px) { #btn-menu { display: none; } }
.management-note { color: var(--i-muted); max-width: 1000px; margin: 0 0 16px; line-height: 1.6; }
.management-footnote { color: var(--i-muted); font-size: 11px; margin-top: 10px; }
.management-section-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 12px; }
.management-section-head h3 { margin: 0; }
.action-list { display: grid; gap: 9px; }
.action-row { display: grid; grid-template-columns: 150px minmax(0,1fr) auto; align-items: center; gap: 12px; padding: 12px; border: 1px solid var(--i-border); border-left: 4px solid var(--i-accent); border-radius: 10px; background: var(--i-panel-2); }
.action-row.bad { border-left-color: var(--i-danger); }
.action-row.warn { border-left-color: var(--i-warn); }
.action-priority { display: flex; flex-direction: column; gap: 4px; }
.action-priority small, .action-copy small { color: var(--i-muted); font-size: 11px; }
.action-copy p { color: var(--i-muted); margin: 3px 0; }
.empty-state { color: var(--i-muted); padding: 14px 0; }
.data-gap-list { display: grid; grid-template-columns: repeat(auto-fit,minmax(220px,1fr)); gap: 8px; }
.data-gap { display: flex; flex-direction: column; align-items: flex-start; text-align: left; gap: 4px; border: 1px solid var(--i-border); border-radius: 9px; padding: 11px; background: var(--i-panel-2); color: var(--i-text); cursor: pointer; }
.data-gap span, .data-gap i { color: var(--i-muted); font-size: 11px; font-style: normal; }
.scorecard-grid { display: grid; grid-template-columns: repeat(auto-fit,minmax(235px,1fr)); gap: 12px; margin-bottom: 16px; }
.scorecard-card { background: var(--i-panel); border: 1px solid var(--i-border); border-top: 3px solid var(--i-accent); border-radius: 12px; padding: 16px; min-width: 0; }
.scorecard-card.score-finance { border-top-color: #3b82f6; }
.scorecard-card.score-flow { border-top-color: #8b5cf6; }
.scorecard-card.score-quality { border-top-color: #f59e0b; }
.scorecard-card.score-people { border-top-color: #06b6d4; }
.scorecard-card.score-green { border-top-color: #22c55e; }
.scorecard-axis { font-size: 10px; font-weight: 700; letter-spacing: .09em; color: var(--i-muted); }
.scorecard-card h3 { margin: 7px 0; font-size: 13px; }
.scorecard-value { font-size: clamp(20px, 3vw, 29px); font-weight: 750; letter-spacing: -.03em; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.scorecard-meta, .scorecard-card p, .scorecard-card small { display: block; color: var(--i-muted); font-size: 11px; margin-top: 7px; line-height: 1.45; }
.scorecard-principles ul { padding-left: 20px; color: var(--i-muted); }
.scorecard-principles li { margin: 5px 0; }
.asset-edit-row, .work-order-row, .training-action-row { cursor: pointer; }
.asset-edit-row:hover, .work-order-row:hover, .training-action-row:hover { background: color-mix(in srgb, var(--i-accent) 10%, transparent); }
.asset-edit-row small, .training-action-row small { display: block; color: var(--i-muted); font-size: 10px; }
@media (max-width: 760px) {
  .action-row { grid-template-columns: 1fr; gap: 7px; }
  .action-priority { flex-direction: row; align-items: center; justify-content: space-between; }
  .action-open { justify-self: start; }
  .management-section-head { align-items: flex-start; flex-direction: column; }
}
````

### `tests/test_ultra_operational.py`

````python
"""Campagne ultra-opérationnelle de non-régression ISSINDUST-SPI TAKT.

Exécution: python -m unittest discover -s tests -v
Les bases et exports sont entièrement temporaires; aucune donnée utilisateur n'est touchée.
"""
from __future__ import annotations

import csv
import hashlib
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from app.config import Config, Paths

_TEST_HOME = tempfile.TemporaryDirectory(prefix="issindust-spi-tests-")
Config.PATHS = Paths(base=_TEST_HOME.name)

from fastapi.testclient import TestClient
from app.main import app
from app.engines import (
    MoteurABC, MoteurBATNA, MoteurBreakeven, MoteurCarbone, MoteurCashflow,
    MoteurEquipement, MoteurFinancier, MoteurOEE, MoteurPortfolio,
    MoteurTakt, MoteurVerre, run_monte_carlo,
)
from app.security import guard


class UltraOperationalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        # Vérifie le parcours de première connexion et le verrouillage effectif.
        response = cls.client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        if response.status_code != 200:
            raise RuntimeError(f"Login de test impossible: {response.status_code} {response.text}")
        blocked = cls.client.get("/api/models")
        if blocked.status_code != 403:
            raise RuntimeError("Le changement de mot de passe initial n'est pas imposé")
        changed = cls.client.post("/api/auth/change-password", json={
            "old_password": "admin", "new_password": "Takt-Test-2026!",
        })
        if changed.status_code != 200:
            raise RuntimeError(f"Changement de mot de passe de test impossible: {changed.text}")
        cls.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        try:
            app.state.db.close()
        finally:
            _TEST_HOME.cleanup()

    def api_create(self, model, body):
        return self.client.post(f"/api/{model}", json=body)

    def test_01_health_headers_and_session_cookie(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["codename"], "TAKT")
        self.assertEqual(response.json()["version"], "9.4.0")
        for header in ("content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy"):
            self.assertIn(header, response.headers)
        login = self.client.post("/api/auth/login", json={"username": "admin", "password": "Takt-Test-2026!"})
        self.assertEqual(login.status_code, 200)
        self.assertIn("samesite=strict", login.headers.get("set-cookie", "").lower())

    def test_02_registry_and_read_routes_smoke(self):
        models = self.client.get("/api/models")
        self.assertEqual(models.status_code, 200)
        self.assertIn("oee_logs", models.json())
        for path in ("/api/dashboard/summary", "/api/finance/plan", "/api/finance/kpis",
                     "/api/mes/andon", "/api/mes/oee?jours=30", "/api/mes/assets", "/api/mes/asset-operations",
                     "/api/i5/carbon?jours=30", "/api/i5/skills", "/api/i5/development",
                     "/api/management/daily", "/api/management/scorecard?jours=30",
                     "/api/analytics/operations.csv?jours=30"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_03_model_input_validation_and_reference_integrity(self):
        self.assertEqual(self.api_create("clients", {"raison_sociale": "Client test"}).status_code, 200)
        bad_ref = self.api_create("devis", {
            "client_id": "CLIENT-INEXISTANT", "date_devis": "2026-12-08",
        })
        self.assertEqual(bad_ref.status_code, 400)
        bad_combo = self.api_create("clients", {"raison_sociale": "Client invalide", "type_client": "ROOT"})
        self.assertEqual(bad_combo.status_code, 400)
        bad_bool = self.api_create("clients", {"raison_sociale": "Bool invalide", "actif": "oui"})
        self.assertEqual(bad_bool.status_code, 400)
        bad_date = self.api_create("quality_controls", {"date_controle": "2026-13-42"})
        self.assertEqual(bad_date.status_code, 400)
        date_time = self.api_create("quality_controls", {"date_controle": "2026-12-08T10:00:00"})
        self.assertEqual(date_time.status_code, 400)

    def test_04_numeric_boundaries_reject_nan_inf_and_invalid_values(self):
        for value in ("abc", "nan", "inf", "1e400"):
            with self.subTest(value=value):
                response = self.api_create("oee_logs", {"atelier": "A1", "date_releve": "2026-12-08",
                    "temps_ouvert_min": value, "pieces_bonnes": 0})
                self.assertEqual(response.status_code, 400)
        energy = self.api_create("energy_readings", {
            "atelier": "A1", "date_releve": "2026-12-08", "kwh": -1,
        })
        self.assertEqual(energy.status_code, 400)

    def test_05_stock_flow_is_consistent_and_immutable(self):
        article = self.api_create("articles", {"designation": "Verre test", "stock_actuel": 10})
        self.assertEqual(article.status_code, 200, article.text)
        aid = article.json()["id"]
        self.assertEqual(self.api_create("mouvements_stock", {
            "article_id": aid, "type_mouvement": "SORTIE", "quantite": 4,
        }).status_code, 200)
        self.assertEqual(app.state.db.scalar("SELECT stock_actuel FROM articles WHERE id=?", (aid,)), 6)
        negative = self.api_create("mouvements_stock", {
            "article_id": aid, "type_mouvement": "ENTRÉE", "quantite": -2,
        })
        self.assertEqual(negative.status_code, 400)
        insufficient = self.api_create("mouvements_stock", {
            "article_id": aid, "type_mouvement": "SORTIE", "quantite": 7,
        })
        self.assertEqual(insufficient.status_code, 409)
        movements = self.client.get("/api/mouvements_stock").json()["items"]
        movement_id = movements[0]["id"]
        deleted = self.client.delete(f"/api/mouvements_stock/{movement_id}")
        self.assertEqual(deleted.status_code, 409)
        self.assertEqual(app.state.db.scalar("SELECT stock_actuel FROM articles WHERE id=?", (aid,)), 6)

    def test_06_risk_score_survives_unrelated_patch(self):
        created = self.api_create("risques", {"description": "Risque de test", "probabilite": 5, "impact": 4})
        self.assertEqual(created.status_code, 200)
        rid = created.json()["id"]
        self.assertEqual(app.state.db.scalar("SELECT score FROM risques WHERE id=?", (rid,)), 20)
        updated = self.client.patch(f"/api/risques/{rid}", json={"statut": "Maîtrisé"})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(app.state.db.scalar("SELECT score FROM risques WHERE id=?", (rid,)), 20)

    def test_07_nonconformity_cannot_be_created_or_closed_without_evidence(self):
        direct = self.api_create("quality_controls", {
            "resultat": "NON_CONFORME", "statut": "CLOS", "reference": "NC-TEST-DIRECT",
        })
        self.assertEqual(direct.status_code, 400)
        nc = self.api_create("quality_controls", {
            "resultat": "NON_CONFORME", "statut": "OUVERT", "reference": "NC-TEST",
        })
        self.assertEqual(nc.status_code, 200, nc.text)
        ncid = nc.json()["id"]
        denied = self.client.patch(f"/api/quality_controls/{ncid}", json={"statut": "CLOS"})
        self.assertEqual(denied.status_code, 400)
        cm = self.api_create("countermeasures", {
            "origine": "CQ", "ref_origine": ncid, "probleme": "Défaut verre",
            "contre_mesure": "Contrôle renforcé avant expédition",
        })
        self.assertEqual(cm.status_code, 200, cm.text)
        accepted = self.client.patch(f"/api/quality_controls/{ncid}", json={"statut": "CLOS"})
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/countermeasures/{cm.json()['id']}").status_code, 409)

    def test_08_missing_records_return_404_and_no_false_audit_success(self):
        before = app.state.db.scalar("SELECT COUNT(*) FROM logs WHERE action='UPDATE' AND entity='clients'")
        self.assertEqual(self.client.patch("/api/clients/DOES-NOT-EXIST", json={"telephone": "1"}).status_code, 404)
        self.assertEqual(self.client.delete("/api/clients/DOES-NOT-EXIST").status_code, 404)
        after = app.state.db.scalar("SELECT COUNT(*) FROM logs WHERE action='UPDATE' AND entity='clients'")
        self.assertEqual(before, after)

    def test_09_document_lines_are_atomic_and_reconcile_posted_invoice(self):
        client = self.api_create("clients", {"raison_sociale": "Client facture"}).json()["id"]
        invoice = self.api_create("factures", {
            "client_id": client, "date_facture": "2026-12-08", "statut": "BROUILLON",
        })
        self.assertEqual(invoice.status_code, 200, invoice.text)
        fid = invoice.json()["id"]
        good = self.client.post(f"/api/factures/{fid}/lines", json={"lines": [
            {"designation": "Verre", "quantite": 2, "prix_unitaire": 1000, "tva_taux": 0.19},
        ]})
        self.assertEqual(good.status_code, 200, good.text)
        self.assertEqual(good.json(), {"montant_ht": 2000, "montant_tva": 380, "montant_ttc": 2380})
        emitted = self.client.patch(f"/api/factures/{fid}", json={"statut": "ÉMISE"})
        self.assertEqual(emitted.status_code, 200, emitted.text)
        entries = app.state.db.rows("SELECT compte, debit, credit FROM journal_entries WHERE ref_id=? AND ref_type='facture'", (fid,))
        self.assertEqual(len(entries), 3)
        self.assertEqual(sum(r["debit"] for r in entries), sum(r["credit"] for r in entries))
        invalid = self.client.post(f"/api/factures/{fid}/lines", json={"lines": [
            {"designation": "bad", "quantite": -2, "prix_unitaire": 10},
        ]})
        self.assertEqual(invalid.status_code, 400)
        persisted = self.client.get(f"/api/factures/{fid}").json()
        self.assertEqual(len(persisted["lines"]), 1)
        totals = app.state.db.rows("SELECT debit, credit FROM journal_entries WHERE ref_id=? AND ref_type='facture'", (fid,))
        self.assertEqual(sum(r["debit"] for r in totals), 2380)
        inconsistent = self.client.patch(f"/api/factures/{fid}", json={"montant_ht": 3000})
        self.assertEqual(inconsistent.status_code, 400)
        draft_transition = self.client.patch(f"/api/factures/{fid}", json={"statut": "BROUILLON"})
        self.assertEqual(draft_transition.status_code, 409)
        cancelled = self.client.patch(f"/api/factures/{fid}", json={"statut": "ANNULÉE"})
        self.assertEqual(cancelled.status_code, 200)
        journal = app.state.db.rows("SELECT debit, credit FROM journal_entries WHERE ref_id=? AND ref_type IN ('facture','facture_annulation')", (fid,))
        self.assertEqual(sum(r["debit"] for r in journal), sum(r["credit"] for r in journal))
        self.assertEqual(self.client.patch(f"/api/factures/{fid}", json={
            "montant_ht": 1000, "montant_tva": 190, "montant_ttc": 1190,
        }).status_code, 409)
        reactivate = self.client.patch(f"/api/factures/{fid}", json={"statut": "ÉMISE"})
        self.assertEqual(reactivate.status_code, 409)
        orphan = self.client.post("/api/factures/NO-INVOICE/lines", json={"lines": []})
        self.assertEqual(orphan.status_code, 404)

    def test_10_csv_export_neutralizes_spreadsheet_formulas(self):
        self.assertEqual(self.api_create("clients", {"raison_sociale": "=1+1"}).status_code, 200)
        self.assertEqual(self.api_create("clients", {"raison_sociale": "  =HYPERLINK(\"x\")"}).status_code, 200)
        response = self.client.get("/api/exports/clients.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("'=1+1", response.text)
        self.assertIn("'  =HYPERLINK", response.text)

    def test_11_calculation_engines_boundaries_and_expected_values(self):
        self.assertEqual(MoteurFinancier.totaux_document([
            {"quantite": 2, "prix_unitaire": 100, "remise_pct": 10, "tva_taux": .19},
            {"quantite": 1, "prix_unitaire": 200, "tva_taux": .09},
        ]), {"montant_ht": 380, "montant_tva": 52.2, "montant_ttc": 432.2})
        cut = MoteurVerre.plan_stats(3210, 2250, [{"largeur": 1000, "hauteur": 1000, "quantite": 2}], 100, 35)
        self.assertEqual(cut["nb_feuilles"], 1)
        self.assertAlmostEqual(cut["surface_utile"], 2.0)
        with self.assertRaises(ValueError):
            MoteurVerre.plan_stats(0, 1000, [])
        self.assertEqual(MoteurOEE.from_log(480, 48, 1, 400, 20)["oee_pct"], 83.33)
        with self.assertRaises(ValueError):
            MoteurOEE.from_log(10, 11, 1, 2, 0)
        self.assertEqual(MoteurTakt.takt(480, 120)["takt_min_piece"], 4.0)
        self.assertEqual(MoteurCarbone.emissions(100, .5, 2)["co2_total_kg"], 54.0)
        self.assertEqual(MoteurBreakeven.seuil(100, 200, 100)["seuil_ca"], 200.0)

    def test_12_numeric_compute_endpoints_reject_invalid_bounds(self):
        for body in (
            {"largeur_feuille_mm": 0, "hauteur_feuille_mm": 1000, "pieces": []},
            {"largeur_feuille_mm": 1000, "hauteur_feuille_mm": 1000, "pieces": [{"largeur": "bad", "hauteur": 1}]},
        ):
            self.assertEqual(self.client.post("/api/compute/cutting", json=body).status_code, 400)
        self.assertEqual(self.client.post("/api/compute/batna", json={"prix": 6}).status_code, 400)
        self.assertEqual(self.client.post("/api/compute/batna", json={"prix": None}).status_code, 400)
        self.assertEqual(self.client.post("/api/compute/montecarlo", json={"iterations": 99}).status_code, 400)
        self.assertEqual(self.client.get("/api/mes/oee?jours=0").status_code, 400)
        self.assertEqual(self.client.get("/api/i5/carbon?jours=3651").status_code, 400)

    def test_13_audit_chain_and_backup_manifest(self):
        report = self.client.get("/api/admin/audit-verify")
        self.assertEqual(report.status_code, 200)
        self.assertTrue(report.json()["integre"])
        backup = self.client.post("/api/admin/backup")
        self.assertEqual(backup.status_code, 200, backup.text)
        path = Path(backup.json()["path"])
        manifest = Path(str(path) + ".sha256")
        self.assertTrue(path.exists())
        self.assertTrue(manifest.exists())
        expected = manifest.read_text(encoding="utf-8").split()[0]
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)

    def test_14_frontend_compiles_and_contains_csp_compatible_controls(self):
        js = Path("app/static/app.js").read_text(encoding="utf-8")
        self.assertNotIn("onclick=", js)
        self.assertIn('i5: "Industrie 5.0"', js)
        self.assertIn(".andon-resolve", js)
        self.assertIn(".line-remove", js)
        html = Path("app/static/index.html").read_text(encoding="utf-8")
        self.assertIn("ISSINDUST-SPI v9.4.0 TAKT", html)
        self.assertNotIn("v7.0 NEXUS", html)
        self.assertIn("table-pagination", js)
        self.assertIn("btn-menu", js)
        css = Path("app/static/style.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 760px)", css)
        self.assertIn("prefers-reduced-motion", css)

    def test_15_registry_wide_list_routes_and_pagination_limits(self):
        registry = self.client.get("/api/models").json()
        self.assertGreaterEqual(len(registry), 29)
        for model in registry:
            with self.subTest(model=model):
                response = self.client.get(f"/api/{model}?limit=1")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertLessEqual(len(response.json()["items"]), 1)
        for query in ("limit=-1", "limit=0", "limit=1001", "offset=-1"):
            self.assertEqual(self.client.get(f"/api/clients?{query}").status_code, 400)

    def test_16_cashflow_delay_and_nonfinite_financial_inputs(self):
        forecast = MoteurCashflow.previsionnel_12_mois(400000, 25, 60000, 1)
        self.assertEqual(forecast[0]["encaissement"], 0)
        self.assertEqual(forecast[1]["encaissement"], 400000)
        self.assertEqual(forecast[2]["encaissement"], 408000)
        self.assertEqual(self.client.get("/api/compute/cashflow?ca_mensuel=nan").status_code, 400)
        self.assertEqual(self.client.get("/api/compute/cashflow?marge_pct=101").status_code, 400)
        with self.assertRaises(ValueError):
            run_monte_carlo(float("nan"), 25, -1000, 100)
        with self.assertRaises(ValueError):
            MoteurCarbone.emissions(float("inf"), .5)

    def test_17_user_lifecycle_password_and_module_permissions(self):
        seed = self.api_create("oee_logs", {"atelier": "A1", "date_releve": date.today().isoformat(),
            "temps_ouvert_min": 100, "temps_arret_min": 0, "takt_theorique_min": 1,
            "pieces_bonnes": 100, "pieces_rebut": 0})
        self.assertEqual(seed.status_code, 200, seed.text)
        seed_id = seed.json()["id"]
        created = self.api_create("utilisateurs", {
            "username": "commercial-test", "password": "Comm-Test-2026!",
            "role": "COMMERCIAL", "nom": "Commercial test",
        })
        self.assertEqual(created.status_code, 200, created.text)
        uid = created.json()["id"]
        user_client = TestClient(app, raise_server_exceptions=False)
        try:
            login = user_client.post("/api/auth/login", json={
                "username": "commercial-test", "password": "Comm-Test-2026!",
            })
            self.assertEqual(login.status_code, 200)
            self.assertEqual(user_client.get("/api/dashboard/summary").status_code, 403)
            changed = user_client.post("/api/auth/change-password", json={
                "old_password": "Comm-Test-2026!", "new_password": "Comm-Test-Changed!",
            })
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(user_client.get("/api/dashboard/summary").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/permissions/commercial-test", json={
                "permissions": {"dashboard": {"can_view": 1}},
            }).status_code, 200)
            user_client.post("/api/auth/login", json={
                "username": "commercial-test", "password": "Comm-Test-Changed!",
            })
            self.assertEqual(user_client.get("/api/dashboard/summary").status_code, 200)
            # Dashboard seul ne confère pas l'accès aux faits BI; une permission domaine
            # explicite limite le CSV aux seuls indicateurs autorisés.
            self.assertEqual(user_client.get("/api/analytics/operations.csv").status_code, 403)
            self.assertEqual(self.client.post("/api/admin/permissions/commercial-test", json={
                "permissions": {"dashboard": {"can_view": 1}, "production": {"can_view": 1}},
            }).status_code, 200)
            restricted = user_client.get("/api/analytics/operations.csv?jours=30")
            self.assertEqual(restricted.status_code, 200, restricted.text)
            restricted_rows = list(csv.DictReader(restricted.text.splitlines()))
            self.assertTrue(restricted_rows)
            self.assertEqual({row["domaine"] for row in restricted_rows}, {"PRODUCTION"})
            self.assertEqual(self.client.delete(f"/api/oee_logs/{seed_id}").status_code, 200)
            bad_password = self.client.patch(f"/api/utilisateurs/{uid}", json={
                "password": "commercial-test",
            })
            self.assertEqual(bad_password.status_code, 400)
        finally:
            user_client.close()

    def test_18_monte_carlo_upper_bound_completes_and_returns_finite_percentiles(self):
        response = self.client.post("/api/compute/montecarlo", json={
            "ca_base": 4800000, "marge_pct": 25, "resultat_net_base": -522000,
            "iterations": 500000,
        })
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertTrue(result["disponible"])
        self.assertLessEqual(result["p10"], result["p50"])
        self.assertLessEqual(result["p50"], result["p90"])
        self.assertTrue(all(map(lambda v: isinstance(v, (int, float)),
                                (result["p10"], result["p50"], result["p90"], result["moyenne"]))))

    def test_19_supplier_stock_and_settings_calculations(self):
        offers = [
            {"prix_ht": 100000, "tva_taux": .19, "frais_livraison": 5000, "delai_jours": 30,
             "consommation_kw": 10, "note_qualite": 4, "note_sav": 4, "note_efficacite": 4},
            {"prix_ht": 120000, "tva_taux": .19, "frais_livraison": 0, "delai_jours": 45,
             "consommation_kw": 15, "note_qualite": 5, "note_sav": 5, "note_efficacite": 5},
        ]
        scored = MoteurEquipement.score_offres(offers)
        self.assertEqual(len(scored), 2)
        self.assertGreaterEqual(scored[0]["score_global"], scored[1]["score_global"])
        portfolio = MoteurPortfolio.optimiser([
            {"qualite": 5, "prix": 100, "delai": 10},
            {"qualite": 4, "prix": 200, "delai": 20},
        ])
        self.assertAlmostEqual(sum(portfolio), 1.0)
        self.assertEqual(MoteurBATNA.decision(MoteurBATNA.score()), "BATNA_SECOURS")
        self.assertEqual(MoteurABC.classifier([("A", 80), ("B", 15), ("C", 5)]),
                         {"A": "A", "B": "B", "C": "C"})
        self.assertEqual(self.client.post("/api/compute/portfolio", json={"fournisseurs": [
            {"nom": "F1", "qualite": 5, "prix": 100, "delai": 10},
            {"nom": "F2", "qualite": 4, "prix": 200, "delai": 20},
        ]}).status_code, 200)
        self.assertEqual(self.client.get("/api/finance/breakeven").status_code, 200)
        self.assertEqual(self.client.post("/api/mes/takt", json={
            "temps_ouvert_min": 480, "demande_pieces": 120,
        }).json()["takt_min_piece"], 4.0)
        self.assertEqual(self.client.post("/api/admin/settings", json={
            "facteur_co2_kg_kwh": "nan",
        }).status_code, 400)
        saved = self.client.post("/api/admin/settings", json={"facteur_co2_kg_kwh": .42})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(self.client.get("/api/i5/carbon").json()["facteur_co2_kg_kwh"], .42)

    def test_20_login_lockout_has_consistent_errors(self):
        username = "stress-user-does-not-exist"
        unknown = self.client.post("/api/auth/login", json={"username": username, "password": "wrong"})
        wrong = self.client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(unknown.json()["detail"], wrong.json()["detail"])
        for _ in range(4):
            response = self.client.post("/api/auth/login", json={"username": username, "password": "wrong"})
            self.assertEqual(response.status_code, 401)
        locked = self.client.post("/api/auth/login", json={"username": username, "password": "wrong"})
        self.assertEqual(locked.status_code, 429)
        guard.reset(username)

    def test_21_strategy_scorecard_and_daily_management_are_evidence_based(self):
        created = self.api_create("strategic_objectives", {
            "axe": "PROCESSUS", "objectif": "Réduire les retouches en façonnage",
            "indicateur": "Taux de retouche", "valeur_initiale": 20,
            "valeur_cible": 5, "valeur_actuelle": 14, "unite": "%",
            "date_echeance": "2027-06-30", "responsable": "Chef d'atelier",
            "statut": "EN_COURS", "preuve": "CQ hebdomadaire — registre de suivi",
        })
        self.assertEqual(created.status_code, 200, created.text)
        scorecard = self.client.get("/api/management/scorecard?jours=30")
        self.assertEqual(scorecard.status_code, 200, scorecard.text)
        goals = scorecard.json()["objectifs_actifs"]
        goal = next(g for g in goals if g["id"] == created.json()["id"])
        self.assertEqual(goal["progression_pct"], 40.0)
        self.assertIn("Saisie responsable", goal["source_valeur_actuelle"])
        self.assertTrue(any(m["axe"] == "FLUX INDUSTRIEL" and m["indicateur"].startswith("OEE")
                            for m in scorecard.json()["metrics"]))
        loss = self.api_create("l99_actions", {
            "date_action": "2026-12-08", "categorie_perte": "Casse/rebut",
            "description": "Casse récurrente sur manutention", "cout_estime": 12000,
            "responsable": "Pilote amélioration", "statut": "OUVERT",
        })
        self.assertEqual(loss.status_code, 200, loss.text)
        hse = self.api_create("safety_events", {
            "date_event": "2026-12-08", "atelier": "A1", "type_event": "PRESQU_ACCIDENT",
            "gravite": "GRAVE", "description": "Protecteur desserré, aucun blessé",
            "mesure_immediate": "Machine arrêtée et consignée", "responsable": "Responsable HSE",
            "statut": "OUVERT",
        })
        self.assertEqual(hse.status_code, 200, hse.text)
        daily = self.client.get("/api/management/daily")
        self.assertEqual(daily.status_code, 200, daily.text)
        self.assertIn("actions", daily.json())
        self.assertIn("lacunes_de_donnees", daily.json())
        self.assertIn("vérifier", daily.json()["note"].lower())
        safety_action = next(a for a in daily.json()["actions"] if a.get("route") == "m/safety_events")
        self.assertEqual(safety_action["priorite"], "P1")
        self.assertEqual(daily.json()["summary"]["evenements_hse_ouverts"], 1)
        loss_action = next(a for a in daily.json()["actions"] if a.get("route") == "m/l99_actions")
        self.assertIn("Casse récurrente", loss_action["titre"])

    def test_22_asset_work_orders_need_closeout_evidence_and_surface_overdue(self):
        asset = self.api_create("equipements", {
            "designation": "Four test fiabilité", "atelier": "A10", "etat": "EN_PANNE", "criticite": 5,
        })
        self.assertEqual(asset.status_code, 200, asset.text)
        asset_id = asset.json()["id"]
        opened = self.api_create("maintenance_work_orders", {
            "equipement_id": asset_id, "type_ordre": "CORRECTIF", "priorite": "P1",
            "date_ouverture": date.today().isoformat(),
            "date_prevue": (date.today() - timedelta(days=1)).isoformat(),
            "statut": "PLANIFIE", "symptome": "Température instable déclarée par l'opérateur",
        })
        self.assertEqual(opened.status_code, 200, opened.text)
        work_id = opened.json()["id"]
        board = self.client.get("/api/mes/asset-operations")
        self.assertEqual(board.status_code, 200, board.text)
        item = next(e for e in board.json()["equipements"] if e["id"] == asset_id)
        self.assertEqual(item["etat"], "EN_PANNE")
        self.assertTrue(any(a["priorite"] == "P1" for a in item["alertes"]))
        self.assertEqual(len(board.json()["ordres_ouverts"]), 1)
        daily = self.client.get("/api/management/daily")
        self.assertTrue(any(a["route"] == "m/maintenance_work_orders" and work_id in a["titre"]
                            for a in daily.json()["actions"]))
        rejected = self.client.patch(f"/api/maintenance_work_orders/{work_id}", json={"statut": "TERMINE"})
        self.assertEqual(rejected.status_code, 400)
        closed = self.client.patch(f"/api/maintenance_work_orders/{work_id}", json={
            "statut": "TERMINE", "action_realisee": "Sonde remplacée", "securite_intervention": "Équipement consigné selon la procédure locale",
            "date_cloture": date.today().isoformat(), "critere_verification": "Cycle à vide conforme à l'instruction validée",
            "preuve_verification": "Essai documenté par le technicien",
        })
        self.assertEqual(closed.status_code, 200, closed.text)
        reopened = self.client.patch(f"/api/maintenance_work_orders/{work_id}", json={"statut": "EN_COURS"})
        self.assertEqual(reopened.status_code, 409)
        deleted = self.client.delete(f"/api/maintenance_work_orders/{work_id}")
        self.assertEqual(deleted.status_code, 409)
    def test_23_oee_global_uses_relevé_weighted_average_and_contextual_reference(self):
        day = date.today().isoformat()
        for n in range(3):
            response = self.api_create("oee_logs", {
                "atelier": "A1", "date_releve": day, "temps_ouvert_min": 100,
                "temps_arret_min": 0, "takt_theorique_min": 1,
                "pieces_bonnes": 100, "pieces_rebut": 0,
            })
            self.assertEqual(response.status_code, 200, response.text)
        low = self.api_create("oee_logs", {
            "atelier": "A2", "date_releve": day, "temps_ouvert_min": 100,
            "temps_arret_min": 100, "takt_theorique_min": 1,
            "pieces_bonnes": 0, "pieces_rebut": 0,
        })
        self.assertEqual(low.status_code, 200, low.text)
        data = self.client.get("/api/mes/oee?jours=30").json()
        self.assertEqual(data["oee_moyen"], 75.0)
        self.assertEqual(data["repere_indicatif_pct"], 85.0)
        self.assertIn("non universel", data["note"])
    def test_24_data_directory_override_is_opt_in_and_resolved(self):
        default = Paths().base
        staging = str(Path(_TEST_HOME.name) / "copie de validation")
        with patch.dict(os.environ, {"ISSINDUST_DATA_DIR": staging}):
            self.assertEqual(Paths().base, os.path.abspath(staging))
        with patch.dict(os.environ, {"ISSINDUST_DATA_DIR": ""}):
            self.assertEqual(Paths().base, default)
    def test_25_skill_gap_creates_evidence_based_training_and_cannot_auto_close(self):
        person = "Opérateur formation test"
        gap = self.api_create("skills_matrix", {
            "operateur": person, "atelier": "A2", "competence": "FAÇONNAGE",
            "niveau": "1_INITIATION", "date_eval": date.today().isoformat(), "besoin_formation": True,
        })
        self.assertEqual(gap.status_code, 200, gap.text)
        plan = self.api_create("training_actions", {
            "operateur": person, "atelier": "A2", "competence": "FAÇONNAGE",
            "objectif_pedagogique": "Réaliser une vérification de bord selon l'instruction de travail",
            "mode_formation": "TUTORAT", "niveau_cible": "2_AUTONOME",
            "date_prevue": (date.today() - timedelta(days=1)).isoformat(), "statut": "PLANIFIE",
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        action_id = plan.json()["id"]
        development = self.client.get("/api/i5/development")
        self.assertEqual(development.status_code, 200, development.text)
        self.assertTrue(development.json()["besoins_declares"][0]["action_existante"])
        self.assertEqual(development.json()["summary"]["actions_en_retard"], 1)
        daily = self.client.get("/api/management/daily").json()
        self.assertTrue(any(a["route"] == "m/training_actions" and a["id"] == action_id
                            for a in daily["actions"]))
        refused = self.client.patch(f"/api/training_actions/{action_id}", json={"statut": "TERMINE"})
        self.assertEqual(refused.status_code, 400)
        closed = self.client.patch(f"/api/training_actions/{action_id}", json={
            "statut": "TERMINE", "date_realisee": date.today().isoformat(),
            "resultat": "PARTIEL", "preuve": "Observation du tuteur : pratique guidée, nouvel essai requis",
        })
        self.assertEqual(closed.status_code, 200, closed.text)
        deleted = self.client.delete(f"/api/training_actions/{action_id}")
        self.assertEqual(deleted.status_code, 409)
        matrix = self.client.get("/api/i5/skills").json()
        self.assertEqual(next(r for r in matrix["matrice"] if r["operateur"] == person)["niveau"], "1_INITIATION")
    def test_26_bi_csv_is_aggregated_authorized_and_deidentified(self):
        response = self.client.get("/api/analytics/operations.csv?jours=30")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/csv", response.headers.get("content-type", ""))
        self.assertIn("attachment; filename=operations_bi_30j_", response.headers.get("content-disposition", ""))
        rows = list(csv.DictReader(response.text.splitlines()))
        self.assertTrue(rows)
        self.assertTrue({"date_periode", "atelier", "domaine", "indicateur", "valeur", "unite", "enregistrements", "source"}.issubset(rows[0]))
        self.assertTrue(any(r["indicateur"] == "OEE_TRS" for r in rows))
        self.assertNotIn("Opérateur formation test", response.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
````

## Documentation incluse

Les documents suivants sont reproduits pour permettre une lecture de présentation sans ouvrir chaque fichier séparément. Ils restent consultables individuellement dans le dépôt.

### `README.md`

````markdown
# ISSINDUST-SPI v9.4.0 « TAKT »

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
````

### `CHANGELOG.md`

````markdown
# CHANGELOG — ISSINDUST-SPI

Format : Keep a Changelog (conventions usuelles). Versionnement sémantique.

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
````

### `SECURITY.md`

````markdown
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

# 2. Sauvegarder puis vérifier la signature
cp ~/ISSINDUST_DATA/issindust_v7.db ~/ISSINDUST_DATA/backups/manual.db
cd ~/ISSINDUST_DATA/backups && sha256sum -c manual.db.sha256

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
````

### `docs/STRATEGIE_OPERATOIRE.md`

````markdown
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
````

### `docs/ANALYSE_REPOS_INTEGRATION.md`

````markdown
# Audit d'intégration des dépôts proposés — ISSINDUST-SPI

**État de l'audit : 8 décembre 2026.** Les dépôts ci-dessous ont été examinés à partir de leurs métadonnées GitHub, README, arborescences visibles et licences déclarées lorsqu'elles existent. La présence d'une licence au niveau du dépôt ne couvre pas automatiquement les jeux de données, captures, modèles binaires ou dépendances tierces. Aucun code source externe n'est importé par cette évolution; les fonctionnalités sont conçues dans l'architecture existante et les obligations de licence sont conservées à l'esprit.

## Décision produit

ISSINDUST-SPI reste une application locale FastAPI/SQLite, sans dépendance à une plateforme cloud ni à des secrets externes. L'objectif n'est pas de fusionner 25 produits hétérogènes : cela augmenterait fortement la surface d'attaque, le coût de maintenance et le risque d'incompatibilité, tout en dégradant le fonctionnement hors-ligne sur PC modeste.

Les motifs retenus pour cette tranche sont :

- **Asset operations / MES** : ordre de travail maintenance structuré, relation à l'équipement et au signal Andon, échéance, sécurité d'intervention, cause, travaux, coûts/arrêt et preuve de remise en service; suppression interdite pour préserver l'historique; une clôture exige des éléments vérifiables.
- **Évaluation par preuves** : les signaux exposent les données qui les déclenchent, une action proposée et une réserve; l'algorithme de santé d'actif est clairement qualifié d'heuristique non prédictive.
- **Andon / qualité** : les contre-mesures déjà présentes gardent le principe « pas de clôture sans preuve », mais le dépôt `PrimeFoldTools/Andon` lui-même est un outil d'assurance qualité pour agents de codage, non un logiciel d'Andon industriel.
- **Analytique** : l'OEE global est maintenant pondéré par le nombre de relevés, plutôt que par la moyenne simple des moyennes par atelier. Le repère de 85 % est affiché comme indicatif, pas comme cible de conformité.
- **Local-first** : pas d'agent autonome, de connecteur Power BI ou de service IA externe activé. Les décisions d'atelier restent humaines et les données clients/personnel/production ne sont pas envoyées à une plateforme tierce.

## Matrice des 25 dépôts

| Dépôt | Licence déclarée / état observé | Pertinence et décision ISSINDUST-SPI |
|---|---|---|
| [aiot-elearning-platform](https://github.com/huynhkhuanit/aiot-elearning-platform) | MIT | LMS, parcours personnalisés et suivi de progression. Bon modèle de conception pour une future gestion locale des habilitations et recyclages opérateurs; pas de plateforme IA/vidéo ajoutée à cette tranche. |
| [IBM/AssetOpsBench](https://github.com/IBM/AssetOpsBench) | Apache-2.0 | Scénarios d'opérations d'actifs, maintenance et évaluation reproductible. Motif adapté : donnée observée → conclusion vérifiable → recommandation → mesure de performance. Le logiciel ne prétend pas exécuter le benchmark ni un agent prédictif. |
| [ricefishtech/industry4.0-mes](https://github.com/ricefishtech/industry4.0-mes) | Aucune licence détectée dans les métadonnées; README indique projet non maintenu/supporté et renvoie vers un autre dépôt | Références MES seulement (ordres, atelier, qualité). Pas de copie de code; dépendances anciennes et licence non établie. |
| [crbnos/carbon](https://github.com/crbnos/carbon) | API GitHub `NOASSERTION`; README affiche AGPL-3.0 | Architecture ERP/MRP/MES/QMS, lots et traçabilité très pertinente pour la feuille de route. Aucun code repris : clarifier l'avis de licence/obligations AGPL avant toute intégration ou distribution dérivée. Le schéma actuel ISSINDUST-SPI reste distinct. |
| [PrimeFoldTools/Andon](https://github.com/PrimeFoldTools/Andon) | MIT | Le dépôt implémente des garde-fous de complétion pour agents de développement, pas un tableau Andon de production. Seul le principe métier général de contre-mesure durable et de vérification est pertinent. |
| [jamesylgan/RoboAdvisor](https://github.com/jamesylgan/RoboAdvisor) | MIT | Conseiller en portefeuille de valeurs mobilières (projet ancien). Aucun conseil d'investissement ni portefeuille boursier ajouté à l'outil industriel algérien; les scénarios financiers déterministes déjà présents sont le bon périmètre. |
| [microsoft/SandDance](https://github.com/microsoft/SandDance) | MIT | Exploration visuelle et analyses exploratoires. Les vues KPI existantes adoptent l'objectif de rendre les données lisibles; un explorateur multidimensionnel complet est une évolution séparée, après définition des tables de faits et mesures. |
| [microsoft/powerbi-desktop-samples](https://github.com/microsoft/powerbi-desktop-samples) | MIT au dépôt; fichiers `.pbix`/exemples de données à examiner séparément | Références de mise en page et de modélisation, pas de fichier binaire ou jeu d'exemple incorporé. Les sorties CSV locales restent exportables pour une modélisation Power BI externe au logiciel. |
| [microsoft/powerbi-modeling-mcp](https://github.com/microsoft/powerbi-modeling-mcp) | MIT | Serveur MCP de modélisation pour des agents/outils de développement Power BI; hors chemin critique du logiciel métier, pas démarré par l'application et aucun accès agent aux données de production. |
| [microsoft/PowerBI-JavaScript](https://github.com/microsoft/PowerBI-JavaScript) | API GitHub `NOASSERTION`; README décrit un SDK d'intégration Power BI | L'intégration embarquée implique identité et configuration Power BI spécifiques, incompatibles avec le produit local hors-ligne sans exigences client explicites. Pas de jeton ni d'iframe distante ajoutés. |
| [anthropics/skills](https://github.com/anthropics/skills) | Aucune licence SPDX détectée par l'API | Dépôt d'instructions pour agents, pas de fonctionnalité métier. Pas de copie de skills/instructions ni exécution de scripts téléchargés. |
| [affaan-m/ECC](https://github.com/affaan-m/ECC) | MIT | Outils d'agent (mémoire, sécurité, skills, développement). Quelques principes de qualité logicielle sont reflétés par tests et validation; aucune infrastructure d'agent embarquée. |
| [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) | Aucune licence détectée par l'API | Conseils d'utilisation d'agents de programmation; utile comme rappel de vérification des hypothèses, mais pas comme module produit ni contenu recopié. |
| [langgenius/dify](https://github.com/langgenius/dify) | API GitHub `NOASSERTION`; composants et obligations à vérifier dans le dépôt | Plateforme de workflows/RAG/agents riche, mais trop lourde et orientée services pour l'installation locale actuelle. Aucun agent/RAG ne reçoit les données confidentielles de l'entreprise. Réévaluer seulement pour un projet de déploiement séparé, avec sécurité, licences et hébergement décidés. |
| [mattpocock/skills](https://github.com/mattpocock/skills) | MIT | Skills pour agents développeurs, pas une capacité runtime. La revue, les tests et la réduction d'ambiguïté sont appliqués au processus de livraison, sans dépendance. |
| [obra/superpowers](https://github.com/obra/superpowers) | MIT | Méthodologie d'assistance au développement. Ne remplace pas la gouvernance d'atelier, la validation métier ou les contrôles de sécurité d'ISSINDUST-SPI. |
| [ign-gpao/api](https://github.com/ign-gpao/api) | Aucune licence détectée par l'API | Exemple d'API de GPAO et séparation client/service; pas de code recopié sans licence. Les routes FastAPI locales gardent le contrat actuel. |
| [ign-gpao/client](https://github.com/ign-gpao/client) | Aucune licence détectée par l'API | Client de traitements/optimisation de ressources; pas directement adapté à la SPA locale. Aucune exécution batch externe ajoutée. |
| [racembs/ERP_JavaEE](https://github.com/racembs/ERP_JavaEE) | Dépôt/README non récupéré dans l'audit, licence non vérifiée | Pas de réutilisation de code ni de conclusions fonctionnelles sans inspection du dépôt et de sa licence. |
| [bekaddourelhadjali/GPAO](https://github.com/bekaddourelhadjali/GPAO) | Dépôt/README non récupéré dans l'audit, licence non vérifiée | Pas de réutilisation de code sans licence et revue de sécurité. La mention d'un ERP/GPAO seule ne suffit pas à établir sa qualité opérationnelle. |
| [MarwenTlili/issatex](https://github.com/MarwenTlili/issatex) | MIT | Parcours GPAO textile devis/OF/expédition/facturation; inspiration de flux, mais modèle de textile non transposable sans adaptations aux gammes et contraintes du verre. Pas de code incorporé. |
| [TRAORE-Ismael/GMAO_ERP](https://github.com/TRAORE-Ismael/GMAO_ERP) | Métadonnées GitHub sans licence SPDX; README affiche un badge MIT | Exemples Django de maintenance, rapports et ordres de fabrication. Licence à confirmer au niveau des fichiers avant copie; les champs/workflows maintenance sont réimplémentés proprement dans le registre local. |
| [rust-lang/rust](https://github.com/rust-lang/rust) | Apache-2.0 avec éléments/licences tierces dans l'arbre | Compilateur/écosystème système, pas une fonction métier. Aucun remplacement backend Rust; le coût de migration serait sans bénéfice démontré pour ce produit. |
| [tauri-apps/tauri](https://github.com/tauri-apps/tauri) | Projet sous double licence MIT/Apache-2.0 (à confirmer pour tout binaire distribué) | Candidat pour un emballage desktop natif à une phase ultérieure. Pas de shell natif ajouté maintenant : d'abord stabiliser parcours, sécurité, mises à jour, sauvegardes et installation sur les postes cibles. |
| [morluto/rea](https://github.com/morluto/rea) | MIT | Outils d'inspection/rétro-ingénierie pour comprendre des applications. Ce n'est pas une fonction de gestion du verre; aucun outil d'inspection ou code cible ajouté à l'application. |

## Feuille de route raisonnable

1. **Fiabiliser la maintenance** : faire renseigner équipements, criticité, responsables, historique; piloter les OT et faire auditer les règles par les techniciens/HSE.
2. **Compétences / formation** : relier les écarts de compétences à des actions de formation, preuves de qualification et dates de renouvellement, avec accès strictement réservé aux responsables habilités.
3. **BI ouverte** : un export CSV agrégé à la demande (`GET /api/analytics/operations.csv?jours=90`) et son contrat sémantique sont désormais décrits dans `docs/BI_MODELE_SEMANTIQUE.md`. Aucun accès Power BI direct ni transfert cloud n'est configuré. Les métriques OEE et finance portent des limites explicites; réconcilier les chiffres avant usage décisionnel externe.
4. **Analytique exploratoire** : ne développer une visualisation exploratoire qu'avec des jeux agrégés, une politique de confidentialité, des mesures et unités documentées.
5. **Éventuelle IA** : d'abord évaluer hors production sur des scénarios anonymisés, mesurer précision/rappel et coût des faux négatifs, faire valider chaque règle et conserver validation humaine. Pas de diagnostic automatique de panne, de qualité produit ou de sécurité.
6. **Préparation desktop** : évaluer Tauri sur des postes pilotes après définition d'une stratégie de mise à jour signée, chemin des données, sauvegarde/restauration, logs, contrôle d'accès et support.

## Compatibilité réglementaire

Ces inspirations ne constituent pas une preuve de conformité. Avant usage réel, faire valider les paramétrages fiscaux, sociaux, comptables, HSE, traçabilité produit, confidentialité et exigences sectorielles par les professionnels compétents en Algérie. Pour toute revendication ISO (y compris l'édition et les dates de transition), vérifier le texte officiel en vigueur et conduire l'analyse d'écart avec un responsable qualité compétent; ISSINDUST-SPI ne délivre aucune certification.
````

### `docs/BI_MODELE_SEMANTIQUE.md`

````markdown
# Export analytique BI — contrat de données

**Endpoint** : `GET /api/analytics/operations.csv?jours=90`  
**But** : faciliter un modèle Power BI / tableur local sans introduire de dépendance ou transfert cloud. L'endpoint est explicitement déclenché par l'utilisateur; il journalise l'export. L'export est limité aux faits agrégés ci-dessous et n'inclut ni identifiants d'opérateurs, ni client, ni référence de document.

## Sécurité et gouvernance

- L'utilisateur doit avoir l'accès au tableau de bord; seuls les domaines pour lesquels il a `can_view` sont interrogés. L'absence d'accès à tous les domaines retourne 403.
- Les cellules CSV débutant, après espaces/contrôles, par `=`, `+`, `-` ou `@` sont neutralisées pour les tableurs.
- L'archive est créée dans le répertoire d'exports local configuré et son action est inscrite au journal.
- Ne pas ouvrir automatiquement dans un outil externe et ne pas partager un export sans appliquer les règles internes de confidentialité et de conservation.
- Cet export constitue un point de départ, pas une définition comptable/statistique certifiée. Vérifier les données sources, le fuseau/calendrier et les règles métier avant toute décision.

## Schéma CSV (format long)

| Colonne | Signification |
|---|---|
| `date_periode` | Date de l'événement source (grain journalier), pas nécessairement date de comptabilisation |
| `atelier` | Atelier source ou `Tous ateliers` / `Non renseigné` |
| `domaine` | Production, flux, qualité, énergie, maintenance ou finance |
| `indicateur` | Nom stable de mesure |
| `valeur` | Valeur agrégée (décimales arrondies à 3 chiffres) |
| `unite` | Unité fournie; les indicateurs de nature distincte ne doivent pas être additionnés ensemble |
| `enregistrements` | Nombre d'enregistrements source dans le groupe; dénominateur du taux qualité |
| `source` | Table et précision sémantique du calcul |

La période `jours` est bornée par le validateur de l'application. Les jours sont filtrés par date SQLite; une date source future est exclue uniquement pour les factures. Les données historiques avec date future doivent être contrôlées dans les modules sources.

## Mesures et limites

- **OEE_TRS (%)** : moyenne arithmétique des relevés OEE journaliers/atelier, non pondérée par temps planifié. Ce n'est pas un TRS global consolidé; vérifier disponibilité/performance/qualité et le calendrier de production avant comparaison.
- **Temps_arret (min), pièces bonnes/rebut** : sommes des relevés OEE par date et atelier.
- **Signaux Andon** : nombre de signaux, rouges et oranges par date/atelier; ce ne sont pas des incidents uniques ni un taux de réponse.
- **Controles, Non_conformites, Taux_NC (%)** : contrôles et non-conformités groupés par date/atelier; le taux utilise `100 × NC / contrôles`. Définition selon `quality_controls.resultat`.
- **Electricite (kWh), Gaz (m3), Surface_produite (m2)** : sommes des relevés par date/atelier. Les intensités doivent être calculées avec un dénominateur de même périmètre et période, validé localement.
- **Temps_arret_OT (h), Cout_OT (DZD)** : OT de maintenance clôturés par date et atelier. Les coûts sont ceux saisis dans les OT, pas une valorisation comptable certifiée.
- **CA_facture_HT, Facture_TTC (DZD)** : sommes des factures non annulées/non brouillon, selon `date_facture` (période d'émission, pas date d'encaissement). Le code ne reconstruit pas la TVA, les avoirs, la balance client ou le chiffre d'affaires comptabilisé; effectuer une réconciliation comptable avant usage externe.
- **Montant_paye_saisi_factures (DZD)** : total du champ `montant_paye` pour les factures dont la date d'émission tombe dans la période (cohorte de factures), non un flux de caisse par date de paiement. Ni preuve bancaire, ni rapprochement.

## Import Power BI (proposition)

1. Importer le CSV comme table de faits `FactOperations`.
2. Convertir `date_periode` en Date, `valeur` en nombre décimal et `enregistrements` en entier; conserver `unite`, `domaine`, `indicateur`, `atelier`, `source` comme dimensions descriptives.
3. Créer une table calendrier locale et une relation un-à-plusieurs vers `FactOperations[date_periode]`.
4. Utiliser les filtres `domaine`, `indicateur`, `atelier` et respecter les unités. Ne pas sommer des lignes dont les indicateurs ou unités diffèrent.
5. Étiqueter les OEE de cet export « moyenne non pondérée des relevés »; utiliser une mesure pondérée uniquement si le temps planifié fiable est disponible et validé.
6. Réconcilier les indicateurs financiers avec le grand livre et la trésorerie avant communication; documenter le propriétaire, la fréquence de rafraîchissement et les contrôles qualité.

Aucune conformité ISO, comptable, fiscale ou de protection des données n'est revendiquée par cet export.
````

### `docs/MISE_A_JOUR.md`

````markdown
# Mettre à jour ISSINDUST-SPI chez vous — v9.4.0 TAKT

La base utilisateur est séparée du code. Le chemin historique reste `~/ISSINDUST_DATA/issindust_v7.db` si la variable `ISSINDUST_DATA_DIR` n'est pas définie. **Ne supprimez ni ne remplacez jamais `~/ISSINDUST_DATA` pendant l'installation du code.**

> **État de publication :** la v9.4.0 de cette livraison est préparée sur la branche de travail Arena et n'est pas publiée sur `main`. Utilisez le paquet source joint à cette livraison. N'exécutez pas `git pull origin main` pour obtenir ces changements tant qu'ils n'ont pas été publiés sur cette branche principale.

## 1. Arrêter et sauvegarder les données

1. Fermez ISSINDUST-SPI et attendez l'arrêt du serveur. Ne copiez pas la base pendant que l'application écrit dedans.
2. Faites une copie complète, horodatée :

```bash
cp -a "$HOME/ISSINDUST_DATA" "$HOME/ISSINDUST_DATA_avant_maj_$(date +%Y%m%d_%H%M%S)"
```

3. Vérifiez la présence de la base et des sauvegardes :

```bash
ls -lah "$HOME/ISSINDUST_DATA"
ls -lah "$HOME"/ISSINDUST_DATA_avant_maj_*/
```

Vous pouvez aussi créer une sauvegarde via **Command Center → Sauvegarde DB**. Gardez le fichier `.sha256` associé à la sauvegarde.

## 2. Installer le code 9.4.0 dans un nouveau dossier

### À partir du paquet source fourni

Téléchargez les deux fichiers joints (`ISSINDUST-SPI-v9.4.0-source.zip` et `ISSINDUST-SPI-v9.4.0-source.zip.sha256`) dans le même dossier, par exemple `~/Téléchargements`. Il faut d'abord **se placer dans ce dossier** : le terminal ne trouve pas un téléchargement simplement parce que son nom est saisi depuis `~`.

```bash
cd "$HOME/Téléchargements"   # remplacez par ~/Downloads si c'est votre dossier
ls -lh ISSINDUST-SPI-v9.4.0-source.zip ISSINDUST-SPI-v9.4.0-source.zip.sha256
sha256sum -c ISSINDUST-SPI-v9.4.0-source.zip.sha256
```

Ne continuez que si les deux fichiers sont listés et si le résultat de `sha256sum` est `OK`. Puis extrayez et installez le code dans un nouveau dossier :

```bash
mkdir -p "$HOME/issindust_spi_9.4.0"
unzip ISSINDUST-SPI-v9.4.0-source.zip -d "$HOME/issindust_spi_9.4.0"
cd "$HOME/issindust_spi_9.4.0/ISSINDUST-SPI-v9.4.0"
source ~/mon_environnement/bin/activate
python -m pip install -r requirements.txt
```

Le paquet inclut le code, les tests et la documentation, mais **pas** `.git`, la base, vos sauvegardes, des secrets ou un environnement virtuel. Gardez l'ancienne version en place jusqu'à la fin de la recette.

### Si vous utilisez Git après publication sur `main`

Cette méthode n'est valable qu'après publication effective de la version :

```bash
cd ~/issindust_spi-v7
git status --short
```

Si des modifications locales sont affichées, sauvegardez-les avant de continuer. Après publication seulement :

```bash
git fetch origin
git pull --ff-only origin main
source ~/mon_environnement/bin/activate
python -m pip install -r requirements.txt
```

## 3. Tester la nouvelle version sur une copie isolée

La v9.4.0 accepte `ISSINDUST_DATA_DIR` afin de faire une recette sans toucher à la base active. L'application doit être arrêtée avant de copier les données. Dans le dossier du code 9.4.0, créez la copie et gardez ces commandes dans le même terminal :

```bash
export ISSINDUST_DATA_TEST="$HOME/ISSINDUST_DATA_TEST_9_4_$(date +%Y%m%d_%H%M%S)"
cp -a "$HOME/ISSINDUST_DATA" "$ISSINDUST_DATA_TEST"
export ISSINDUST_DATA_DIR="$ISSINDUST_DATA_TEST"
python -c 'from app.config import Config; print(Config.PATHS.db_path)'
```

Vérifiez que le chemin affiché contient `ISSINDUST_DATA_TEST_`. Si ce n'est pas le cas, arrêtez-vous et ne lancez pas l'application. Puis, dans le même terminal et depuis le dossier du projet :

```bash
python -m unittest discover -s tests -v
python run_issindust_spi.py
```

La recette doit utiliser **uniquement la copie**. Vérifiez la connexion, les tableaux de bord, les données visibles, la création et clôture d'un OT fictif, les exports et une sauvegarde. N'utilisez pas une panne ou un incident réel comme donnée de test.

Arrêtez le serveur avec `Ctrl+C`. La variable de recette doit être enlevée avant l'usage normal :

```bash
unset ISSINDUST_DATA_DIR
```

## 4. Bascule sur vos données habituelles

Depuis le nouveau dossier du code, avec la variable précédente enlevée :

```bash
source ~/mon_environnement/bin/activate
python run_issindust_spi.py
```

Le lancement sans variable de chemin reprend `~/ISSINDUST_DATA/issindust_v7.db`. Vérifiez vos comptes existants, les historiques, les modules et les sauvegardes. L'archive ne contient aucune donnée d'entreprise. La sauvegarde préalable reste indispensable; une ancienne version peut ne pas comprendre une base modifiée par une version ultérieure.

## 5. Revenir en arrière

1. Arrêtez le serveur.
2. Mettez de côté le dossier de données courant sans le supprimer.
3. Restaurez la copie horodatée faite avant l'installation, si la base de production a été modifiée et que le retour arrière est nécessaire.
4. Relancez l'ancien code et son environnement Python.

Ne restaurez pas de base pendant que l'application fonctionne. Si de nouvelles saisies ont été faites après la mise à jour, conservez-les séparément avant toute restauration.

## Sécurité

- Le serveur reste sur `127.0.0.1:8787`; ne l'exposez pas au réseau de l'atelier sans architecture adaptée.
- Ne transmettez pas votre base, vos mots de passe ou vos sauvegardes par un lien public.
- En cas de doute, arrêtez l'application et testez une restauration sur une copie séparée.
````

### `docs/GUIDE_UTILISATEUR.md`

````markdown
# Guide de démarrage — ISSINDUST-SPI v9.4.0 TAKT

## 1. Installer et lancer

```bash
source ~/mon_environnement/bin/activate
cd ~/issindust-spi-v7
pip install -r requirements.txt
python run_issindust_spi.py
```

Le terminal affiche `ISSINDUST-SPI v9.4.0 'TAKT' → http://127.0.0.1:8787` et le navigateur s'ouvre automatiquement.

## 2. Première session (ordre obligatoire)

1. Connexion : `admin` / `admin`.
2. Bouton **Mot de passe** (barre latérale) → changer immédiatement.
3. Administration → Paramètres → compléter NIF, NIS, NRC, AI, RIB, téléphone, email.
4. Administration → Utilisateurs → créer les comptes réels (DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION) avec mots de passe ≥ 8 caractères.
5. Définir les habilitations par module pour chaque utilisateur.

## 3. Routine quotidienne recommandée

| Moment | Action |
|---|---|
| Début de poste | Revue quotidienne SQCDP : vérifier les alertes dans les fiches source, nommer un responsable et une échéance; parcourir ensuite le Command Center |
| Réception matière | Stocks → Mouvement **ENTRÉE** (stock mis à jour automatiquement) |
| Devis client | Ventes → Devis → lignes → statut ENVOYÉ ; à l'acceptation → Commande |
| Facturation | Ventes → Facture (liée à la commande) → lignes → statut **ÉMISE** (écritures comptables automatiques) |
| Encaissement | Enregistrer le montant payé sur la facture |
| Production | Formats/Lots → plan de coupe estimatif → OF → relevés OEE/Andon et CQ selon les gammes validées |
| Arrêt ou anomalie machine | Équipements → Fiabilité & ordres maintenance → créer/affecter un OT; appliquer les procédures HSE locales; ne clore qu'après travaux, vérification et preuve |
| Pilotage stratégique | Scorecard → définir des objectifs Hoshin/OKR avec indicateur, propriétaire, cible contextualisée, échéance et preuve |
| Achats équipements | Devis multiples → « Comparer tous les devis » (score /100) → décision |
| Fin de journée | Command Center → 💾 Sauvegarde DB |

## 4. Limites importantes des indicateurs

- Les alertes et priorités sont des aides au triage basées sur les enregistrements saisis; elles ne remplacent pas la vérification terrain, les consignes HSE ou la décision d'un technicien.
- Le score de santé machine est heuristique, non prédictif; le MTBF réel n'est pas calculé faute d'heures de fonctionnement fiables.
- Un repère OEE de 85 % est indicatif, pas un objectif universel. Définir les cibles par équipement, équipe et mix produit.
- Le calculateur de coupe donne une estimation par surface et n'est pas un optimiseur géométrique 2D validé pour les sens, bords et traits de coupe.
- Cibles financières, règles fiscales et exigences réglementaires doivent être validées par les responsables compétents en Algérie.

## 5. Raccourcis

- **Ctrl+K** : palette de commandes (aller à n'importe quel module/action)
- **◐ Thème** : clair/sombre (mémorisé)
- **⬇ CSV** sur chaque module : export compatible tableur/comptabilité

## 6. Aide-mémoire des moteurs

| Outil | Où | Ce qu'il fait |
|---|---|---|
| Estimateur de coupe | Plans de coupe | Rendement surfacique estimé, chutes, nombre de feuilles et coût indicatif; les contraintes géométriques doivent être validées par le plan de coupe réel |
| Score devis /100 | Devis équipements | Pondération 25 prix / 20 qualité / 18 efficacité / 15 SAV / 10 délai / 7 garantie / 5 énergie ; ≥ 75 = RECOMMANDÉ |
| BATNA | Offres fournisseurs | Score /5 pondéré 9 critères ; ≥ 4,2 = RETENIR |
| Monte Carlo | Finance | P10 / P50 / P90 du résultat net (volatilité 20 %, garde-fou anti-incohérence) |
| ABC | Articles | Classe A = 80 % valeur cumulée, B = 95 %, C = reste |
| GHOST | Risques | Score = Probabilité × Impact (1–25) |
````

### `docs/ISO_9001_MAPPING.md`

````markdown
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
````

### `docs/LEAN_INDUSTRIE5.md`

````markdown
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
````

## Vérification de cette livraison

La suite automatisée comprend 26 tests pour la version présentée. Lors de la préparation de cette édition, les 26 tests ont réussi; la compilation Python, la vérification de syntaxe JavaScript (`node --check app/static/app.js`) et `git diff --check` ont également réussi. Un avertissement de dépréciation Starlette/httpx peut apparaître dans l’environnement de test; il n’a pas empêché la réussite des tests.

Pour reproduire les tests dans l’environnement Python du projet :

```bash
python -m unittest discover -s tests -v
```

Pour les instructions d’installation, de sauvegarde et de recette sur une copie isolée, consulter `docs/MISE_A_JOUR.md` (reproduit ci-dessus). Ne pas remplacer une base de données d’entreprise sans sauvegarde vérifiée.
