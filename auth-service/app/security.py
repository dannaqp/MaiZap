import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import bcrypt
import jwt

ALGORITHM = "HS256"
_DUMMY_HASH = bcrypt.hashpw(b"MaiZapDummyPassword2026*", bcrypt.gensalt(rounds=12)).decode("utf-8")


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def verify_password_constant_time(plain_password: str, password_hash: str | None) -> bool:
    """Ejecuta bcrypt incluso si el usuario no existe para mitigar enumeración por tiempo."""
    target_hash = password_hash if password_hash else _DUMMY_HASH
    matched = verify_password(plain_password, target_hash)
    return bool(password_hash) and matched


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def compute_totp(secret_b32: str, timestamp: float | None = None, step: int = 30) -> str:
    padded = secret_b32.strip().upper()
    rem = len(padded) % 8
    if rem:
        padded += "=" * (8 - rem)
    key = base64.b32decode(padded, casefold=True)
    counter = int((timestamp if timestamp is not None else time.time()) // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def verify_totp(secret_b32: str, code: str, window: int = 1) -> bool:
    clean_code = code.strip()
    if len(clean_code) != 6 or not clean_code.isdigit():
        return False
    now = time.time()
    for offset in range(-window, window + 1):
        expected = compute_totp(secret_b32, timestamp=now + (offset * 30))
        if hmac.compare_digest(expected, clean_code):
            return True
    return False


def create_access_token(
    subject: str,
    role: str,
    secret_key: str,
    ttl_minutes: int = 30,
    extra_claims: Dict[str, Any] | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=ttl_minutes),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str, secret_key: str) -> Dict[str, Any]:
    return jwt.decode(token, secret_key, algorithms=[ALGORITHM])