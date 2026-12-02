"""Password hashing, hermes_key encryption and mcp_token hashing (F-03).

- passwords: argon2, one way, slow on purpose
- hermes_key: Fernet, two way, because the backend must send the key to Hermes
- mcp_token: SHA-256, one way; the token is 32 random bytes, so a fast hash is enough
"""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def encrypt_secret(plain: str, key: str) -> str:
    return Fernet(key.encode()).encrypt(plain.encode()).decode()


def decrypt_secret(token: str, key: str) -> str:
    return Fernet(key.encode()).decrypt(token.encode()).decode()


def new_mcp_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
