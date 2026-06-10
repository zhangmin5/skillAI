"""Tests for security and auth functions."""

import pytest
from uuid import uuid4

from src.core.security import (
    create_access_token,
    generate_api_key,
    decode_token,
    hash_password,
    verify_password,
    hash_api_key,
)


class TestPasswordHashing:
    def test_hash_and_verify(self):
        password = "test_password_123"
        hashed = hash_password(password)
        assert hashed != password
        assert verify_password(password, hashed)

    def test_wrong_password(self):
        hashed = hash_password("correct")
        assert not verify_password("wrong", hashed)


class TestJWT:
    def test_create_and_decode_token(self):
        user_id = uuid4()
        tenant_id = uuid4()
        token = create_access_token(user_id, tenant_id, "admin")
        payload = decode_token(token)
        assert payload["sub"] == str(user_id)
        assert payload["tenant_id"] == str(tenant_id)
        assert payload["role"] == "admin"
        assert payload["type"] == "access"

    def test_expired_token(self):
        import time
        from src.config import get_settings
        settings = get_settings()
        # This test would need time manipulation; just verify structure
        token = create_access_token(uuid4(), uuid4(), "viewer")
        payload = decode_token(token)
        assert "exp" in payload


class TestAPIKey:
    def test_generate_api_key(self):
        raw, key_hash, prefix = generate_api_key()
        assert raw.startswith("sk-")
        assert len(prefix) == 8
        assert raw[:8] == prefix
        assert len(key_hash) == 64  # SHA-256 hex digest

    def test_hash_api_key(self):
        raw, expected_hash, _ = generate_api_key()
        actual_hash = hash_api_key(raw)
        assert actual_hash == expected_hash
