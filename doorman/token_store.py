"""Encrypt/decrypt Canvas refresh tokens at rest."""

from cryptography.fernet import Fernet, InvalidToken

from config import settings


def _fernet() -> Fernet:
    return Fernet(settings.doorman_token_encryption_key.encode())


def encrypt_refresh_token(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_refresh_token(ciphertext: str) -> str:
    if not ciphertext:
        return ciphertext
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as e:
        raise ValueError("Invalid refresh token or wrong encryption key") from e
