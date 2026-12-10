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
        # v10.1 (audit) : échec ferme — une empreinte sans séparateur PBKDF2 n'est
        # plus acceptée comme mot de passe en clair (comparaison équivalente à un
        # contournement de la politique). Toute empreinte doit être PBKDF2-HMAC-SHA256.
        if "$" not in stored_hash:
            return False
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
