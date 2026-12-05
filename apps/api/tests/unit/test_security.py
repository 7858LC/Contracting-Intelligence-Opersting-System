"""Tests for security utilities."""

import os

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost/test")
os.environ.setdefault("JWT_SECRET", "test_secret_minimum_32_characters_long")
os.environ.setdefault("ENCRYPTION_KEY", "0" * 64)
os.environ.setdefault("ANTHROPIC_API_KEY", "test_key")

from cios.core.security import (
    TenantEncryption,
    create_access_token,
    decode_token,
    generate_api_key,
    hash_password,
    verify_api_key,
    verify_password,
)


def test_password_round_trip():
    plain = "SecurePassword123!"
    hashed = hash_password(plain)
    assert hashed != plain
    assert verify_password(plain, hashed)
    assert not verify_password("WrongPassword", hashed)


def test_jwt_round_trip():
    payload = {
        "sub": "user-123",
        "tenant_id": "tenant-456",
        "email": "test@example.com",
        "role": "admin",
        "plan": "pro",
    }
    token = create_access_token(payload)
    decoded = decode_token(token)
    assert decoded["sub"] == "user-123"
    assert decoded["tenant_id"] == "tenant-456"
    assert decoded["type"] == "access"


def test_jwt_invalid_token_raises():
    with pytest.raises(ValueError):
        decode_token("not.a.valid.token")


# ── Token-forgery guarantees ─────────────────────────────────────────────────
# Pinned when python-jose (unpatched HMAC key-confusion advisory
# PYSEC-2026-4298) was replaced with PyJWT: decode_token must accept only
# tokens signed with our secret under the single configured algorithm.


def _forge(claims: dict, key: str, algorithm: str) -> str:
    import jwt

    return jwt.encode(claims, key, algorithm=algorithm)


def _claims(**extra) -> dict:
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    return {
        "sub": "user-123",
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    } | extra


def test_jwt_rejects_token_signed_with_another_secret():
    with pytest.raises(ValueError):
        decode_token(_forge(_claims(), "x" * 40, "HS256"))


def test_jwt_rejects_other_algorithm_even_with_our_secret():
    from cios.config import settings

    with pytest.raises(ValueError):
        decode_token(_forge(_claims(), settings.jwt_secret, "HS512"))


def test_jwt_rejects_unsigned_none_algorithm():
    import base64
    import json

    def b64(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    unsigned = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': 'user-123', 'type': 'access'})}."
    with pytest.raises(ValueError):
        decode_token(unsigned)


def test_jwt_rejects_tampered_payload():
    token = create_access_token({"sub": "user-123", "role": "member"})
    header, _payload, signature = token.split(".")
    forged_payload = _forge(_claims(role="owner"), "irrelevant" * 4, "HS256").split(".")[1]
    with pytest.raises(ValueError):
        decode_token(f"{header}.{forged_payload}.{signature}")


def test_jwt_rejects_expired_token():
    from datetime import UTC, datetime, timedelta

    from cios.config import settings

    past = datetime.now(UTC) - timedelta(hours=1)
    expired = _forge(_claims(iat=past - timedelta(hours=1), exp=past), settings.jwt_secret, "HS256")
    with pytest.raises(ValueError):
        decode_token(expired)


def test_api_key_generation_and_verification():
    plaintext, hashed = generate_api_key("cios")
    assert plaintext.startswith("cios_")
    assert len(hashed) == 64
    assert verify_api_key(plaintext, hashed)
    assert not verify_api_key("wrong_key", hashed)


def test_tenant_encryption_round_trip():
    enc = TenantEncryption("tenant-123")
    original = "Sensitive procurement data"
    encrypted = enc.encrypt(original)
    assert encrypted != original
    decrypted = enc.decrypt(encrypted)
    assert decrypted == original


def test_different_tenants_different_keys():
    enc1 = TenantEncryption("tenant-001")
    enc2 = TenantEncryption("tenant-002")
    data = "secret data"
    encrypted = enc1.encrypt(data)
    with pytest.raises(Exception):
        enc2.decrypt(encrypted)
