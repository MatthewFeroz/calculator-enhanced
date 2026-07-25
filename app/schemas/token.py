"""Pydantic schemas describing tokens and the login response."""

from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TokenType(str, Enum):
    """Valid token types.

    Access and refresh tokens are signed with different secrets and carry this
    value as a claim, so a long-lived refresh token cannot be replayed as an
    access token to reach a protected route.
    """

    ACCESS = "access"
    REFRESH = "refresh"


class Token(BaseModel):
    """The token pair on its own, without any user profile data."""

    access_token: str = Field(description="Short-lived JWT used on every request")
    refresh_token: str = Field(description="Long-lived JWT used to obtain a new pair")
    token_type: str = Field(default="bearer", description="Token type")
    expires_at: datetime = Field(description="Access-token expiry, in UTC")

    model_config = ConfigDict(from_attributes=True)


class TokenData(BaseModel):
    """Verified claims decoded from a JWT."""

    user_id: UUID = Field(description="Account identifier taken from the subject")
    exp: datetime = Field(description="Expiry timestamp")
    jti: str = Field(description="Unique token identifier")
    token_type: TokenType = Field(description="Whether this is an access or refresh token")

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(Token):
    """Login response: the token pair plus the profile the client needs.

    Returning the account inline saves the client an immediate follow-up request
    to ``/auth/me`` just to learn its own username.
    """

    user_id: UUID
    username: str
    email: str
    first_name: str
    last_name: str
    is_active: bool
    is_verified: bool

    model_config = ConfigDict(from_attributes=True)
