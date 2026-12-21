from __future__ import annotations

from datetime import UTC, datetime
from typing import Final, NamedTuple
from uuid import UUID, uuid4

import pytest

from nexoflow.iam.application.services import AuthService
from nexoflow.iam.domain.exceptions import (
    EmailAlreadyRegisteredError,
    InsufficientPermissionsError,
    InvalidCredentialsError,
    InvalidTokenError,
    WeakPasswordError,
)
from nexoflow.iam.domain.models import (
    ApiKey,
    AuthContext,
    Membership,
    Organization,
    Role,
    User,
)
from nexoflow.iam.domain.security import (
    TokenPayload,
    create_access_token,
    generate_api_key,
    hash_api_key,
    verify_password,
)

TEST_JWT_SECRET: Final[str] = "unit-test-jwt-secret-key"
TEST_EMAIL: Final[str] = "ada@example.com"
UNKNOWN_EMAIL: Final[str] = "unknown@example.com"
TEST_PASSWORD: Final[str] = "correct-horse-battery-staple"
WRONG_PASSWORD: Final[str] = "incorrect-horse-battery-staple"
SHORT_PASSWORD: Final[str] = "1234567"
TEST_FULL_NAME: Final[str] = "Ada Lovelace"
CUSTOM_ORGANIZATION_NAME: Final[str] = "Analytical Engine Labs"
API_KEY_NAME: Final[str] = "CI Pipeline"
API_KEY_PREFIX: Final[str] = "nx_live_"
API_KEY_PREFIX_LENGTH: Final[int] = 12
UNKNOWN_API_KEY: Final[str] = f"{API_KEY_PREFIX}{'x' * 32}"


class InMemoryUserRepository:
    def __init__(self) -> None:
        self.users_by_email: dict[str, User] = {}
        self.users_by_id: dict[UUID, User] = {}
        self.memberships: list[Membership] = []

    async def create_user(self, user: User) -> User:
        self.users_by_email[str(user.email).lower()] = user
        self.users_by_id[user.id] = user
        return user

    async def get_user_by_email(self, email: str) -> User | None:
        return self.users_by_email.get(email.lower())

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        return self.users_by_id.get(user_id)

    async def create_membership(self, membership: Membership) -> Membership:
        self.memberships.append(membership)
        return membership

    async def get_membership_for_user(self, user_id: UUID) -> Membership | None:
        return next(
            (
                membership
                for membership in self.memberships
                if membership.user_id == user_id
            ),
            None,
        )


class InMemoryOrganizationRepository:
    def __init__(self) -> None:
        self.organizations_by_id: dict[UUID, Organization] = {}
        self.organizations_by_slug: dict[str, Organization] = {}

    async def create_organization(self, organization: Organization) -> Organization:
        self.organizations_by_id[organization.id] = organization
        self.organizations_by_slug[organization.slug] = organization
        return organization

    async def get_organization_by_id(
        self,
        organization_id: UUID,
    ) -> Organization | None:
        return self.organizations_by_id.get(organization_id)


class InMemoryApiKeyRepository:
    def __init__(self) -> None:
        self.api_keys_by_hash: dict[str, ApiKey] = {}

    async def create_api_key(self, api_key: ApiKey) -> ApiKey:
        self.api_keys_by_hash[api_key.key_hash] = api_key
        return api_key

    async def get_api_key_by_hash(self, key_hash: str) -> ApiKey | None:
        return self.api_keys_by_hash.get(key_hash)


class AuthServiceHarness(NamedTuple):
    service: AuthService
    users: InMemoryUserRepository
    organizations: InMemoryOrganizationRepository
    api_keys: InMemoryApiKeyRepository


def _build_harness() -> AuthServiceHarness:
    users = InMemoryUserRepository()
    organizations = InMemoryOrganizationRepository()
    api_keys = InMemoryApiKeyRepository()
    service = AuthService(
        user_repository=users,
        organization_repository=organizations,
        api_key_repository=api_keys,
        jwt_secret_key=TEST_JWT_SECRET,
    )
    return AuthServiceHarness(service, users, organizations, api_keys)


async def _register_default_user(
    harness: AuthServiceHarness,
) -> tuple[User, Organization, Membership]:
    return await harness.service.register_user(
        email=TEST_EMAIL,
        password=TEST_PASSWORD,
        full_name=TEST_FULL_NAME,
    )


def _build_auth_context(role: Role = Role.OWNER) -> AuthContext:
    return AuthContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        role=role,
        auth_method="jwt",
    )


def _build_persisted_api_key(plain_key: str) -> ApiKey:
    return ApiKey(
        id=uuid4(),
        organization_id=uuid4(),
        name=API_KEY_NAME,
        key_prefix=plain_key[:API_KEY_PREFIX_LENGTH],
        key_hash=hash_api_key(plain_key),
        created_by=uuid4(),
        created_at=datetime.now(UTC),
    )


async def test_register_user_persists_hashed_password() -> None:
    harness = _build_harness()
    user, _, _ = await _register_default_user(harness)
    assert user.email == TEST_EMAIL
    assert user.hashed_password != TEST_PASSWORD
    assert verify_password(TEST_PASSWORD, user.hashed_password) is True
    assert await harness.users.get_user_by_email(TEST_EMAIL) == user


