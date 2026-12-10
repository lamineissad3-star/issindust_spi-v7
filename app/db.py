# -*- coding: utf-8 -*-
"""Couche données v7 : schéma généré depuis le registre des modèles, seeds, audit."""
from __future__ import annotations

import atexit
import hashlib
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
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
        # v10.1 : profondeur de transaction — 0 = chaque execute()/log() commit
        # individuellement (comportement historique) ; > 0 = écritures groupées
        # dans une transaction explicite ouverte par transaction().
        self._txn_depth = 0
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
            # v9.5.0 — lignes non tarifées des documents de mouvement (pattern gestion_achats :
            # quantités BL/reçues/acceptées/refusées ; SupplyChainX : livraison).
            """CREATE TABLE IF NOT EXISTS bon_reception_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT, bon_reception_id TEXT NOT NULL,
                article_id TEXT, designation TEXT,
                quantite_commandee REAL DEFAULT 0, quantite_recue REAL DEFAULT 0,
                quantite_acceptee REAL DEFAULT 0, quantite_refusee REAL DEFAULT 0,
                motif_ecart TEXT)""",
            """CREATE TABLE IF NOT EXISTS bon_livraison_lines (
                id INTEGER PRIMARY KEY AUTOINCREMENT, bon_livraison_id TEXT NOT NULL,
                article_id TEXT, designation TEXT,
                quantite_commandee REAL DEFAULT 0, quantite_livree REAL DEFAULT 0,
                motif_ecart TEXT)""",
            "CREATE TABLE IF NOT EXISTS facture_proforma_lines (id INTEGER PRIMARY KEY AUTOINCREMENT, proforma_id TEXT NOT NULL, designation TEXT, quantite REAL DEFAULT 1, prix_unitaire REAL DEFAULT 0, remise_pct REAL DEFAULT 0, tva_taux REAL DEFAULT 0.19, total_ht REAL DEFAULT 0)",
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
        # v10.0 PONT : index de performance sur les colonnes chaudes (requêtes fréquentes :
        # mouvements, audit chaîné, journal, sessions, télémétrie, timeline machines).
        for idx in (
            "CREATE INDEX IF NOT EXISTS idx_mvt_article ON mouvements_stock(article_id)",
            "CREATE INDEX IF NOT EXISTS idx_mvt_created ON mouvements_stock(created_at)",
            "CREATE INDEX IF NOT EXISTS idx_mvt_reference ON mouvements_stock(reference)",
            "CREATE INDEX IF NOT EXISTS idx_logs_ts ON logs(ts)",
            "CREATE INDEX IF NOT EXISTS idx_logs_entity ON logs(entity, entity_id)",
            "CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)",
            "CREATE INDEX IF NOT EXISTS idx_journal_ref ON journal_entries(ref_type, ref_id)",
            "CREATE INDEX IF NOT EXISTS idx_factures_statut ON factures(statut)",
            "CREATE INDEX IF NOT EXISTS idx_andon_statut ON andon_signals(statut)",
            "CREATE INDEX IF NOT EXISTS idx_oee_atelier_date ON oee_logs(atelier, date_releve)",
            "CREATE INDEX IF NOT EXISTS idx_telemetry_equip_ts ON telemetry_readings(equipement_id, horodatage)",
            "CREATE INDEX IF NOT EXISTS idx_telemetry_metric ON telemetry_readings(metric, horodatage)",
            "CREATE INDEX IF NOT EXISTS idx_mstat_equip ON machine_statuses(equipement_id)",
            "CREATE INDEX IF NOT EXISTS idx_seuils_equip ON telemetry_thresholds(equipement_id, metric)",
        ):
            self.conn.execute(idx)
        self._migrate()
        self.conn.commit()
        # v10.1 : unicité des références de mouvements de stock — garantit l'idempotence
        # des écritures BR/BL (une référence "BL:{bon}:{ligne}" ne peut exister deux fois).
        # Une base historique contenant des doublons refuserait l'index : non bloquant.
        try:
            self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_mvt_reference_unique "
                              "ON mouvements_stock(reference) WHERE reference IS NOT NULL AND reference != ''")
            self.conn.commit()
        except sqlite3.OperationalError:
            logging.warning("Index unique mouvements_stock.reference non créé (doublons historiques ?)")
        self.conn.execute("PRAGMA optimize")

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
        # v10.0 PONT : nouvel indicateur de maintenance prévisionnelle sur les équipements existants.
        eq_cols = {r["name"] for r in self.rows("PRAGMA table_info(equipements)")}
        if eq_cols and "heures_entre_maintenance" not in eq_cols:
            self.conn.execute("ALTER TABLE equipements ADD COLUMN heures_entre_maintenance REAL DEFAULT 0")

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
            # v10.1 : à l'intérieur d'une transaction explicite, on ne commit PAS
            # — l'appelant décide (tout-ou-rien pour les effets métier multi-étapes).
            if self._txn_depth == 0:
                self.conn.commit()

    @contextmanager
    def transaction(self):
        """v10.1 : transaction atomique. Tout ce qui est écrit via execute()/log()
        dans le bloc est validé ensemble, ou annulé ensemble en cas d'exception.
        Ré-entrante (savepoints implicites via compteur de profondeur) ; le verrou
        applicatif est conservé pendant tout le bloc pour empêcher tout écrivain
        concurrent d'intercaler ses propres écritures."""
        with self.lock:
            if self._txn_depth == 0:
                self.conn.execute("BEGIN IMMEDIATE")
            self._txn_depth += 1
            try:
                yield self
            except BaseException:
                self._txn_depth -= 1
                if self._txn_depth == 0:
                    self.conn.rollback()
                raise
            else:
                self._txn_depth -= 1
                if self._txn_depth == 0:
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
            # v10.1 : commit différé dans une transaction explicite (cf. execute()).
            if self._txn_depth == 0:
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
