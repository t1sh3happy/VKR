import pytest
from app.core.security import (
    hash_password, verify_password,
    create_access_token, decode_access_token,
    anonymise_user_id,
)

def test_password_hash_and_verify():
    pwd = "SecretPass123"
    hashed = hash_password(pwd)
    assert hashed != pwd
    assert verify_password(pwd, hashed)

def test_wrong_password_fails():
    assert not verify_password("wrong", hash_password("correct"))

def test_jwt_encode_decode():
    token = create_access_token({"sub": "12345"})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "12345"

def test_invalid_jwt_returns_none():
    assert decode_access_token("not.a.token") is None

def test_anonymise_deterministic():
    assert anonymise_user_id(42, 1) == anonymise_user_id(42, 1)

def test_anonymise_different_sessions():
    assert anonymise_user_id(42, 1) != anonymise_user_id(42, 2)

def test_anonymise_different_users():
    assert anonymise_user_id(1, 10) != anonymise_user_id(2, 10)

def test_anonymise_returns_hex64():
    h = anonymise_user_id(999, 999)
    assert len(h) == 64
    assert all(c in "0123456789abcdef" for c in h)
