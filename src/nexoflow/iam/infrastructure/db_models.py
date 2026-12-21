"""SQLAlchemy ORM models for the IAM bounded context."""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMAIL_MAX_LENGTH: Final[int] = 320
NAME_MAX_LENGTH: Final[int] = 255
SLUG_MAX_LENGTH: Final[int] = 128
ROLE_MAX_LENGTH: Final[int] = 32
API_KEY_PREFIX_MAX_LENGTH: Final[int] = 16
API_KEY_HASH_MAX_LENGTH: Final[int] = 64


class Base(DeclarativeBase):
    """Declarative base for IAM ORM models."""


class UserModel(Base):
    """Persistence model for platform users."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    email: Mapped[str] = mapped_column(
        String(EMAIL_MAX_LENGTH),
        unique=True,
        index=True,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)
    hashed_password: Mapped[str] = mapped_column(
        String(NAME_MAX_LENGTH),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class OrganizationModel(Base):
    """Persistence model for tenant organizations."""

    __tablename__ = "organizations"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(SLUG_MAX_LENGTH),
        unique=True,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class MembershipModel(Base):
    """Persistence model for user-organization memberships."""

    __tablename__ = "memberships"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id"),
        primary_key=True,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(String(ROLE_MAX_LENGTH), nullable=False)


class ApiKeyModel(Base):
    """Persistence model for organization-scoped API keys."""

    __tablename__ = "api_keys"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)
    key_prefix: Mapped[str] = mapped_column(
        String(API_KEY_PREFIX_MAX_LENGTH),
        nullable=False,
    )
    key_hash: Mapped[str] = mapped_column(
        String(API_KEY_HASH_MAX_LENGTH),
        unique=True,
        index=True,
        nullable=False,
    )
    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
