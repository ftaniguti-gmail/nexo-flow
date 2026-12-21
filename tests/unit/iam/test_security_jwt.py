from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Final
from uuid import uuid4

import jwt
import pytest

from nexoflow.iam.domain.exceptions import InvalidTokenError
from nexoflow.iam.domain.models import Role
from nexoflow.iam.domain.security import (
    TokenPayload,
    create_access_token,
    decode_access_token,
)

TEST_JWT_SECRET: Final[str] = "unit-test-jwt-secret-key"
OTHER_JWT_SECRET: Final[str] = "other-unit-test-jwt-secret-key"
EXPECTED_ACCESS_TOKEN_MINUTES: Final[int] = 60
EXPIRY_TOLERANCE_SECONDS: Final[int] = 60
EXPIRED_TOKEN_DELTA: Final[timedelta] = timedelta(seconds=-1)


def _build_payload(role: Role = Role.BUILDER) -> TokenPayload:
    return TokenPayload(
        user_id=uuid4(),
        organization_id=uuid4(),
        role=role,
    )


def _decode_raw_claims(token: str) -> dict[str, Any]:
    algorithm = jwt.get_unverified_header(token)["alg"]
    return jwt.decode(token, TEST_JWT_SECRET, algorithms=[algorithm])


def _tamper_signature(token: str) -> str:
    header, payload_segment, signature = token.split(".")
    replacement = "A" if signature[-1] != "A" else "B"
    tampered_signature = f"{signature[:-1]}{replacement}"
    return f"{header}.{payload_segment}.{tampered_signature}"


def test_jwt_round_trip_preserves_identity_claims() -> None:
    payload = _build_payload(Role.OWNER)
    token = create_access_token(payload, secret_key=TEST_JWT_SECRET)
    decoded_payload = decode_access_token(token, secret_key=TEST_JWT_SECRET)
    assert decoded_payload.user_id == payload.user_id
    assert decoded_payload.organization_id == payload.organization_id
    assert decoded_payload.role == payload.role


def test_jwt_embeds_required_claims_with_default_expiry() -> None:
    payload = _build_payload(Role.OWNER)
    token = create_access_token(payload, secret_key=TEST_JWT_SECRET)
    claims = _decode_raw_claims(token)
    assert claims["sub"] == str(payload.user_id)
    assert claims["org_id"] == str(payload.organization_id)
    assert claims["role"] == payload.role.value
    expires_at = datetime.fromtimestamp(claims["exp"], tz=UTC)
    expected_expiry = datetime.now(UTC) + timedelta(minutes=EXPECTED_ACCESS_TOKEN_MINUTES)
    assert abs((expires_at - expected_expiry).total_seconds()) < EXPIRY_TOLERANCE_SECONDS


def test_jwt_rejects_expired_token() -> None:
    payload = _build_payload()
    token = create_access_token(
        payload,
        secret_key=TEST_JWT_SECRET,
        expires_delta=EXPIRED_TOKEN_DELTA,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, secret_key=TEST_JWT_SECRET)


def test_jwt_rejects_tampered_signature() -> None:
    payload = _build_payload()
    token = create_access_token(payload, secret_key=TEST_JWT_SECRET)
    with pytest.raises(InvalidTokenError):
        decode_access_token(_tamper_signature(token), secret_key=TEST_JWT_SECRET)


def test_jwt_rejects_token_signed_with_different_secret() -> None:
    payload = _build_payload()
    token = create_access_token(payload, secret_key=OTHER_JWT_SECRET)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, secret_key=TEST_JWT_SECRET)
