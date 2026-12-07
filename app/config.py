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
    VERSION = "9.0.0"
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
