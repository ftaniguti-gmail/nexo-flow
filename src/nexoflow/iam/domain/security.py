"""Pure security helpers for the IAM bounded context."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pydantic import BaseModel

from nexoflow.iam.domain.exceptions import InvalidTokenError
from nexoflow.iam.domain.models import Role

JWT_ALGORITHM: Final[str] = "HS256"
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES: Final[int] = 60
JWT_REQUIRED_CLAIMS: Final[tuple[str, ...]] = ("sub", "org_id", "role", "exp")
API_KEY_PREFIX: Final[str] = "nx_live_"
API_KEY_RANDOM_BYTES: Final[int] = 24

_PASSWORD_HASHER: Final[PasswordHash] = PasswordHash.recommended()


class TokenPayload(BaseModel):
    """Validated identity claims carried by an access token."""

    user_id: UUID
    organization_id: UUID
    role: Role


def hash_password(password: str) -> str:
    """Hash a plaintext password for storage."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    return _PASSWORD_HASHER.verify(plain_password, hashed_password)


def create_access_token(
    payload: TokenPayload,
    *,
    secret_key: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Encode an access token from identity claims."""
    expires_at = _resolve_expiration(expires_delta)
    claims = _build_token_claims(payload, expires_at)
    return str(jwt.encode(claims, secret_key, algorithm=JWT_ALGORITHM))


def decode_access_token(token: str, *, secret_key: str) -> TokenPayload:
    """Decode and validate a signed access token."""
    claims = _decode_token_claims(token, secret_key)
    return _build_token_payload(claims)


def generate_api_key() -> str:
    """Generate a new plaintext organization API key."""
    return f"{API_KEY_PREFIX}{secrets.token_urlsafe(API_KEY_RANDOM_BYTES)}"


def hash_api_key(plain_key: str) -> str:
    """Compute the deterministic SHA-256 hash of an API key."""
    return hashlib.sha256(plain_key.encode("utf-8")).hexdigest()


def _resolve_expiration(expires_delta: timedelta | None) -> datetime:
    if expires_delta is not None:
        return datetime.now(UTC) + expires_delta
    default_delta = timedelta(minutes=DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES)
    return datetime.now(UTC) + default_delta


def _build_token_claims(
    payload: TokenPayload,
    expires_at: datetime,
) -> dict[str, str | datetime]:
    return {
        "sub": str(payload.user_id),
        "org_id": str(payload.organization_id),
        "role": payload.role.value,
        "exp": expires_at,
    }


def _decode_token_claims(token: str, secret_key: str) -> dict[str, Any]:
    try:
        decoded_claims: dict[str, Any] = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": list(JWT_REQUIRED_CLAIMS)},
        )
    except jwt.InvalidTokenError as error:
        raise InvalidTokenError("Invalid or expired access token") from error
    return decoded_claims


def _build_token_payload(claims: dict[str, Any]) -> TokenPayload:
    try:
        return TokenPayload(
            user_id=UUID(str(claims["sub"])),
            organization_id=UUID(str(claims["org_id"])),
            role=Role(str(claims["role"])),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise InvalidTokenError("Access token claims are invalid") from error
