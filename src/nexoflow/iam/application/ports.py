"""Repository ports for the IAM bounded context."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from nexoflow.iam.domain.models import ApiKey, Membership, Organization, User


class UserRepository(Protocol):
    """Persistence port for users and their organization memberships."""

    async def create_user(self, user: User) -> User: ...

    async def get_user_by_email(self, email: str) -> User | None: ...

    async def get_user_by_id(self, user_id: UUID) -> User | None: ...

    async def create_membership(self, membership: Membership) -> Membership: ...

    async def get_membership_for_user(self, user_id: UUID) -> Membership | None: ...


class OrganizationRepository(Protocol):
    """Persistence port for tenant organizations."""

    async def create_organization(self, organization: Organization) -> Organization: ...

    async def get_organization_by_id(
        self,
        organization_id: UUID,
    ) -> Organization | None: ...


class ApiKeyRepository(Protocol):
    """Persistence port for organization-scoped API keys."""

    async def create_api_key(self, api_key: ApiKey) -> ApiKey: ...

    async def get_api_key_by_hash(self, key_hash: str) -> ApiKey | None: ...
