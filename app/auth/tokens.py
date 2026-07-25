"""Small signed-token helpers for authenticated API routes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import json
import os
import secrets
from uuid import UUID


ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY", "change-this-development-secret-at-least-32-bytes"
)


class TokenError(ValueError):
    """Raised when a bearer token cannot be decoded or trusted."""


@dataclass(frozen=True)
class AccessClaims:
    """Verified access-token claims used by request dependencies."""

    user_id: UUID
    username: str


def get_expire_minutes() -> int:
    """Return the configured access-token lifetime in minutes."""

    return ACCESS_TOKEN_EXPIRE_MINUTES


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def _sign(unsigned_token: str) -> str:
    digest = hmac.new(
        JWT_SECRET_KEY.encode("utf-8"),
        unsigned_token.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _b64encode(digest)


def create_access_token(username: str, user_id: UUID) -> str:
    """Create a compact HMAC-signed bearer token for one user."""

    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "username": username,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=get_expire_minutes())).timestamp()),
        "jti": secrets.token_hex(16),
    }
    header = {"alg": "HS256", "typ": "JWT"}
    unsigned = ".".join(
        [
            _b64encode(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
        ]
    )
    return f"{unsigned}.{_sign(unsigned)}"


def decode_access_token(token: str) -> AccessClaims:
    """Verify an access token and return the authenticated subject."""

    try:
        header_part, payload_part, signature = token.split(".")
    except ValueError as exc:
        raise TokenError("Malformed token") from exc

    unsigned = f"{header_part}.{payload_part}"
    expected_signature = _sign(unsigned)
    if not hmac.compare_digest(signature, expected_signature):
        raise TokenError("Invalid token signature")

    try:
        payload = json.loads(_b64decode(payload_part))
        user_id = UUID(payload["sub"])
        username = str(payload["username"])
        token_type = payload["type"]
        expires_at = int(payload["exp"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise TokenError("Invalid token payload") from exc

    if token_type != "access":
        raise TokenError("Invalid token type")
    if expires_at <= int(datetime.now(timezone.utc).timestamp()):
        raise TokenError("Token has expired")

    return AccessClaims(user_id=user_id, username=username)
