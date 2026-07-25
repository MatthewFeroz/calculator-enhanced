"""User-account business logic independent of HTTP route handling.

Keeping these rules out of the route handlers is what lets them be unit-tested
with a plain session and no HTTP client, and it keeps the routes small enough that
their only job is translating between HTTP and the domain.
"""

from functools import lru_cache
import secrets

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.timestamps import utcnow
from app.models.user import User
from app.schemas.user import UserCreate
from app.security import hash_password, verify_password


class DuplicateUserError(ValueError):
    """Raised when a username or email address is already registered."""


class AuthenticationError(ValueError):
    """Raised when credentials are wrong or the matched account is disabled.

    One exception type covers an unknown user, a wrong password, and a disabled
    account, so a caller cannot turn failed logins into an account-enumeration
    oracle by comparing error messages.
    """


@lru_cache(maxsize=1)
def _unmatchable_password_hash() -> str:
    """Return a bcrypt hash that no submitted password can ever match.

    Hashing a fresh random secret once per process gives a failed login for an
    unknown user the same cost as one for a real user.  Without it, the fast path
    for nonexistent accounts is measurably quicker and leaks which usernames are
    registered.
    """

    return hash_password(secrets.token_urlsafe(32))


def create_user(database: Session, user_data: UserCreate) -> User:
    """Validate uniqueness, hash the password, and stage a new user record.

    ``flush`` sends the INSERT so identifiers, timestamps, and unique constraints
    are resolved before the object is returned.  The caller keeps control over the
    final transaction commit.
    """

    duplicate_id = database.scalar(
        select(User.id).where(
            or_(User.username == user_data.username, User.email == user_data.email)
        )
    )
    if duplicate_id is not None:
        raise DuplicateUserError("Username or email already exists")

    user = User(
        username=user_data.username,
        email=str(user_data.email),
        password_hash=hash_password(user_data.password),
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        is_active=True,
        is_verified=False,
    )
    database.add(user)

    try:
        # Database constraints still handle two simultaneous requests that race
        # between the friendly duplicate check above and this INSERT.
        database.flush()
    except IntegrityError as exc:
        database.rollback()
        raise DuplicateUserError("Username or email already exists") from exc

    database.refresh(user)
    return user


def get_user_by_identifier(database: Session, identifier: str) -> User | None:
    """Return the account matching a username or email address, if one exists."""

    normalized = identifier.strip().lower()
    return database.scalar(
        select(User).where(
            or_(User.username == normalized, User.email == normalized)
        )
    )


def authenticate_user(database: Session, identifier: str, password: str) -> User:
    """Verify credentials, record the login time, and return the account.

    The bcrypt comparison runs even when no account matched, so the response time
    does not reveal whether the username exists.
    """

    user = get_user_by_identifier(database, identifier)
    stored_hash = (
        user.password_hash if user is not None else _unmatchable_password_hash()
    )
    password_matches = verify_password(password, stored_hash)

    if user is None or not password_matches or not user.is_active:
        raise AuthenticationError("Invalid username or password")

    user.last_login = utcnow()
    database.flush()
    database.refresh(user)
    return user
