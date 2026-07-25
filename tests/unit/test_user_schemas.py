"""Unit tests for Pydantic user validation and safe serialization."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.user import User
from app.schemas.user import UserCreate, UserResponse


def valid_user_values(**overrides: str) -> dict[str, str]:
    values = {
        "first_name": "Alice",
        "last_name": "Smith",
        "username": "alice_123",
        "email": "alice@example.com",
        "password": "SecurePass123!",
        "confirm_password": "SecurePass123!",
    }
    values.update(overrides)
    return values


def test_user_create_normalizes_identifiers() -> None:
    """Usernames and emails use a canonical lowercase representation."""

    user = UserCreate(**valid_user_values(username="  Alice_123  ", email="ALICE@EXAMPLE.COM"))

    assert user.username == "alice_123"
    assert user.email == "alice@example.com"


@pytest.mark.parametrize(
    "field, value, expected_message",
    [
        ("email", "not-an-email", "valid email address"),
        ("username", "ab", "at least 3 characters"),
        ("username", "has spaces", "only lowercase letters"),
        ("password", "Short1!", "at least 8 characters"),
        ("password", "NOLOWERCASE1!", "lowercase letter"),
        ("password", "nouppercase1!", "uppercase letter"),
        ("password", "NoNumberHere!", "digit"),
        ("password", "NoSpecial123", "special character"),
    ],
    ids=[
        "invalid_email",
        "short_username",
        "username_characters",
        "short_password",
        "password_lowercase",
        "password_uppercase",
        "password_number",
        "password_special",
    ],
)
def test_user_create_rejects_invalid_data(
    field: str, value: str, expected_message: str
) -> None:
    """Malformed account data fails before a database operation can occur."""

    data = valid_user_values()
    data[field] = value
    if field == "password":
        data["confirm_password"] = value

    with pytest.raises(ValidationError, match=expected_message):
        UserCreate.model_validate(data)


def test_user_create_rejects_mismatched_confirmation() -> None:
    """The confirmation field must match the password."""

    data = valid_user_values(confirm_password="Different123!")

    with pytest.raises(ValidationError, match="Passwords do not match"):
        UserCreate.model_validate(data)


def test_user_create_rejects_multibyte_password_over_bcrypt_limit() -> None:
    """The 72-byte bcrypt limit is enforced for multibyte Unicode input."""

    password = ("€" * 24) + "Aa1!"
    with pytest.raises(ValidationError, match="72 UTF-8 bytes"):
        UserCreate(**valid_user_values(password=password, confirm_password=password))


def test_user_response_serializes_orm_object_without_password_hash() -> None:
    """Public responses include account metadata but never credential hashes."""

    user_id = uuid4()
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    orm_user = User(
        id=user_id,
        username="safe_user",
        email="safe@example.com",
        first_name="Safe",
        last_name="User",
        password_hash="$2b$12$secret-hash-must-not-leak",
        is_active=True,
        is_verified=False,
        created_at=created_at,
        updated_at=created_at,
    )

    response_data = UserResponse.model_validate(orm_user).model_dump()

    assert response_data["id"] == user_id
    assert response_data["username"] == "safe_user"
    assert "password" not in response_data
    assert "password_hash" not in response_data
