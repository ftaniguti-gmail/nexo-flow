from __future__ import annotations

from typing import Final

from nexoflow.iam.domain.security import hash_password, verify_password

TEST_PASSWORD: Final[str] = "correct-horse-battery-staple"
WRONG_PASSWORD: Final[str] = "incorrect-horse-battery-staple"


def test_hash_password_never_returns_plaintext() -> None:
    hashed_password = hash_password(TEST_PASSWORD)
    assert hashed_password
    assert hashed_password != TEST_PASSWORD


def test_hash_password_uses_a_unique_salt_per_hash() -> None:
    first_hash = hash_password(TEST_PASSWORD)
    second_hash = hash_password(TEST_PASSWORD)
    assert first_hash != second_hash


def test_verify_password_accepts_matching_password() -> None:
    hashed_password = hash_password(TEST_PASSWORD)
    assert verify_password(TEST_PASSWORD, hashed_password) is True


def test_verify_password_rejects_wrong_password() -> None:
    hashed_password = hash_password(TEST_PASSWORD)
    assert verify_password(WRONG_PASSWORD, hashed_password) is False
