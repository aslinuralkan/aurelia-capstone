"""Password hashing and signed bearer tokens, using only the standard library."""

import base64
import hashlib
import hmac
import os
import time

_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${_b64e(salt)}${_b64e(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    candidate = hashlib.scrypt(password.encode(), salt=_b64d(salt), **_SCRYPT)
    return hmac.compare_digest(candidate, _b64d(digest))


def create_token(user_id: int, secret: str, ttl_seconds: int) -> str:
    payload = f"{user_id}.{int(time.time()) + ttl_seconds}".encode()
    sig = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    return f"{_b64e(payload)}.{_b64e(sig)}"


def read_token(token: str, secret: str) -> int | None:
    try:
        payload_b64, sig_b64 = token.split(".")
        payload = _b64d(payload_b64)
        expected = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _b64d(sig_b64)):
            return None
        user_id, expires = payload.decode().split(".")
        if int(expires) < time.time():
            return None
        return int(user_id)
    except (ValueError, UnicodeDecodeError):
        return None
