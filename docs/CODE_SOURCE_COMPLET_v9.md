# ISSINDUST-SPI v9 « TAKT » — CODE SOURCE COMPLET

> **Snapshot de présentation pour expert** — transcription archivée de fichiers du dépôt
> `lamineissad3-star/issindust_spi-v7` (référence indiquée à la génération : branche `main`, commit `d64999f`).
> Généré le 2026-12-08. Ce document décrit l'état à sa génération et **n'est plus une transcription garantie de l'arbre courant** : les correctifs issus de la campagne TAKT sont conservés dans les fichiers applicatifs et la suite `tests/test_ultra_operational.py`. Les affirmations normatives et dates figurant dans ce snapshot sont historiques et non vérifiées ici; ne pas les utiliser comme preuve de conformité. Pour le code et les règles actuels, utiliser directement l'arbre Git et les référentiels officiels à jour.

## Identité du logiciel

| Élément | Valeur |
|---|---|
| Nom | ISSINDUST-SPI |
| Version livrée | **9.1.0 « TAKT »** (v9.0 TAKT + durcissement issu de la campagne de tests limites 152/152 PASS) |
| Domaine | Transformation de verre plat (feuilleté EVA) — Béjaïa, Algérie |
| Stack | Python 3.12 · FastAPI · SQLite (WAL) · SPA JavaScript vanilla zéro-dépendance (SVG natif, hors-ligne) |
| Sécurité | PBKDF2-HMAC-SHA256 260 000 itérations · sessions HttpOnly SameSite · anti-bruteforce · CSP · audit chaîné SHA-256 · backups signés |
| Conformité | ISO 9001:2026 (publiée le 16/09/2026, transition jusqu'au 30/09/2029 — source iso.org) · TVA 19 %/9 % · NIF/NIS/NRC/AI/RIB |
| Exécution | Strictement local : `127.0.0.1:8787`, aucune donnée ne sort du poste |

## Carte du document

| Partie | Contenu |
|---|---|
| **1. Code source** | 12 fichiers Python/JS/CSS/HTML (application complète) |
| **2. Documentation** | README, CHANGELOG, SECURITY, ISO 9001, Lean/I5, guide utilisateur |
| **3. Annexe** | Logo officiel (base64) + procédure de reconstruction |

---

# PARTIE 1 — CODE SOURCE

## 1.1 · `app/config.py`

*Configuration centrale (version, modules, sécurité, chemins, entreprise) — 68 lignes.*

````python
# -*- coding: utf-8 -*-
"""Configuration ISSINDUST-SPI v7 NEXUS."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Paths:
    base: str = field(default_factory=lambda: os.path.join(os.path.expanduser("~"), "ISSINDUST_DATA"))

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
    VERSION = "9.1.0"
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

## 1.2 · `app/security.py`

*Sécurité : PBKDF2, sessions, politique mot de passe, anti-bruteforce, hash d'audit — 107 lignes.*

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

## 1.3 · `app/db.py`

*Couche données : DDL génératif, seeds, migrations, audit chaîné SHA-256, backup signé — 255 lignes.*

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
        sha = hashlib.sha256(open(dest, "rb").read()).hexdigest()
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

## 1.4 · `app/models.py`

*Registre déclaratif des 29 modèles (source unique DDL + API + UI) — 523 lignes.*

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
    "qms_audits": {
        "module": "qms", "naming": "AUD", "label": "Audits internes QMS", "icon": "📋",
        "title_field": "titre",
        "fields": {
            "titre": FIELD("Titre", required=True),
            "norme": FIELD("Référentiel", default="ISO 9001:2026"),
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
        "module": "equipements", "naming": "MNT", "label": "Maintenances", "icon": "🔧",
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
    "gouvernance": "Gouvernance", "qms": "Qualité ISO 9001", "i5": "Industrie 5.0", "admin": "Administration",
}

MODULE_ICONS = {
    "dashboard": "⚡", "ventes": "🧾", "achats": "🤝", "stocks": "📦", "production": "🏭",
    "equipements": "⚙️", "finance": "📈", "gouvernance": "🧭", "qms": "🏅", "i5": "🌱", "admin": "🔐",
}
````

## 1.5 · `app/engines.py`

*Moteurs métier : financier, stock, ABC, portfolio, Monte Carlo, équipement, verre, BATNA, cashflow, breakeven, tornado, KPI, OEE, actifs, takt, carbone — 394 lignes.*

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
    try:
        import numpy as np
    except Exception:
        return None
    ca_base = float(ca_base)
    marge = float(marge_pct) / 100
    charges_fixes = ca_base * marge - float(resultat_net_base)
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
        surface_feuille = MoteurVerre.surface_m2(largeur_feuille_mm, hauteur_feuille_mm)
        if surface_feuille <= 0:
            raise ValueError("Dimensions de feuille invalides (largeur et hauteur strictement positives).")
        for p in pieces:
            try:
                lp, hp, q = float(p.get("largeur", 0) or 0), float(p.get("hauteur", 0) or 0), int(p.get("quantite", 1) or 1)
            except (TypeError, ValueError):
                raise ValueError("Pièce invalide : dimensions numériques attendues (mm) et quantité entière.")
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
        out = []
        ca = float(ca_mensuel)
        for m in range(1, 13):
            encaissement = ca if m - encaissement_delai_mois <= 0 else ca * (0.7 if m - encaissement_delai_mois == 1 else 0.95)
            marge = encaissement * float(marge_pct) / 100
            net = marge - float(charges_fixes_mensuelles)
            out.append({"mois": m, "ca": round(ca, 2), "encaissement": round(encaissement, 2), "marge": round(marge, 2), "resultat": round(net, 2)})
            ca *= 1.02
        return out


class MoteurBreakeven:
    """Seuil de rentabilité (cost-volume-profit). Formules standard de gestion :
    CA* = Charges fixes / Taux de marge sur coûts variables (TMSVC) ;
    TMSVC = (CA - Coûts variables) / CA."""

    @staticmethod
    def seuil(charges_fixes: float, ca: float, couts_variables: float) -> dict:
        cf, ca, cv = float(charges_fixes), float(ca), float(couts_variables)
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
    """Santé des actifs (pattern IBM/AssetOpsBench : preuves opérationnelles → prochaine action).
    MTBF = temps de fonctionnement / nombre de pannes ; MTTR = durée moyenne de réparation."""

    @staticmethod
    def sante(nb_correctives: int, mtbf_jours: float, mttr_heures: float) -> dict:
        nb, mtbf, mttr = int(nb_correctives or 0), float(mtbf_jours or 0), float(mttr_heures or 0)
        score = 100.0
        score -= min(40, nb * 8)                     # fréquence des pannes
        if mtbf > 0:
            score -= min(25, max(0, (90 - mtbf) * 0.25))  # MTBF < 90 j pénalise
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
        if k < 0 or f < 0 or g < 0:
            raise ValueError("Les consommations et facteurs doivent être positifs ou nuls.")
        co2_kwh = k * f
        co2_gaz = g * float(facteur_gaz_kgco2_m3 or 0)
        return {"co2_electricite_kg": round(co2_kwh, 1), "co2_gaz_kg": round(co2_gaz, 1),
                "co2_total_kg": round(co2_kwh + co2_gaz, 1)}
````

## 1.6 · `app/api.py`

*API FastAPI : auth, CRUD générique, MES lean, Industrie 5.0, finance, administration — 920 lignes.*

````python
# -*- coding: utf-8 -*-
"""API ISSINDUST-SPI v7 NEXUS : authentification, CRUD générique, moteurs, exports."""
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
                datetime.fromisoformat(str(val))
            except ValueError:
                raise HTTPException(400, f"Date invalide pour « {name} » (format attendu AAAA-MM-JJ) : {val!r}")
        out[name] = val
    return out


def _jours_fenetre(jours: int) -> int:
    """Fenêtre d'analyse bornée : 1..3650 jours (rejet des valeurs non exploitables)."""
    j = int(jours or 0)
    if j < 1 or j > 3650:
        raise HTTPException(400, "Paramètre « jours » invalide : fournir une valeur entre 1 et 3650.")
    return j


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
    """v9.1 : relevés d'énergie négatifs refusés à l'écriture (kwh/gaz/m² ≥ 0) —
    une consommation négative fausse l'intensité carbone et le bilan Industrie 5.0."""
    if model != "energy_readings":
        return
    for k in ("kwh", "m2_produits", "gaz_m3"):
        v = data.get(k)
        if v is not None and v != "" and float(v) < 0:
            raise HTTPException(400, f"Relevé d'énergie refusé : « {k} » doit être positif ou nul.")


def _delete_garde(db: DB, model: str, item_id: str) -> None:
    """v9.1 : intégrité comptable & preuve ISO — refus de suppression :
    • d'une facture déjà comptabilisée (utiliser le statut ANNULÉE, traçabilité §8.7) ;
    • d'une contre-mesure rattachée à une non-conformité close (preuve d'action)."""
    if model == "factures":
        n = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
        if n:
            raise HTTPException(409, "Facture comptabilisée : suppression interdite (traçabilité ISO 9001 §8.7). Passez son statut à ANNULÉE.")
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
    response.set_cookie("issindust_session", token, httponly=True, samesite="lax")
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
    except ValueError as e:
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
    return MoteurCashflow.previsionnel_12_mois(ca_mensuel, marge_pct, charges_fixes)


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
    oee_moyen = round(sum((a["oee"] or 0) for a in par_atelier) / len(par_atelier), 1) if par_atelier else None
    return {"jours": jours, "par_atelier": par_atelier, "tendance": tendance,
            "pertes_par_motif": motifs, "oee_moyen": oee_moyen,
            "cible_world_class": 85.0}


@router.get("/mes/assets")
def mes_assets(request: Request):
    """Santé des équipements : MTBF, MTTR, score (pattern AssetOpsBench — preuve → action)."""
    db: DB = request.app.state.db
    require(db, request, "equipements")
    equipements = db.rows("SELECT id, designation AS nom, etat AS statut FROM equipements")
    out = []
    for e in equipements:
        mnts = db.rows("SELECT type_operation, duree_arret_heures, date_operation FROM maintenances_equipements WHERE equipement_id=? ORDER BY date_operation", (e["id"],))
        correctives = []
        for m in mnts:
            if m["type_operation"] != "CORRECTIVE":
                continue
            # v9.1 : dates invalides/legacy ignorées au lieu de faire planter /mes/assets
            try:
                datetime.fromisoformat(str(m["date_operation"]))
            except (TypeError, ValueError):
                continue
            correctives.append(m)
        nb = len(correctives)
        mttr = round(sum(float(m["duree_arret_heures"] or 0) for m in correctives) / nb, 1) if nb else 0.0
        mtbf = 0.0
        if nb >= 2:
            span = (datetime.fromisoformat(correctives[-1]["date_operation"]) - datetime.fromisoformat(correctives[0]["date_operation"])).days
            mtbf = round(max(span, 0) / (nb - 1), 1)
        sante = MoteurAsset.sante(nb, mtbf, mttr)
        out.append({"equipement_id": e["id"], "nom": e["nom"], "nb_pannes": nb, "mtbf_jours": mtbf or None,
                    "mttr_heures": mttr or None, **sante})
    out.sort(key=lambda x: x["score_sante"])
    return {"equipements": out, "urgents": [e for e in out if e["statut"] == "URGENT"]}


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


@router.post("/mes/takt")
def mes_takt(payload: dict, request: Request):
    db: DB = request.app.state.db
    require(db, request, "production")
    try:
        return MoteurTakt.takt(payload.get("temps_ouvert_min", 0), payload.get("demande_pieces", 0))
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- exports ----------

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
        if isinstance(v, str) and v[:1] in ("=", "+", "@", "\t"):
            return "'" + v
        if isinstance(v, str) and v[:1] == "-" and len(v) > 1 and not v[1].isdigit() and v[1] != ".":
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
    """Pattern Andon (PrimeFoldTools) : « pas de terminé sans preuve » — une non-conformité
    ne peut pas être close sans contre-mesure permanente enregistrée."""
    if model != "quality_controls" or data.get("statut") != "CLOS":
        return
    rows = db.rows("SELECT resultat FROM quality_controls WHERE id=?", (item_id,))
    resultat = rows[0]["resultat"] if rows else data.get("resultat")
    if resultat != "NON_CONFORME":
        return
    cm = db.scalar("SELECT COUNT(*) FROM countermeasures WHERE ref_origine=?", (str(item_id),))
    if not cm:
        raise HTTPException(400, "Clôture refusée : enregistrer d'abord une contre-mesure permanente (module Qualité → Contre-mesures, réf. origine = " + str(item_id) + ")")


def _after_write(db: DB, model: str, item_id: str, data: dict, user: dict) -> None:
    if model == "mouvements_stock":
        sign = {"ENTRÉE": +1, "RETOUR": +1, "AJUSTEMENT+": +1, "SORTIE": -1, "AJUSTEMENT-": -1}.get(data.get("type_mouvement"), 0)
        if sign and "quantite" in data:
            db.execute("UPDATE articles SET stock_actuel = COALESCE(stock_actuel,0) + ? WHERE id=?",
                       (sign * float(data["quantite"]), data.get("article_id")))
    if model == "factures":
        statut = data.get("statut")
        if statut in ("ÉMISE", "PARTIELLEMENT_PAYÉE", "PAYÉE", "EN_RETARD"):
            has = db.scalar("SELECT COUNT(*) FROM journal_entries WHERE ref_type='facture' AND ref_id=?", (item_id,))
            if not has:
                # v8 : les montants viennent TOUJOURS de la base (le payload peut ne
                # contenir que le statut) — corrige les écritures à 0 DA de v7.
                fr = db.rows("SELECT client_id, montant_ht, montant_tva, montant_ttc FROM factures WHERE id=?", (item_id,))
                if fr:
                    montant_ht, montant_tva, montant_ttc = float(fr[0]["montant_ht"] or 0), float(fr[0]["montant_tva"] or 0), float(fr[0]["montant_ttc"] or 0)
                else:
                    montant_ht, montant_tva, montant_ttc = float(data.get("montant_ht", 0)), float(data.get("montant_tva", 0)), float(data.get("montant_ttc", 0))
                client = db.rows("SELECT raison_sociale FROM clients WHERE id=?", ((fr[0]["client_id"] if fr else data.get("client_id")),))
                lib = f"Facture {item_id} - {client[0]['raison_sociale'] if client else '?'}"
                for compte, debit, credit in (("411", montant_ttc, 0), ("44571", 0, montant_tva), ("70x", 0, montant_ht)):
                    db.execute("INSERT INTO journal_entries (compte, libelle, debit, credit, ref_type, ref_id, user) VALUES (?,?,?,?,?,?,?)",
                               (compte, lib, debit, credit, "facture", item_id, user["username"]))
    if model == "risques":
        p, i = float(data.get("probabilite", 3)), float(data.get("impact", 3))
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
    # v9 : valeurs par défaut du registre appliquées serveur (ERPNext-like) —
    # évite les statuts NULL lors des créations via API.
    for fname, fspec in spec["fields"].items():
        if fname not in data and fspec.get("default") is not None and fspec["type"] != "password":
            data[fname] = fspec["default"]
    # v9.1 : identifiant candidat calculé AVANT les gardes (validation OEE en création)
    item_id = payload.get("id") or ("" if model == "utilisateurs" else db.next_num(spec["naming"], model))
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _nc_close_garde(db, model, payload.get("id") or "", data)
    # v9.1 : 0 est une valeur valide (pièces_bonnes=0, kwh=0…) — seuls None/chaîne vide manquent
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
    data = sanitize(model, payload)
    _oee_garde(db, model, item_id, data)
    _energy_garde(model, data)
    _nc_close_garde(db, model, item_id, data)
    if model == "utilisateurs":
        if data.get("role") and data["role"] not in Config.ROLES:
            raise HTTPException(400, f"Rôle invalide : {data['role']}. Rôles admis : {', '.join(Config.ROLES)}.")
        if payload.get("password"):
            err = Security.policy_error(payload["password"])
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
    db.execute(f"DELETE FROM {lines_spec['table']} WHERE {fk}=?", (item_id,))
    totals = MoteurFinancier.totaux_document(lines)
    for l in clean:
        db.execute(
            f"INSERT INTO {lines_spec['table']} ({fk}, designation, quantite, prix_unitaire, remise_pct, tva_taux, total_ht) VALUES (?,?,?,?,?,?,?)",
            (item_id, l["designation"], l["q"], l["pu"], l["rp"], l["tv"],
             MoteurFinancier.ligne_ht(l["q"], l["pu"], l["rp"])))
    db.execute(f"UPDATE {model} SET montant_ht=?, montant_tva=?, montant_ttc=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
               (totals["montant_ht"], totals["montant_tva"], totals["montant_ttc"], item_id))
    db.log(user["username"], "LINES", model, item_id, f"{len(lines)} lignes")
    return totals
````

## 1.7 · `app/main.py`

*Point d'entrée : app FastAPI, en-têtes de sécurité (CSP), santé, run() — 67 lignes.*

````python
# -*- coding: utf-8 -*-
"""Point d'entrée applicatif ISSINDUST-SPI v8 SENTINEL."""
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

## 1.8 · `run_issindust_spi.py`

*Lanceur — 13 lignes.*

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

## 1.9 · `requirements.txt`

*Dépendances — 6 lignes.*

````text
fastapi>=0.115
uvicorn>=0.30
numpy>=1.26
reportlab>=4.0
httpx>=0.27
````

## 1.10 · `app/static/index.html`

*SPA — squelette (login, shell, palette, modal) — 70 lignes.*

````html
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ISSINDUST-SPI v7 NEXUS</title>
<link rel="stylesheet" href="/static/style.css">
</head>
<body data-theme="dark">
<div id="app">
  <div id="login-view" class="login-wrap hidden">
    <div class="login-card">
      <div class="login-logo"><img src="/static/logo_issindust.png" alt="Logo ISSINDUST"></div>
      <h1>ISSINDUST-SPI</h1>
      <p class="login-sub">v7.0 NEXUS — Système de Pilotage Industriel</p>
      <form id="login-form">
        <input type="text" id="login-user" placeholder="Identifiant" autocomplete="username" required>
        <input type="password" id="login-pass" placeholder="Mot de passe" autocomplete="current-password" required>
        <button type="submit" class="btn btn-primary btn-block">Connexion</button>
        <p id="login-error" class="error hidden"></p>
      </form>
      <p class="login-foot">ISO 9001:2026</p>
    </div>
  </div>

  <div id="main-view" class="hidden">
    <aside id="sidebar">
      <div class="side-head">
        <img class="side-logo" src="/static/logo_issindust.png" alt="ISSINDUST">
        <div class="side-head-row">
          <span class="side-title">ISSINDUST<b>SPI</b></span>
          <span class="side-version" id="side-version"></span>
        </div>
      </div>
      <nav id="side-nav"></nav>
      <div class="side-foot">
        <button id="btn-theme" class="btn btn-ghost btn-sm" title="Thème clair/sombre">◐ Thème</button>
        <button id="btn-pwd" class="btn btn-ghost btn-sm">Mot de passe</button>
        <button id="btn-logout" class="btn btn-ghost btn-sm">Quitter</button>
      </div>
    </aside>
    <main id="main">
      <header id="topbar">
        <button id="btn-palette" class="btn btn-ghost btn-sm" title="Palette de commandes (Ctrl+K)">⌘ Recherche <kbd>Ctrl K</kbd></button>
        <span id="topbar-user" class="topbar-user"></span>
      </header>
      <div id="content"></div>
    </main>
  </div>

  <div id="palette" class="palette-wrap hidden">
    <div class="palette">
      <input type="text" id="palette-input" placeholder="Aller à… (module, modèle, action)">
      <div id="palette-results"></div>
    </div>
  </div>

  <div id="modal" class="modal-wrap hidden">
    <div class="modal-card">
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

## 1.11 · `app/static/style.css`

*SPA — design tokens (US/EU), thèmes clair/sombre — 155 lignes.*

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
````

## 1.12 · `app/static/app.js`

*SPA — logique complète (routeur, vues, graphiques SVG natifs) — 721 lignes.*

````javascript
/* ISSINDUST-SPI v9 TAKT — frontend SPA zéro-dépendance (hors-ligne) */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const fmtDA = (v) => new Intl.NumberFormat("fr-DZ", { maximumFractionDigits: 0 }).format(v || 0) + " DA";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { me: null, models: null, theme: localStorage.getItem("theme") || "dark" };
document.body.dataset.theme = state.theme;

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
  gouvernance: "Gouvernance", qms: "Qualité ISO 9001", admin: "Administration",
};
const MODULE_ICONS = { dashboard: "⚡", ventes: "🧾", achats: "🤝", stocks: "📦", production: "🏭", equipements: "⚙️", finance: "📈", gouvernance: "🧭", qms: "🏅", admin: "🔐" };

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
    }
    for (const [name, spec] of items) {
      g.innerHTML += `<button class="nav-item" data-route="m/${name}"><span class="nav-ico">${spec.icon || "•"}</span>${esc(spec.label)}</button>`;
    }
    if (mod === "finance") {
      g.innerHTML += `<button class="nav-item" data-route="m/finance_view"><span class="nav-ico">📊</span>Plan & simulations</button>`;
    }
    if (mod === "production") {
      g.innerHTML += `<button class="nav-item" data-route="m/mes_andon_view"><span class="nav-ico">🚨</span>Board Andon</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/mes_oee_view"><span class="nav-ico">📈</span>OEE / TRS</button>`;
    }
    if (mod === "i5") {
      g.innerHTML += `<button class="nav-item" data-route="m/i5_carbon_view"><span class="nav-ico">🌱</span>Carbone & énergie</button>`;
      g.innerHTML += `<button class="nav-item" data-route="m/i5_skills_view"><span class="nav-ico">🧑‍🏭</span>Compétences (I5.0)</button>`;
    }
    nav.appendChild(g);
  }
  $$(".nav-item", nav).forEach((b) => (b.onclick = () => { location.hash = "#/" + b.dataset.route; }));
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
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.route === location.hash.replace(/^#\//, "")));
  const h = location.hash.replace(/^#\//, "");
  const c = $("#content");
  c.innerHTML = `<div class="card">Chargement…</div>`;
  try {
    if (!h || h === "dashboard") await renderDashboard(c);
    else if (h === "m/finance_view") await renderFinance(c);
    else if (h === "m/mes_andon_view") await renderAndon(c);
    else if (h === "m/mes_oee_view") await renderOEE(c);
    else if (h === "m/i5_carbon_view") await renderCarbon(c);
    else if (h === "m/i5_skills_view") await renderSkills(c);
    else if (h.startsWith("m/")) await renderModel(c, h.slice(2));
    else c.innerHTML = `<div class="card">Vue inconnue</div>`;
  } catch (e) { c.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p></div>`; }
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
  $("#dash-backup").onclick = async () => {
    try { const r = await api("/admin/backup", { method: "POST" }); toast("Sauvegarde : " + r.path, "ok"); }
    catch (e) { toast(e.message, "err"); }
  };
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
  const q = c._q || "";
  const data = await api(`/${model}?q=${encodeURIComponent(q)}`);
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
    </table></div>`;

  $("#m-export").onclick = () => downloadCsv(model);
  if ($("#m-new")) $("#m-new").onclick = () => formModal(model, null);
  $("#m-search").oninput = debounce((e) => { c._q = e.target.value; route(); }, 400);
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
  $("#modal").classList.remove("hidden");
}
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modal-close").onclick = closeModal;
$("#modal").addEventListener("click", (e) => { if (e.target === $("#modal")) closeModal(); });

async function formModal(model, id) {
  const spec = state.models[model];
  const item = id ? await api(`/${model}/${id}`) : {};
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
    <td><button type="button" class="btn btn-ghost btn-sm" onclick="this.closest('tr').remove()">✕</button></td>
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
      ${s.statut !== "RESOLU" ? `<button class="btn btn-sm btn-primary" onclick="resolveAndon('${esc(s.id)}')">✔ Marquer résolu</button>` : ""}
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
}

window.resolveAndon = async (id) => {
  try { await api(`/andon_signals/${id}`, { method: "PATCH", body: { statut: "RESOLU" } }); toast("Signal résolu", "ok"); route(); }
  catch (e) { toast(e.message, "err"); }
};

async function renderOEE(c) {
  const d = await api("/mes/oee?jours=30");
  const gauge = (a) => {
    const oee = a.oee || 0, w = Math.min(100, oee);
    const color = oee >= 85 ? "var(--i-ok)" : (oee >= 65 ? "#eab308" : (oee >= 45 ? "#f59e0b" : "var(--i-danger)"));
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
      <div class="kpi ${d.oee_moyen >= 65 ? "ok" : (d.oee_moyen !== null ? "warn" : "")}"><div class="kpi-label">OEE moyen tous ateliers</div>
        <div class="kpi-value">${d.oee_moyen === null ? "n/d" : d.oee_moyen + " %"}</div><div class="kpi-hint">calcul automatique Dispo × Perf × Qual</div></div>
      <div class="kpi"><div class="kpi-label">Cible « world-class »</div><div class="kpi-value">85 %</div><div class="kpi-hint">convention industrielle usuelle</div></div>
    </div>
    <div class="dash-grid">
      <div class="card full"><h3>🏭 OEE par atelier (barre verticale blanche = cible 85 %)</h3>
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
  if (e.key === "Escape") { $("#palette").classList.add("hidden"); closeModal(); }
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
  const entries = [["dashboard", "Command Center", "⚡", "Vue"]];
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
      ${kpis ? `<div class="card full"><h3>🎯 Tableau de bord de gestion ${kpis.annee} — indicateurs & formules (traçabilité ISO)</h3>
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
      <div class="card"><h3>💧 Cash-flow prévisionnel 12 mois (CA +2 %/mois)</h3>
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

---

# PARTIE 2 — DOCUMENTATION

## 2.1 · `README.md`

*Présentation générale et guide de démarrage.*

````markdown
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
````

## 2.2 · `CHANGELOG.md`

*Historique versionné (7.0 → 9.1.0).*

````markdown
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
````

## 2.3 · `SECURITY.md`

*Modèle de menace STRIDE + NIST CSF 2.0 + runbook.*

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

## 2.4 · `docs/ISO_9001_MAPPING.md`

*Correspondance ISO 9001:2026 ↔ logiciel.*

````markdown
# Mapping ISO 9001:2026 — ISSINDUST-SPI v8.0 « SENTINEL »

**Référence factuelle** : ISO 9001:2026, 6ᵉ édition, publiée le **16 septembre 2026**, remplace ISO 9001:2015,
période de transition jusqu'au **30 septembre 2029** (source : iso.org — vérifiée lors de la conception de v7).
**Statut** : correspondances documentées entre les exigences de la norme et les fonctions du logiciel —
ce document n'est **pas** une certification ni une attestation d'audit.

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

## 2.5 · `docs/LEAN_INDUSTRIE5.md`

*Lean Manufacturing & Industrie 5.0.*

````markdown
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
````

## 2.6 · `docs/GUIDE_UTILISATEUR.md`

*Guide d'utilisation quotidienne.*

````markdown
# Guide de démarrage — ISSINDUST-SPI v7.0 NEXUS

## 1. Installer et lancer

```bash
source ~/mon_environnement/bin/activate
cd ~/issindust-spi-v7
pip install -r requirements.txt
python run_issindust_spi.py
```

Le terminal affiche `ISSINDUST-SPI v7.0 'NEXUS' → http://127.0.0.1:8787` et le navigateur s'ouvre automatiquement.

## 2. Première session (ordre obligatoire)

1. Connexion : `admin` / `admin`.
2. Bouton **Mot de passe** (barre latérale) → changer immédiatement.
3. Administration → Paramètres → compléter NIF, NIS, NRC, AI, RIB, téléphone, email.
4. Administration → Utilisateurs → créer les comptes réels (DIRECTION, ACHATS, COMMERCIAL, MAGASINIER, PRODUCTION) avec mots de passe ≥ 8 caractères.
5. Définir les habilitations par module pour chaque utilisateur.

## 3. Routine quotidienne recommandée

| Moment | Action |
|---|---|
| Début de journée | Command Center : stocks critiques, risques ≥ 15, créances |
| Réception matière | Stocks → Mouvement **ENTRÉE** (stock mis à jour automatiquement) |
| Devis client | Ventes → Devis → lignes → statut ENVOYÉ ; à l'acceptation → Commande |
| Facturation | Ventes → Facture (liée à la commande) → lignes → statut **ÉMISE** (écritures comptables automatiques) |
| Encaissement | Enregistrer le montant payé sur la facture |
| Production | Formats/Lots → Plan de coupe (**Optimiseur** intégré) → OF → CQ |
| Achats équipements | Devis multiples → « Comparer tous les devis » (score /100) → décision |
| Fin de journée | Command Center → 💾 Sauvegarde DB |

## 4. Raccourcis

- **Ctrl+K** : palette de commandes (aller à n'importe quel module/action)
- **◐ Thème** : clair/sombre (mémorisé)
- **⬇ CSV** sur chaque module : export compatible tableur/comptabilité

## 5. Aide-mémoire des moteurs

| Outil | Où | Ce qu'il fait |
|---|---|---|
| Cutting Optimizer | Plans de coupe | Rendement matière, chutes, nb feuilles, coût matière, prix recommandé (objectif ≥ 85 %) |
| Score devis /100 | Devis équipements | Pondération 25 prix / 20 qualité / 18 efficacité / 15 SAV / 10 délai / 7 garantie / 5 énergie ; ≥ 75 = RECOMMANDÉ |
| BATNA | Offres fournisseurs | Score /5 pondéré 9 critères ; ≥ 4,2 = RETENIR |
| Monte Carlo | Finance | P10 / P50 / P90 du résultat net (volatilité 20 %, garde-fou anti-incohérence) |
| ABC | Articles | Classe A = 80 % valeur cumulée, B = 95 %, C = reste |
| GHOST | Risques | Score = Probabilité × Impact (1–25) |
````

---

# PARTIE 3 — ANNEXES

## 3.1 · Logo officiel `app/static/logo_issindust.png` (base64)

Décodage : `base64 -d logo.b64 > app/static/logo_issindust.png`

````text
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
````

## 3.2 · Reconstruction complète depuis ce document

````bash
git clone https://github.com/lamineissad3-star/issindust_spi-v7.git
cd issindust_spi-v7
python3 -m venv ~/mon_environnement && source ~/mon_environnement/bin/activate
pip install -r requirements.txt
python run_issindust_spi.py        # http://127.0.0.1:8787 — admin/admin (changement obligatoire)
````

## 3.3 · Preuves de qualité (campagne de tests, décembre 2026)

| Campagne | Vérifications | Résultat |
|---|---|---|
| Tests limites / stress (calculs, CRUD, sécurité, intégration, performance) | 88 | **88/88 PASS** |
| Non-régression v7+v8+v9 (auth, seeds, cycle commercial, moteurs, MES, i5, admin) | 64 | **64/64 PASS** |
| **Total** | **152** | **152/152 PASS** |

18 défauts trouvés par la campagne de stress ont été corrigés en v9.1.0 (détail exhaustif : `CHANGELOG.md` § 9.1.0).

---

*Document généré automatiquement — ISSINDUST, Béjaïa, Algérie.*