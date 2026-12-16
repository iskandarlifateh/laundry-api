import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.database import get_db

TOKEN_LIFETIME = timedelta(hours=24)
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 600_000
    ).hex()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now() + TOKEN_LIFETIME
    conn.execute(
        "INSERT INTO tokens (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (hash_token(token), user_id, expires.isoformat(timespec="seconds")),
    )
    return token


def current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    conn: sqlite3.Connection = Depends(get_db),
) -> int:
    if credentials is not None:
        row = conn.execute(
            "SELECT user_id FROM tokens WHERE token_hash = ? AND expires_at > ?",
            (hash_token(credentials.credentials),
             datetime.now().isoformat(timespec="seconds")),
        ).fetchone()
        if row is not None:
            return row["user_id"]
    raise HTTPException(401, "Missing, invalid or expired token",
                        headers={"WWW-Authenticate": "Bearer"})
