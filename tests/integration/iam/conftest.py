from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from typing import Final

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from nexoflow.config import get_settings
from nexoflow.iam.infrastructure.db_models import Base
from nexoflow.iam.infrastructure.router import get_db_session
from nexoflow.main import create_app

TEST_DATABASE_URL: Final[str] = "sqlite+aiosqlite:///:memory:"
TEST_BASE_URL: Final[str] = "http://testserver"
JWT_SECRET_ENV_VAR: Final[str] = "JWT_SECRET_KEY"
TEST_JWT_SECRET: Final[str] = "integration-test-jwt-secret-key"
SQLITE_CONNECT_ARGS: Final[dict[str, bool]] = {"check_same_thread": False}


def _build_test_engine() -> AsyncEngine:
    return create_async_engine(
        TEST_DATABASE_URL,
        connect_args=SQLITE_CONNECT_ARGS,
        poolclass=StaticPool,
    )


def _build_session_override(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def override_get_db_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    return override_get_db_session


@pytest.fixture
def iam_jwt_secret() -> str:
    return TEST_JWT_SECRET


@pytest.fixture
def configured_jwt_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(JWT_SECRET_ENV_VAR, TEST_JWT_SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def iam_engine() -> AsyncIterator[AsyncEngine]:
    engine = _build_test_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def iam_application(
    iam_engine: AsyncEngine,
    configured_jwt_settings: None,
) -> Iterator[FastAPI]:
    session_factory = async_sessionmaker(iam_engine, expire_on_commit=False)
    application = create_app()
    application.dependency_overrides[get_db_session] = _build_session_override(
        session_factory
    )
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
async def iam_client(iam_application: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=iam_application)
    async with httpx.AsyncClient(transport=transport, base_url=TEST_BASE_URL) as client:
        yield client
