"""Hashing and encryption helpers (F-03). No database needed."""

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app.security import (
    decrypt_secret,
    encrypt_secret,
    hash_password,
    hash_token,
    new_mcp_token,
    verify_password,
)


def test_password_hash_is_one_way_and_salted():
    first = hash_password("correct horse")
    second = hash_password("correct horse")
    assert "correct horse" not in first
    assert first.startswith("$argon2")
    assert first != second  # a new random salt every time


def test_verify_password():
    stored = hash_password("correct horse")
    assert verify_password(stored, "correct horse")
    assert not verify_password(stored, "wrong horse")
    assert not verify_password("not-a-hash", "correct horse")


def test_secret_round_trip():
    key = Fernet.generate_key().decode()
    token = encrypt_secret("hermes-key-123", key)
    assert "hermes-key-123" not in token
    assert decrypt_secret(token, key) == "hermes-key-123"


def test_secret_needs_the_right_key():
    token = encrypt_secret("hermes-key-123", Fernet.generate_key().decode())
    with pytest.raises(InvalidToken):
        decrypt_secret(token, Fernet.generate_key().decode())


def test_mcp_token_hash():
    token = new_mcp_token()
    assert len(token) >= 40
    assert hash_token(token) == hash_token(token)
    assert len(hash_token(token)) == 64 and token not in hash_token(token)
    assert new_mcp_token() != token
