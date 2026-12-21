from __future__ import annotations

import hashlib
import re
from typing import Final

from nexoflow.iam.domain.models import ApiKey
from nexoflow.iam.domain.security import generate_api_key, hash_api_key

API_KEY_PREFIX: Final[str] = "nx_live_"
API_KEY_RANDOM_CHARS_LENGTH: Final[int] = 32
API_KEY_TOTAL_LENGTH: Final[int] = len(API_KEY_PREFIX) + API_KEY_RANDOM_CHARS_LENGTH
API_KEY_PATTERN: Final[re.Pattern[str]] = re.compile(
    rf"^nx_live_[A-Za-z0-9_-]{{{API_KEY_RANDOM_CHARS_LENGTH}}}$"
)
PLAINTEXT_FIELD_NAMES: Final[frozenset[str]] = frozenset(
    {"plain_key", "key", "raw_key", "api_key"}
)
REQUIRED_API_KEY_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "id",
        "organization_id",
        "name",
        "key_prefix",
        "key_hash",
        "created_by",
        "is_active",
        "created_at",
    }
)


def test_generate_api_key_matches_required_format() -> None:
    plain_key = generate_api_key()
    assert plain_key.startswith(API_KEY_PREFIX)
    assert len(plain_key) == API_KEY_TOTAL_LENGTH
    assert API_KEY_PATTERN.match(plain_key) is not None


def test_generate_api_key_produces_unique_keys() -> None:
    assert generate_api_key() != generate_api_key()


def test_hash_api_key_is_deterministic_sha256() -> None:
    plain_key = generate_api_key()
    expected_hash = hashlib.sha256(plain_key.encode("utf-8")).hexdigest()
    assert hash_api_key(plain_key) == expected_hash
    assert hash_api_key(plain_key) == hash_api_key(plain_key)


def test_hash_api_key_differs_for_different_keys() -> None:
    first_hash = hash_api_key(generate_api_key())
    second_hash = hash_api_key(generate_api_key())
    assert first_hash != second_hash


def test_api_key_model_exposes_only_persisted_metadata_fields() -> None:
    assert set(ApiKey.model_fields) == REQUIRED_API_KEY_FIELDS
    assert PLAINTEXT_FIELD_NAMES.isdisjoint(ApiKey.model_fields)
