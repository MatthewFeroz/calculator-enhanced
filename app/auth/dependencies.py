"""FastAPI dependencies that resolve a bearer token into a database user.

Dependency injection keeps authentication out of every route body.  A route that
declares ``CurrentUser`` cannot be reached without a valid token, so the check
can never be forgotten on a new endpoint.
"""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth.tokens import TokenError, decode_access_token
from app.database import get_db
from app.models.user import User


# ``tokenUrl`` tells the interactive documentation which route exchanges a
# username and password for a token, which is what makes the Authorize button
# work without manually pasting one.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")

DatabaseSession = Annotated[Session, Depends(get_db)]


def _credentials_exception() -> HTTPException:
    """Build the single 401 used for every authentication failure.

    ``WWW-Authenticate`` is required by the HTTP specification on a 401 and tells
    a generic client which scheme to retry with.
    """

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    database: DatabaseSession,
) -> User:
    """Return the account named by a verified token.

    The account is re-read from the database on every request.  Trusting the
    token's own claims alone would keep granting access after the account was
    deleted, because a signed token stays valid until it expires.
    """

    try:
        claims = decode_access_token(token)
    except TokenError as exc:
        raise _credentials_exception() from exc

    user = database.get(User, claims.user_id)
    if user is None:
        raise _credentials_exception()
    # A token whose subject no longer matches the stored username is stale and is
    # rejected rather than silently applied to the renamed account.
    if user.username != claims.username:
        raise _credentials_exception()
    return user


def get_current_active_user(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Return the authenticated user only while the account remains enabled.

    Authentication succeeded, so the correct answer is 403 rather than 401: the
    caller proved who they are and retrying with new credentials will not help.
    """

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="inactive user account",
        )
    return user


# Routes depend on this alias so the active-account rule stays in one place.
CurrentUser = Annotated[User, Depends(get_current_active_user)]
