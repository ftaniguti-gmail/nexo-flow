"""Application use cases for the IAM bounded context."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Final
from uuid import UUID, uuid4

from nexoflow.iam.application.ports import (
    ApiKeyRepository,
    OrganizationRepository,
    UserRepository,
)
from nexoflow.iam.domain.exceptions import (
    EmailAlreadyRegisteredError,
    InsufficientPermissionsError,
    InvalidCredentialsError,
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
    decode_access_token,
    generate_api_key,
    hash_api_key,
    hash_password,
    verify_password,
)

MINIMUM_PASSWORD_LENGTH: Final[int] = 8
DEFAULT_ORGANIZATION_SUFFIX: Final[str] = "'s Workspace"
API_KEY_PREFIX_LENGTH: Final[int] = 12
FALLBACK_SLUG_RANDOM_CHARS: Final[int] = 8

_SLUG_SEPARATOR_PATTERN: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9]+")


class AuthService:
    """Coordinates IAM use cases against repository ports."""

    def __init__(
        self,
        user_repository: UserRepository,
        organization_repository: OrganizationRepository,
        api_key_repository: ApiKeyRepository,
        jwt_secret_key: str,
    ) -> None:
        self._user_repository = user_repository
        self._organization_repository = organization_repository
        self._api_key_repository = api_key_repository
        self._jwt_secret_key = jwt_secret_key

    async def register_user(
        self,
        email: str,
        password: str,
        full_name: str,
        organization_name: str | None = None,
    ) -> tuple[User, Organization, Membership]:
        """Register a user and create their default OWNER workspace."""
        normalized_email = email.strip().lower()
        self._validate_password(password)
        await self._ensure_email_available(normalized_email)
        user = await self._user_repository.create_user(
            self._build_user(normalized_email, password, full_name)
        )
        organization = await self._create_workspace(full_name, organization_name)
        membership = await self._create_owner_membership(user.id, organization.id)
        return user, organization, membership

    async def authenticate_user(
        self,
        email: str,
        password: str,
    ) -> tuple[User, Membership]:
        """Authenticate a user and return their primary membership."""
        user = await self._user_repository.get_user_by_email(email.strip().lower())
        if user is None or not verify_password(password, user.hashed_password):
            raise InvalidCredentialsError("Invalid email or password")
        membership = await self._user_repository.get_membership_for_user(user.id)
        if membership is None:
            raise InvalidCredentialsError("User has no organization membership")
        return user, membership

    async def create_api_key(
        self,
        context: AuthContext,
        name: str,
    ) -> tuple[ApiKey, str]:
        """Create an organization-scoped API key for an OWNER."""
        owner_user_id = self._require_owner_user_id(context)
        plain_key = generate_api_key()
        api_key = self._build_api_key(
            context.organization_id,
            owner_user_id,
            name,
            plain_key,
        )
        await self._api_key_repository.create_api_key(api_key)
        return api_key, plain_key

    async def verify_access(
        self,
        jwt_token: str | None = None,
        api_key: str | None = None,
    ) -> AuthContext:
        """Resolve an AuthContext from a JWT or organization API key."""
        if jwt_token is not None:
            return self._verify_jwt_access(jwt_token)
        if api_key is not None:
            return await self._verify_api_key_access(api_key)
        raise InvalidCredentialsError("Missing authentication credentials")

    def _validate_password(self, password: str) -> None:
        if len(password) < MINIMUM_PASSWORD_LENGTH:
            raise WeakPasswordError(
                f"Password must be at least {MINIMUM_PASSWORD_LENGTH} characters"
            )

    async def _ensure_email_available(self, email: str) -> None:
        existing_user = await self._user_repository.get_user_by_email(email)
        if existing_user is not None:
            raise EmailAlreadyRegisteredError("Email is already registered")

    def _build_user(self, email: str, password: str, full_name: str) -> User:
        return User(
            id=uuid4(),
            email=email,
            full_name=full_name,
            hashed_password=hash_password(password),
            created_at=datetime.now(UTC),
        )

    async def _create_workspace(
        self,
        full_name: str,
        organization_name: str | None,
    ) -> Organization:
        resolved_name = organization_name or f"{full_name}{DEFAULT_ORGANIZATION_SUFFIX}"
        organization = Organization(
            id=uuid4(),
            name=resolved_name,
            slug=_build_organization_slug(resolved_name),
            created_at=datetime.now(UTC),
        )
        return await self._organization_repository.create_organization(organization)

    async def _create_owner_membership(
        self,
        user_id: UUID,
        organization_id: UUID,
    ) -> Membership:
        membership = Membership(
            user_id=user_id,
            organization_id=organization_id,
            role=Role.OWNER,
        )
        return await self._user_repository.create_membership(membership)

    def _require_owner_user_id(self, context: AuthContext) -> UUID:
        if context.role is not Role.OWNER or context.user_id is None:
            raise InsufficientPermissionsError(
                "Only organization owners can create API keys"
            )
        return context.user_id

    def _build_api_key(
        self,
        organization_id: UUID,
        created_by: UUID,
        name: str,
        plain_key: str,
    ) -> ApiKey:
        return ApiKey(
            id=uuid4(),
            organization_id=organization_id,
            name=name,
            key_prefix=plain_key[:API_KEY_PREFIX_LENGTH],
            key_hash=hash_api_key(plain_key),
            created_by=created_by,
            created_at=datetime.now(UTC),
        )

    def _verify_jwt_access(self, jwt_token: str) -> AuthContext:
        payload = decode_access_token(jwt_token, secret_key=self._jwt_secret_key)
        return AuthContext(
            user_id=payload.user_id,
            organization_id=payload.organization_id,
            role=payload.role,
            auth_method="jwt",
        )

    async def _verify_api_key_access(self, api_key: str) -> AuthContext:
        stored_api_key = await self._api_key_repository.get_api_key_by_hash(
            hash_api_key(api_key)
        )
        if stored_api_key is None or not stored_api_key.is_active:
            raise InvalidCredentialsError("Invalid API key")
        return AuthContext(
            user_id=None,
            organization_id=stored_api_key.organization_id,
            role=Role.BUILDER,
            auth_method="api_key",
        )


def _build_organization_slug(organization_name: str) -> str:
    normalized_slug = _SLUG_SEPARATOR_PATTERN.sub(
        "-",
        organization_name.lower(),
    ).strip("-")
    if normalized_slug:
        return normalized_slug
    return f"org-{uuid4().hex[:FALLBACK_SLUG_RANDOM_CHARS]}"
