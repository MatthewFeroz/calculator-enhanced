"""Pydantic validation and serialization schemas for users."""

from datetime import datetime
import re
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


USERNAME_PATTERN = re.compile(r"^[a-z0-9_]+$")
SPECIAL_CHARACTERS = "!@#$%^&*()_+-=[]{}|;:,.<>?"

# bcrypt hashes only the first 72 bytes of input.  Accepting longer passwords
# would let two different passwords authenticate the same account.
MAX_PASSWORD_BYTES = 72


class UserBase(BaseModel):
    """Fields shared by user creation and user responses.

    Identifiers are normalized to lowercase before persistence so that ``Alice``
    and ``alice`` cannot become two visually identical accounts.
    """

    first_name: str = Field(min_length=1, max_length=50, examples=["John"])
    last_name: str = Field(min_length=1, max_length=50, examples=["Doe"])
    email: EmailStr = Field(examples=["john.doe@example.com"])
    username: str = Field(min_length=3, max_length=50, examples=["johndoe"])

    model_config = ConfigDict(from_attributes=True)

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def strip_names(cls, value: object) -> object:
        """Trim surrounding whitespace so " John " cannot be stored verbatim."""

        return value.strip() if isinstance(value, str) else value

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: object) -> object:
        """Strip surrounding whitespace and normalize usernames to lowercase."""

        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("username")
    @classmethod
    def validate_username_characters(cls, value: str) -> str:
        """Allow portable usernames made from letters, numbers, and underscores."""

        if not USERNAME_PATTERN.fullmatch(value):
            raise ValueError(
                "Username may contain only lowercase letters, numbers, and underscores"
            )
        return value

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """Store email addresses in lowercase for consistent uniqueness checks."""

        return str(value).lower()


class UserCreate(UserBase):
    """Registration input, including the confirmation field a form submits."""

    password: str = Field(min_length=8, max_length=128, repr=False)
    confirm_password: str = Field(min_length=8, max_length=128, repr=False)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "first_name": "John",
                "last_name": "Doe",
                "email": "john.doe@example.com",
                "username": "johndoe",
                "password": "SecurePass123!",
                "confirm_password": "SecurePass123!",
            }
        }
    )

    @model_validator(mode="after")
    def verify_password_match(self) -> Self:
        """Reject a confirmation value that does not match the password."""

        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self

    @model_validator(mode="after")
    def validate_password_strength(self) -> Self:
        """Require a mixed password that bcrypt can process without truncation."""

        password = self.password
        # Measured in bytes, not characters: one emoji or accented letter can
        # occupy up to four bytes, so a short-looking password may still exceed
        # bcrypt's limit.
        if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        if not any(character.isupper() for character in password):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(character.islower() for character in password):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(character.isdigit() for character in password):
            raise ValueError("Password must contain at least one digit")
        if not any(character in SPECIAL_CHARACTERS for character in password):
            raise ValueError("Password must contain at least one special character")
        return self


class UserLogin(BaseModel):
    """Credentials accepted by the JSON login route.

    ``username`` also accepts a registered email address, which is why the limit
    is the 254-character maximum length of an address rather than the 50-character
    username limit.  Registration stores both identifiers lowercase, so the same
    normalization is applied here or a user who typed ``Alice`` would not match
    the stored ``alice``.
    """

    username: str = Field(min_length=3, max_length=254, examples=["johndoe"])
    password: str = Field(min_length=8, max_length=128, repr=False)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"username": "johndoe", "password": "SecurePass123!"}
        }
    )

    @field_validator("username", mode="before")
    @classmethod
    def normalize_identifier(cls, value: object) -> object:
        """Trim surrounding whitespace and lowercase the supplied identifier."""

        return value.strip().lower() if isinstance(value, str) else value


class UserResponse(BaseModel):
    """Public user representation; password hashes are intentionally omitted."""

    id: UUID
    username: str
    email: EmailStr
    first_name: str
    last_name: str
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    # ``from_attributes`` allows direct, type-checked serialization of a
    # SQLAlchemy ``User`` instance without converting it to a dictionary first.
    # Because the field list is explicit, a column added later -- including a
    # credential column -- cannot leak into a response by accident.
    model_config = ConfigDict(from_attributes=True)
