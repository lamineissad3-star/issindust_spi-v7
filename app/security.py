# -*- coding: utf-8 -*-
"""Sécurité : PBKDF2-HMAC-SHA256, sessions, contrôle d'accès."""
from __future__ import annotations

import hashlib
import secrets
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
