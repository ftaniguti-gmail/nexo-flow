from __future__ import annotations

from datetime import timedelta
from typing import Any, Final
from uuid import UUID

import httpx
import pytest

from nexoflow.iam.domain.models import Role
from nexoflow.iam.domain.security import TokenPayload, create_access_token

REGISTER_ENDPOINT: Final[str] = "/api/v1/iam/auth/register"
LOGIN_ENDPOINT: Final[str] = "/api/v1/iam/auth/login"
ME_ENDPOINT: Final[str] = "/api/v1/iam/me"
API_KEYS_ENDPOINT: Final[str] = "/api/v1/iam/api-keys"
HTTP_OK_STATUS: Final[int] = 200
HTTP_CREATED_STATUS: Final[int] = 201
HTTP_UNAUTHORIZED_STATUS: Final[int] = 401
HTTP_FORBIDDEN_STATUS: Final[int] = 403
HTTP_CONFLICT_STATUS: Final[int] = 409
TEST_EMAIL: Final[str] = "ada@example.com"
UNKNOWN_EMAIL: Final[str] = "unknown@example.com"
TEST_PASSWORD: Final[str] = "correct-horse-battery-staple"
WRONG_PASSWORD: Final[str] = "incorrect-horse-battery-staple"
TEST_FULL_NAME: Final[str] = "Ada Lovelace"
API_KEY_NAME: Final[str] = "Automation"
API_KEY_PREFIX: Final[str] = "nx_live_"
API_KEY_PREFIX_LENGTH: Final[int] = 12
INVALID_API_KEY: Final[str] = f"{API_KEY_PREFIX}{'x' * 32}"
EXPIRED_TOKEN_DELTA: Final[timedelta] = timedelta(seconds=-1)


def _build_registration_payload() -> dict[str, str]:
    return {
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD,
        "full_name": TEST_FULL_NAME,
    }


def _build_login_payload() -> dict[str, str]:
    return {"email": TEST_EMAIL, "password": TEST_PASSWORD}


def _bearer_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _mint_registration_token(
    registration: dict[str, Any],
    *,
    role: Role,
    secret_key: str,
    expires_delta: timedelta | None = None,
) -> str:
    payload = TokenPayload(
        user_id=UUID(registration["user"]["id"]),
        organization_id=UUID(registration["organization"]["id"]),
        role=role,
    )
    return create_access_token(
        payload,
        secret_key=secret_key,
        expires_delta=expires_delta,
    )


async def _register_default_user(client: httpx.AsyncClient) -> httpx.Response:
    payload = _build_registration_payload()
    return await client.post(REGISTER_ENDPOINT, json=payload)


async def _register_and_decode(client: httpx.AsyncClient) -> dict[str, Any]:
    response = await _register_default_user(client)
    assert response.status_code == HTTP_CREATED_STATUS
    return response.json()


async def _create_api_key(
    client: httpx.AsyncClient,
    access_token: str,
) -> httpx.Response:
    return await client.post(
        API_KEYS_ENDPOINT,
        headers=_bearer_headers(access_token),
        json={"name": API_KEY_NAME},
    )


async def test_register_endpoint_creates_user_and_organization(
    iam_client: httpx.AsyncClient,
) -> None:
    response = await _register_default_user(iam_client)
    assert response.status_code == HTTP_CREATED_STATUS
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["email"] == TEST_EMAIL
    assert body["user"]["full_name"] == TEST_FULL_NAME
    assert "hashed_password" not in body["user"]
    assert body["organization"]["name"] == f"{TEST_FULL_NAME}'s Workspace"


async def test_register_endpoint_returns_working_jwt(
    iam_client: httpx.AsyncClient,
) -> None:
    registration = await _register_and_decode(iam_client)
    headers = _bearer_headers(registration["access_token"])
    response = await iam_client.get(ME_ENDPOINT, headers=headers)
    assert response.status_code == HTTP_OK_STATUS
    body = response.json()
    assert body["user_id"] == registration["user"]["id"]
    assert body["organization_id"] == registration["organization"]["id"]
    assert body["role"] == Role.OWNER.value
    assert body["auth_method"] == "jwt"


async def test_register_endpoint_rejects_duplicate_email(
    iam_client: httpx.AsyncClient,
) -> None:
    await _register_default_user(iam_client)
    response = await _register_default_user(iam_client)
    assert response.status_code == HTTP_CONFLICT_STATUS


