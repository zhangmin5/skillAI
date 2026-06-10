"""Tests for src.core.crypto — Fernet symmetric encryption."""

import pytest
from cryptography.fernet import InvalidToken

from src.core import crypto


@pytest.fixture(autouse=True)
def _reset_fernet_singleton():
    """Reset the module-level _fernet_instance between tests."""
    crypto._fernet_instance = None
    yield
    crypto._fernet_instance = None


# ── tests ─────────────────────────────────────────────────────


def test_encrypt_decrypt_roundtrip():
    plain = "my-secret-api-key"
    encrypted = crypto.encrypt_value(plain)
    assert isinstance(encrypted, str)
    assert encrypted != plain
    decrypted = crypto.decrypt_value(encrypted)
    assert decrypted == plain


def test_encrypt_produces_different_tokens():
    plain = "same-value"
    token_a = crypto.encrypt_value(plain)
    token_b = crypto.encrypt_value(plain)
    # Fernet includes a timestamp so two encryptions of the same value
    # produce different tokens.
    assert token_a != token_b


def test_decrypt_invalid_token_raises():
    with pytest.raises(InvalidToken):
        crypto.decrypt_value("not-a-valid-fernet-token")


def test_get_fernet_lazy_singleton():
    f1 = crypto._get_fernet()
    f2 = crypto._get_fernet()
    assert f1 is f2


def test_encrypt_empty_string():
    encrypted = crypto.encrypt_value("")
    assert crypto.decrypt_value(encrypted) == ""


def test_encrypt_unicode():
    plain = "密钥🔑key"
    encrypted = crypto.encrypt_value(plain)
    assert crypto.decrypt_value(encrypted) == plain
