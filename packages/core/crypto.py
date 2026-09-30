"""Encryption at rest for integration credentials (plan section 6).

Uses Fernet (AES-128-CBC + HMAC) keyed from the ENCRYPTION_KEY environment variable.
Generate a key with:

    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""

from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken

ENV_VAR = "ENCRYPTION_KEY"


class EncryptionKeyMissingError(RuntimeError):
    def __init__(self) -> None:
        super().__init__(
            f"{ENV_VAR} is not set. Generate one with "
            '`python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"` and put it in .env'
        )


class DecryptionError(ValueError):
    pass


class Encryptor:
    def __init__(self, key: str | bytes) -> None:
        try:
            self._fernet = Fernet(key)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{ENV_VAR} is not a valid Fernet key") from exc

    @classmethod
    def from_env(cls) -> Encryptor:
        key = os.environ.get(ENV_VAR, "").strip()
        if not key:
            raise EncryptionKeyMissingError()
        return cls(key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError) as exc:
            raise DecryptionError(
                "ciphertext is invalid or was encrypted with another key"
            ) from exc
