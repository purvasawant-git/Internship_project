import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _get_fernet() -> Fernet:
    """
    Build a Fernet instance strictly from SENSITIVE_DATA_KEY.
    Never falls back to JWT_SECRET in production so JWT rotation never breaks DB decryption.
    """
    raw_key = getattr(settings, "SENSITIVE_DATA_KEY", "") or ""
    if not raw_key:
        if settings.DEBUG:
            raw_key = f"dev-only-sensitive-key:{settings.SECRET_KEY}"
        else:
            raise RuntimeError("SENSITIVE_DATA_KEY must be configured for field encryption.")

    # Accept either a valid 44-char base64 Fernet key or derive a 32-byte key via SHA-256
    try:
        decoded = base64.urlsafe_b64decode(raw_key.encode("utf-8"))
        if len(decoded) == 32:
            return Fernet(raw_key.encode("utf-8"))
    except Exception:
        pass

    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_sensitive_field(plaintext: str | None) -> str | None:
    if plaintext is None or plaintext == "":
        return plaintext
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_sensitive_field(ciphertext: str | None) -> str | None:
    if ciphertext is None or ciphertext == "":
        return ciphertext
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt sensitive field: invalid key or corrupted ciphertext.") from exc
