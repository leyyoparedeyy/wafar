from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import closing

from fastapi import HTTPException, Request, status

from .config import STAFF_COOKIE_NAME, SUPERVISOR_COOKIE_NAME


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 600000)
    return f"pbkdf2_sha256$600000${salt.hex()}${digest.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, digest = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", pin.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        )
        return hmac.compare_digest(actual, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def create_session_token() -> str:
    return secrets.token_urlsafe(32)


def session_is_valid(
    token: str | None, staff_token: str | None, database_path: str
) -> bool:
    if not token or len(token) > 256 or not staff_token or len(staff_token) > 256:
        return False
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    staff_token_hash = hashlib.sha256(staff_token.encode()).hexdigest()
    with closing(sqlite3.connect(database_path)) as db:
        row = db.execute(
            """
            SELECT 1 FROM supervisor_sessions
            WHERE token_hash = ? AND staff_token_hash = ? AND expires_at > ?
            """,
            (token_hash, staff_token_hash, int(time.time())),
        ).fetchone()
    return row is not None


def require_staff(request: Request) -> None:
    token = request.cookies.get(STAFF_COOKIE_NAME)
    if not token or len(token) > 256:
        raise HTTPException(status_code=401, detail="Staff sign-in required")
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with closing(sqlite3.connect(request.app.state.database_path)) as db:
        row = db.execute(
            "SELECT 1 FROM staff_sessions WHERE token_hash=? AND expires_at>?",
            (token_hash, int(time.time())),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Staff sign-in required")


def require_supervisor(request: Request) -> None:
    require_staff(request)
    if not session_is_valid(
        request.cookies.get(SUPERVISOR_COOKIE_NAME),
        request.cookies.get(STAFF_COOKIE_NAME),
        str(request.app.state.database_path),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Supervisor unlock required",
        )
