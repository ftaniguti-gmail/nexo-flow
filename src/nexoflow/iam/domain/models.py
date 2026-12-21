"""Domain models for the IAM bounded context."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr


class Role(StrEnum):
    """Roles available inside an organization."""

    OWNER = "OWNER"
    BUILDER = "BUILDER"
    APPROVER = "APPROVER"


class User(BaseModel):
    """Registered platform user."""

    id: UUID
    email: EmailStr
    full_name: str
    hashed_password: str
    is_active: bool = True
    created_at: datetime


class Organization(BaseModel):
    """Tenant organization."""

    id: UUID
    name: str
    slug: str
    created_at: datetime


class Membership(BaseModel):
    """User membership and role inside an organization."""

    user_id: UUID
    organization_id: UUID
    role: Role


class ApiKey(BaseModel):
    """Organization-scoped API key metadata persisted in the database."""

    id: UUID
    organization_id: UUID
    name: str
    key_prefix: str
    key_hash: str
    created_by: UUID
    is_active: bool = True
    created_at: datetime


class AuthContext(BaseModel):
    """Resolved authentication context used by all routers."""

    user_id: UUID | None
    organization_id: UUID
    role: Role
    auth_method: Literal["jwt", "api_key"]
