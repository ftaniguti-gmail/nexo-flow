from __future__ import annotations

from typing import Final

import pytest
from pydantic_settings import BaseSettings

from nexoflow.config import Settings, get_settings

EXPECTED_DEFAULT_APP_NAME: Final[str] = "NexoFlow"
EXPECTED_DEFAULT_ENV: Final[str] = "development"
CONFIGURED_ENVIRONMENT_VARIABLES: Final[tuple[str, ...]] = (
    "APP_NAME",
    "ENV",
    "DATABASE_URL",
)


def test_settings_class_subclasses_base_settings() -> None:
    assert issubclass(Settings, BaseSettings)


def test_settings_declares_expected_field_defaults() -> None:
    settings_fields = Settings.model_fields
    assert settings_fields["APP_NAME"].default == EXPECTED_DEFAULT_APP_NAME
    assert settings_fields["ENV"].default == EXPECTED_DEFAULT_ENV
    database_url_default = settings_fields["DATABASE_URL"].default
    assert isinstance(database_url_default, str)
    assert database_url_default


def test_settings_loads_local_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for environment_variable in CONFIGURED_ENVIRONMENT_VARIABLES:
        monkeypatch.delenv(environment_variable, raising=False)
    settings = Settings()
    assert settings.APP_NAME == EXPECTED_DEFAULT_APP_NAME
    assert settings.ENV == EXPECTED_DEFAULT_ENV
    assert isinstance(settings.DATABASE_URL, str)
    assert settings.DATABASE_URL


def test_get_settings_returns_cached_instance() -> None:
    first_settings = get_settings()
    second_settings = get_settings()
    assert isinstance(first_settings, Settings)
    assert first_settings is second_settings
