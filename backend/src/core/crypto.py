"""Fernet symmetric encryption for sensitive values (e.g. API keys)."""

import base64
import hashlib

from cryptography.fernet import Fernet

_fernet_instance: Fernet | None = None


def _get_fernet() -> Fernet:
    """Return a lazily-initialised module-level Fernet singleton."""
    global _fernet_instance
    if _fernet_instance is not None:
        return _fernet_instance

    from src.config import get_settings

    settings = get_settings()
    encryption_key = settings.encryption_key

    if encryption_key:
        # If the user supplied a full Fernet key (url-safe base64, 32 bytes), use it directly.
        # Otherwise derive one from the provided value via SHA-256.
        try:
            key_bytes = base64.urlsafe_b64decode(encryption_key)
            if len(key_bytes) == 32:
                fernet_key = encryption_key.encode() if isinstance(encryption_key, str) else encryption_key
            else:
                fernet_key = base64.urlsafe_b64encode(
                    hashlib.sha256(encryption_key.encode()).digest()
                )
        except Exception:
            fernet_key = base64.urlsafe_b64encode(
                hashlib.sha256(encryption_key.encode()).digest()
            )
    else:
        # Derive from SECRET_KEY
        secret = settings.secret_key.encode()
        fernet_key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())

    if isinstance(fernet_key, str):
        fernet_key = fernet_key.encode()

    _fernet_instance = Fernet(fernet_key)
    return _fernet_instance


def encrypt_value(plain: str) -> str:
    """Encrypt a plaintext string and return the Fernet token as a string."""
    f = _get_fernet()
    return f.encrypt(plain.encode()).decode()


def decrypt_value(encrypted: str) -> str:
    """Decrypt a Fernet token string and return the plaintext."""
    f = _get_fernet()
    return f.decrypt(encrypted.encode()).decode()