async def test_login_endpoint_returns_valid_access_token(
    iam_client: httpx.AsyncClient,
) -> None:
    registration = await _register_and_decode(iam_client)
    response = await iam_client.post(LOGIN_ENDPOINT, json=_build_login_payload())
    assert response.status_code == HTTP_OK_STATUS
    body = response.json()
    assert body["token_type"] == "bearer"
    headers = _bearer_headers(body["access_token"])
    me_response = await iam_client.get(ME_ENDPOINT, headers=headers)
    assert me_response.status_code == HTTP_OK_STATUS
    assert me_response.json()["user_id"] == registration["user"]["id"]


@pytest.mark.parametrize(
    "login_payload",
    [
        {"email": TEST_EMAIL, "password": WRONG_PASSWORD},
        {"email": UNKNOWN_EMAIL, "password": TEST_PASSWORD},
    ],
)
async def test_login_endpoint_returns_unauthorized_for_invalid_credentials(
    iam_client: httpx.AsyncClient,
    login_payload: dict[str, str],
) -> None:
    await _register_default_user(iam_client)
    response = await iam_client.post(LOGIN_ENDPOINT, json=login_payload)
    assert response.status_code == HTTP_UNAUTHORIZED_STATUS


async def test_me_endpoint_returns_context_for_jwt(
    iam_client: httpx.AsyncClient,
) -> None:
    registration = await _register_and_decode(iam_client)
    headers = _bearer_headers(registration["access_token"])
    response = await iam_client.get(ME_ENDPOINT, headers=headers)
    assert response.status_code == HTTP_OK_STATUS
    body = response.json()
    assert body["user_id"] == registration["user"]["id"]
    assert body["organization_id"] == registration["organization"]["id"]
    assert body["role"] == Role.OWNER.value
    assert body["auth_method"] == "jwt"


async def test_me_endpoint_returns_context_for_api_key(
    iam_client: httpx.AsyncClient,
) -> None:
    registration = await _register_and_decode(iam_client)
    key_response = await _create_api_key(iam_client, registration["access_token"])
    assert key_response.status_code == HTTP_CREATED_STATUS
    plain_key = key_response.json()["plain_key"]
    response = await iam_client.get(ME_ENDPOINT, headers={"X-API-Key": plain_key})
    assert response.status_code == HTTP_OK_STATUS
    body = response.json()
    assert body["user_id"] is None
    assert body["organization_id"] == registration["organization"]["id"]
    assert body["role"] == Role.BUILDER.value
    assert body["auth_method"] == "api_key"


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer invalid.token.value"},
        {"X-API-Key": INVALID_API_KEY},
    ],
)
async def test_me_endpoint_returns_unauthorized_for_missing_or_invalid_credentials(
    iam_client: httpx.AsyncClient,
    headers: dict[str, str],
) -> None:
    response = await iam_client.get(ME_ENDPOINT, headers=headers)
    assert response.status_code == HTTP_UNAUTHORIZED_STATUS


async def test_me_endpoint_returns_unauthorized_for_expired_jwt(
    iam_client: httpx.AsyncClient,
    iam_jwt_secret: str,
) -> None:
    registration = await _register_and_decode(iam_client)
    token = _mint_registration_token(
        registration,
        role=Role.OWNER,
        secret_key=iam_jwt_secret,
        expires_delta=EXPIRED_TOKEN_DELTA,
    )
    response = await iam_client.get(ME_ENDPOINT, headers=_bearer_headers(token))
    assert response.status_code == HTTP_UNAUTHORIZED_STATUS


async def test_create_api_key_endpoint_succeeds_for_owner(
    iam_client: httpx.AsyncClient,
) -> None:
    registration = await _register_and_decode(iam_client)
    response = await _create_api_key(iam_client, registration["access_token"])
    assert response.status_code == HTTP_CREATED_STATUS
    body = response.json()
    assert body["name"] == API_KEY_NAME
    assert body["plain_key"].startswith(API_KEY_PREFIX)
    assert body["key_prefix"] == body["plain_key"][:API_KEY_PREFIX_LENGTH]
    assert set(body) == {"id", "name", "key_prefix", "plain_key"}


@pytest.mark.parametrize("role", [Role.BUILDER, Role.APPROVER])
async def test_create_api_key_endpoint_forbids_non_owner_roles(
    iam_client: httpx.AsyncClient,
    iam_jwt_secret: str,
    role: Role,
) -> None:
    registration = await _register_and_decode(iam_client)
    token = _mint_registration_token(
        registration,
        role=role,
        secret_key=iam_jwt_secret,
    )
    response = await _create_api_key(iam_client, token)
    assert response.status_code == HTTP_FORBIDDEN_STATUS
