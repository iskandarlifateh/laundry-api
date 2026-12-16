import secrets
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_db
from app.schemas import Credentials, TokenOut
from app.security import create_token, hash_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register(data: Credentials, conn: sqlite3.Connection = Depends(get_db)) -> dict[str, str]:
    salt = secrets.token_hex(16)
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, salt) VALUES (?, ?, ?)",
            (data.username, hash_password(data.password, salt), salt),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Username already taken")
    return {"message": "registered"}


@router.post("/login", response_model=TokenOut)
def login(data: Credentials, conn: sqlite3.Connection = Depends(get_db)) -> TokenOut:
    user = conn.execute(
        "SELECT id, password_hash, salt FROM users WHERE username = ?",
        (data.username,),
    ).fetchone()
    if user is None or not secrets.compare_digest(
        user["password_hash"], hash_password(data.password, user["salt"])
    ):
        raise HTTPException(401, "Wrong username or password")
    return TokenOut(access_token=create_token(conn, user["id"]))
