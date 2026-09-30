import pytest
from core.crypto import DecryptionError, EncryptionKeyMissingError, Encryptor


def test_round_trip(fernet_key: str) -> None:
    enc = Encryptor(fernet_key)
    token = enc.encrypt('{"refresh_token": "abc", "unicode": "héllo"}')
    assert token != '{"refresh_token": "abc", "unicode": "héllo"}'
    assert enc.decrypt(token) == '{"refresh_token": "abc", "unicode": "héllo"}'


def test_missing_key_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENCRYPTION_KEY", raising=False)
    with pytest.raises(EncryptionKeyMissingError, match="ENCRYPTION_KEY is not set"):
        Encryptor.from_env()


def test_blank_key_treated_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", "   ")
    with pytest.raises(EncryptionKeyMissingError):
        Encryptor.from_env()


def test_from_env_uses_key(monkeypatch: pytest.MonkeyPatch, fernet_key: str) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", fernet_key)
    enc = Encryptor.from_env()
    assert enc.decrypt(enc.encrypt("x")) == "x"


def test_invalid_key_rejected() -> None:
    with pytest.raises(ValueError, match="not a valid Fernet key"):
        Encryptor("not-a-key")


def test_wrong_key_cannot_decrypt(fernet_key: str) -> None:
    from cryptography.fernet import Fernet

    token = Encryptor(fernet_key).encrypt("secret")
    other = Encryptor(Fernet.generate_key())
    with pytest.raises(DecryptionError):
        other.decrypt(token)


def test_tampered_token_rejected(fernet_key: str) -> None:
    enc = Encryptor(fernet_key)
    token = enc.encrypt("secret")
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    with pytest.raises(DecryptionError):
        enc.decrypt(tampered)