async def test_register_user_creates_default_owner_workspace() -> None:
    harness = _build_harness()
    user, organization, membership = await _register_default_user(harness)
    assert organization.name == f"{TEST_FULL_NAME}'s Workspace"
    assert organization.slug
    assert membership.user_id == user.id
    assert membership.organization_id == organization.id
    assert membership.role is Role.OWNER


async def test_register_user_honors_explicit_organization_name() -> None:
    harness = _build_harness()
    _, organization, _ = await harness.service.register_user(
        email=TEST_EMAIL,
        password=TEST_PASSWORD,
        full_name=TEST_FULL_NAME,
        organization_name=CUSTOM_ORGANIZATION_NAME,
    )
    assert organization.name == CUSTOM_ORGANIZATION_NAME


async def test_register_user_rejects_duplicate_email() -> None:
    harness = _build_harness()
    await _register_default_user(harness)
    with pytest.raises(EmailAlreadyRegisteredError):
        await _register_default_user(harness)


async def test_register_user_rejects_password_shorter_than_eight_chars() -> None:
    harness = _build_harness()
    with pytest.raises(WeakPasswordError):
        await harness.service.register_user(
            email=TEST_EMAIL,
            password=SHORT_PASSWORD,
            full_name=TEST_FULL_NAME,
        )
    assert await harness.users.get_user_by_email(TEST_EMAIL) is None


async def test_authenticate_user_returns_membership_for_valid_credentials() -> None:
    harness = _build_harness()
    registered_user, _, registered_membership = await _register_default_user(harness)
    user, membership = await harness.service.authenticate_user(
        email=TEST_EMAIL,
        password=TEST_PASSWORD,
    )
    assert user.id == registered_user.id
    assert membership.organization_id == registered_membership.organization_id
    assert membership.role is Role.OWNER


@pytest.mark.parametrize(
    ("email", "password"),
    [
        (TEST_EMAIL, WRONG_PASSWORD),
        (UNKNOWN_EMAIL, TEST_PASSWORD),
    ],
)
async def test_authenticate_user_rejects_invalid_credentials(
    email: str,
    password: str,
) -> None:
    harness = _build_harness()
    await _register_default_user(harness)
    with pytest.raises(InvalidCredentialsError):
        await harness.service.authenticate_user(email=email, password=password)


async def test_create_api_key_persists_hash_and_prefix_for_owner() -> None:
    harness = _build_harness()
    context = _build_auth_context()
    api_key, plain_key = await harness.service.create_api_key(context, name=API_KEY_NAME)
    assert plain_key.startswith(API_KEY_PREFIX)
    assert api_key.key_prefix == plain_key[:API_KEY_PREFIX_LENGTH]
    assert api_key.key_hash == hash_api_key(plain_key)
    assert api_key.organization_id == context.organization_id
    assert api_key.created_by == context.user_id
    assert await harness.api_keys.get_api_key_by_hash(api_key.key_hash) == api_key


@pytest.mark.parametrize("role", [Role.BUILDER, Role.APPROVER])
async def test_create_api_key_rejects_non_owner_roles(role: Role) -> None:
    harness = _build_harness()
    context = _build_auth_context(role)
    with pytest.raises(InsufficientPermissionsError):
        await harness.service.create_api_key(context, name=API_KEY_NAME)
    assert harness.api_keys.api_keys_by_hash == {}


async def test_verify_access_resolves_jwt_context() -> None:
    harness = _build_harness()
    payload = TokenPayload(
        user_id=uuid4(),
        organization_id=uuid4(),
        role=Role.APPROVER,
    )
    token = create_access_token(payload, secret_key=TEST_JWT_SECRET)
    context = await harness.service.verify_access(jwt_token=token)
    assert context.user_id == payload.user_id
    assert context.organization_id == payload.organization_id
    assert context.role is Role.APPROVER
    assert context.auth_method == "jwt"


async def test_verify_access_resolves_builder_context_for_api_key() -> None:
    harness = _build_harness()
    plain_key = generate_api_key()
    stored_key = _build_persisted_api_key(plain_key)
    await harness.api_keys.create_api_key(stored_key)
    context = await harness.service.verify_access(api_key=plain_key)
    assert context.user_id is None
    assert context.organization_id == stored_key.organization_id
    assert context.role is Role.BUILDER
    assert context.auth_method == "api_key"


async def test_verify_access_rejects_unknown_api_key() -> None:
    harness = _build_harness()
    with pytest.raises(InvalidCredentialsError):
        await harness.service.verify_access(api_key=UNKNOWN_API_KEY)


async def test_verify_access_rejects_invalid_jwt() -> None:
    harness = _build_harness()
    with pytest.raises(InvalidTokenError):
        await harness.service.verify_access(jwt_token="invalid.jwt.token")


async def test_verify_access_rejects_missing_credentials() -> None:
    harness = _build_harness()
    with pytest.raises(InvalidCredentialsError):
        await harness.service.verify_access()
