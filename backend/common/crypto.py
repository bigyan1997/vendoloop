"""Encrypting secrets we store (two-factor secrets now; Xero/OptimoRoute keys later).

Uses Fernet (AES-128-CBC + HMAC-SHA256) from the `cryptography` library. Keys come from
FIELD_ENCRYPTION_KEY: one or more comma-separated keys, newest first. Encrypting uses the
first; decrypting tries each, so keys can be rotated without losing old data.

Make a key with:
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings


@lru_cache(maxsize=1)
def _fernet(keys: str) -> MultiFernet:
    return MultiFernet([Fernet(key.strip().encode()) for key in keys.split(",") if key.strip()])


def encrypt(value: str) -> str:
    return _fernet(settings.FIELD_ENCRYPTION_KEY).encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet(settings.FIELD_ENCRYPTION_KEY).decrypt(value.encode()).decode()
    except InvalidToken as error:
        raise ValueError(
            "Could not decrypt a stored secret (wrong FIELD_ENCRYPTION_KEY?)"
        ) from error
