"""Local account management: scrypt-hashed passwords and simple roles.

Uses only the standard library. Accounts live in the same local SQLite file
as the analysis history. Roles: ``user`` (candidate), ``recruiter``, ``admin``.
"""
import hashlib
import hmac
import os
import re
import sqlite3
from datetime import datetime

from . import database

ROLES = ("user", "recruiter", "admin")
MIN_PASSWORD_LENGTH = 8
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}


class AuthError(Exception):
    """Raised for invalid registration input or database failures."""


def _hash_password(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT).hex()


def register_user(username, password, role="user"):
    """Create an account and return ``{"id", "username", "role"}``."""
    username = (username or "").strip()
    if not _USERNAME_RE.match(username):
        raise AuthError("Username must be 3-32 characters: letters, numbers, '.', '_' or '-'.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if role not in ROLES:
        raise AuthError(f"Role must be one of: {', '.join(ROLES)}.")
    salt = os.urandom(16)
    conn = None
    try:
        conn = database.connect()
        cur = conn.execute(
            "INSERT INTO users(username,password_hash,salt,role,created_at) VALUES(?,?,?,?,?)",
            (username, _hash_password(password, salt), salt.hex(), role,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        return {"id": cur.lastrowid, "username": username, "role": role}
    except sqlite3.IntegrityError as e:
        raise AuthError("That username is already taken.") from e
    except (sqlite3.Error, database.DatabaseError) as e:
        raise AuthError(f"Could not create the account: {e}") from e
    finally:
        if conn is not None:
            conn.close()


def authenticate(username, password):
    """Return the user dict on success, otherwise ``None`` (no hints given)."""
    conn = None
    try:
        conn = database.connect()
        row = conn.execute(
            "SELECT id,username,password_hash,salt,role FROM users WHERE username = ?",
            ((username or "").strip(),),
        ).fetchone()
    except (sqlite3.Error, database.DatabaseError) as e:
        raise AuthError(f"Could not check the account: {e}") from e
    finally:
        if conn is not None:
            conn.close()
    if row is None:
        return None
    candidate = _hash_password(password or "", bytes.fromhex(row[3]))
    if hmac.compare_digest(candidate, row[2]):
        return {"id": row[0], "username": row[1], "role": row[4]}
    return None
