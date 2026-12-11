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
    VERSION = "10.2.0"
    CODENAME = "HABILITATION"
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

    ROLES = ["ADMIN", "DIRECTION", "ACHATS", "COMMERCIAL", "MAGASINIER", "PRODUCTION", "MAINTENANCE", "MQHSE"]

    SESSION_TTL_HOURS = 12
    PBKDF2_ITERATIONS = 260_000

    # --- Sécurité v8 « SENTINEL » (durcissement) ---
    MIN_PASSWORD_LENGTH = 8
    LOGIN_MAX_FAILURES = 5          # verrouillage après N échecs
    LOGIN_LOCKOUT_MINUTES = 15      # durée de verrouillage du compte
    LOGIN_WINDOW_MINUTES = 15       # fenêtre glissante de comptage des échecs
