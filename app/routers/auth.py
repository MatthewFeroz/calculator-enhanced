"""Registration and login routes that issue access tokens.

Each handler validates input with Pydantic, delegates the real work to a service
function, translates domain errors into HTTP status codes, and serializes the
result through a response schema.  Keeping business rules in the service layer is
what lets the same logic be unit-tested without an HTTP client.
"""

from typing import Annotated
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, DatabaseSession
from app.auth.tokens import create_access_token, get_expire_minutes
from app.models.timestamps import utcnow
from app.schemas.token import TokenResponse
from app.schemas.user import UserCreate, UserLogin, UserResponse
from app.services.users import (
    AuthenticationError,
    DuplicateUserError,
    authenticate_user,
    create_user,
)


router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_token(database: Session, identifier: str, password: str) -> TokenResponse:
    """Authenticate credentials and build the shared token response.

    Both login routes funnel through here so the JSON and form flows cannot drift
    apart in what they verify or return.
    """

    try:
        user = authenticate_user(database, identifier, password)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # ``authenticate_user`` recorded the login timestamp; committing here keeps
    # the transaction boundary in the route, where the request ends.
    database.commit()
    database.refresh(user)

    return TokenResponse(
        access_token=create_access_token(user.username, user.id),
        refresh_token=create_access_token(user.username, user.id),
        token_type="bearer",
        expires_at=utcnow().replace(microsecond=0) + timedelta(minutes=get_expire_minutes()),
        user_id=user.id,
        username=user.username,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(user_data: UserCreate, database: DatabaseSession) -> UserResponse:
    """Create an account and return it without any credential fields.

    201 is the correct success code because a new resource was created, and 409
    reports the duplicate case: the request was well formed but conflicts with
    state that already exists.
    """

    try:
        user = create_user(database, user_data)
    except DuplicateUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    database.commit()
    # Re-reading after the commit avoids returning stale in-memory values for
    # columns the database generated, such as the identifier and timestamp.
    database.refresh(user)
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Exchange JSON credentials for an access token",
)
def login(credentials: UserLogin, database: DatabaseSession) -> TokenResponse:
    """Log in with a JSON body, for clients that are not HTML forms.

    Mobile and command-line clients speak JSON.  The form route below exists only
    because the OAuth2 password flow predates JSON request bodies.
    """

    return _issue_token(database, credentials.username, credentials.password)


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Exchange OAuth2 form credentials for an access token",
)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    database: DatabaseSession,
) -> TokenResponse:
    """Log in with an ``application/x-www-form-urlencoded`` body.

    This is the standard OAuth2 password grant, which is what browsers submit and
    what the interactive documentation's Authorize button uses.
    """

    return _issue_token(database, form_data.username, form_data.password)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Read the account belonging to the current token",
)
def read_current_user(current_user: CurrentUser) -> UserResponse:
    """Return the caller's own account, letting a client verify its token."""

    return UserResponse.model_validate(current_user)
