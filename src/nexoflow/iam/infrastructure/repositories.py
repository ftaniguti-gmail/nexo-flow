"""SQLAlchemy repository implementations for the IAM bounded context."""

from __future__ import annotations

from functools import cache
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from nexoflow.config import get_settings
from nexoflow.iam.domain.models import (
    ApiKey,
    Membership,
    Organization,
    Role,
    User,
)
from nexoflow.iam.infrastructure.db_models import (
    ApiKeyModel,
    Base,
    MembershipModel,
    OrganizationModel,
    UserModel,
)

SQLITE_URL_PREFIX: Final[str] = "sqlite"


@cache
def get_engine() -> AsyncEngine:
    """Build the shared async database engine for the process."""
    database_url = get_settings().DATABASE_URL
    if database_url.startswith(SQLITE_URL_PREFIX):
        return create_async_engine(
            database_url,
            connect_args={"check_same_thread": False},
        )
    return create_async_engine(database_url)


async def create_database_schema() -> None:
    """Create all configured database tables when they do not exist."""
    async with get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


@cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Build the shared async session factory for the process."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


class SqlAlchemyUserRepository:
    """SQLAlchemy persistence adapter for users and memberships."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_user(self, user: User) -> User:
        self._session.add(_to_user_model(user))
        await self._session.commit()
        return user

    async def get_user_by_email(self, email: str) -> User | None:
        statement = select(UserModel).where(UserModel.email == email)
        model = await self._session.scalar(statement)
        return _to_user_domain(model) if model is not None else None

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return _to_user_domain(model) if model is not None else None

    async def create_membership(self, membership: Membership) -> Membership:
        self._session.add(_to_membership_model(membership))
        await self._session.commit()
        return membership

    async def get_membership_for_user(self, user_id: UUID) -> Membership | None:
        statement = (
            select(MembershipModel)
            .where(MembershipModel.user_id == user_id)
            .limit(1)
        )
        model = await self._session.scalar(statement)
        return _to_membership_domain(model) if model is not None else None


class SqlAlchemyOrganizationRepository:
    """SQLAlchemy persistence adapter for organizations."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_organization(
        self,
        organization: Organization,
    ) -> Organization:
        self._session.add(_to_organization_model(organization))
        await self._session.commit()
        return organization

    async def get_organization_by_id(
        self,
        organization_id: UUID,
    ) -> Organization | None:
        model = await self._session.get(OrganizationModel, organization_id)
        return _to_organization_domain(model) if model is not None else None


class SqlAlchemyApiKeyRepository:
    """SQLAlchemy persistence adapter for organization API keys."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_api_key(self, api_key: ApiKey) -> ApiKey:
        self._session.add(_to_api_key_model(api_key))
        await self._session.commit()
        return api_key

    async def get_api_key_by_hash(self, key_hash: str) -> ApiKey | None:
        statement = select(ApiKeyModel).where(ApiKeyModel.key_hash == key_hash)
        model = await self._session.scalar(statement)
        return _to_api_key_domain(model) if model is not None else None


def _to_user_model(user: User) -> UserModel:
    return UserModel(
        id=user.id,
        email=str(user.email),
        full_name=user.full_name,
        hashed_password=user.hashed_password,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _to_user_domain(model: UserModel) -> User:
    return User(
        id=model.id,
        email=model.email,
        full_name=model.full_name,
        hashed_password=model.hashed_password,
        is_active=model.is_active,
        created_at=model.created_at,
    )


def _to_membership_model(membership: Membership) -> MembershipModel:
    return MembershipModel(
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        role=membership.role.value,
    )


def _to_membership_domain(model: MembershipModel) -> Membership:
    return Membership(
        user_id=model.user_id,
        organization_id=model.organization_id,
        role=Role(model.role),
    )


def _to_organization_model(organization: Organization) -> OrganizationModel:
    return OrganizationModel(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        created_at=organization.created_at,
    )


def _to_organization_domain(model: OrganizationModel) -> Organization:
    return Organization(
        id=model.id,
        name=model.name,
        slug=model.slug,
        created_at=model.created_at,
    )


def _to_api_key_model(api_key: ApiKey) -> ApiKeyModel:
    return ApiKeyModel(
        id=api_key.id,
        organization_id=api_key.organization_id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        key_hash=api_key.key_hash,
        created_by=api_key.created_by,
        is_active=api_key.is_active,
        created_at=api_key.created_at,
    )


def _to_api_key_domain(model: ApiKeyModel) -> ApiKey:
    return ApiKey(
        id=model.id,
        organization_id=model.organization_id,
        name=model.name,
        key_prefix=model.key_prefix,
        key_hash=model.key_hash,
        created_by=model.created_by,
        is_active=model.is_active,
        created_at=model.created_at,
    )
