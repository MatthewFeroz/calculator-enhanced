"""SQLAlchemy model for securely persisted user accounts."""

from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.timestamps import utcnow


class User(Base):
    """Database representation of one user account.

    Only ``password_hash`` is persisted; there is deliberately no plaintext
    password column.  Unique constraints provide the final, race-safe defense
    against duplicate usernames and email addresses.
    """

    __tablename__ = "users"

    # ``Uuid`` renders as PostgreSQL's native uuid type and as a compact CHAR on
    # SQLite, so the same model powers production and fast in-memory tests.
    # Random identifiers also stop a caller from guessing neighbouring records
    # by incrementing an integer.
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, index=True
    )
    username: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False
    )
    email: Mapped[str] = mapped_column(
        String(254), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    first_name: Mapped[str] = mapped_column(String(50), nullable=False)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False)

    # Disabling an account revokes access without deleting its calculation
    # history.  Tokens already issued stop working because the flag is checked on
    # every authenticated request, not only at login.
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    # Null until the first successful login.
    last_login: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Deleting an account also removes its calculation history.  The ORM
    # cascade keeps in-memory state consistent, and the database foreign key
    # provides the same guarantee for deletes outside SQLAlchemy.
    calculations: Mapped[list["Calculation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        """Return a debugging representation that never exposes credentials."""

        return f"<User id={self.id!r} username={self.username!r}>"


# Imported after the class for type resolution without a runtime import cycle.
from app.models.calculation import Calculation  # noqa: E402
