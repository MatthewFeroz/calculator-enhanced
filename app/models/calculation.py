"""SQLAlchemy model for arithmetic calculations owned by users.

The table uses single-table polymorphic inheritance: one ``calculations`` table
holds every operation, and the ``type`` column is the discriminator SQLAlchemy
reads to decide which subclass to instantiate on load.  ``Calculation.create`` is
the factory that turns an operation name into the right subclass.

One consequence of this design drives the update logic elsewhere in the app.  A
row's Python class is fixed when the object is constructed or loaded, so assigning
a new value to ``type`` updates the column but does not turn an ``Addition`` into
a ``Division``.  Code that changes a type must therefore recompute the result
through ``app.calculations.types.compute`` instead of through the now-stale
instance's ``get_result``.
"""

from datetime import datetime
import uuid

from sqlalchemy import DateTime, Float, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.calculations.types import (
    CalculationType,
    compute,
    parse_calculation_type,
    validate_inputs,
)
from app.database import Base
from app.models.timestamps import utcnow


class Calculation(Base):
    """Persist one validated arithmetic operation and its computed result.

    The foreign key makes ownership enforceable by the database, while the
    relationship lets application code navigate from either side.
    """

    __tablename__ = "calculations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Discriminator column.  Indexed because filtering a long history down to one
    # operation type is a natural query.
    type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # JSON holds a variable-length operand list in a single column.  PostgreSQL
    # stores it natively and SQLite serializes it as text, so both back ends work.
    inputs: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    # Nullable so an instance may exist briefly before its result is computed.
    result: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="calculations")

    __mapper_args__ = {
        "polymorphic_on": "type",
        "polymorphic_identity": "calculation",
    }

    @classmethod
    def create(
        cls,
        calculation_type: CalculationType | str,
        user_id: uuid.UUID,
        inputs: list[float],
    ) -> "Calculation":
        """Return an unsaved instance of the subclass matching an operation name.

        Inputs are validated before construction, so an invalid calculation is
        never staged in a session in the first place.
        """

        subclass = subclass_for(calculation_type)
        return subclass(user_id=user_id, inputs=validate_inputs(inputs))

    def get_result(self) -> float:
        """Compute this calculation's result from its stored type and inputs."""

        return compute(self.type, self.inputs)

    def __repr__(self) -> str:
        """Return a compact representation suitable for debugging."""

        return f"<Calculation id={self.id!r} type={self.type!r} inputs={self.inputs!r}>"


class Addition(Calculation):
    """Sum every input."""

    __mapper_args__ = {"polymorphic_identity": CalculationType.ADDITION.value}


class Subtraction(Calculation):
    """Subtract each later input from the first."""

    __mapper_args__ = {"polymorphic_identity": CalculationType.SUBTRACTION.value}


class Multiplication(Calculation):
    """Multiply every input together."""

    __mapper_args__ = {"polymorphic_identity": CalculationType.MULTIPLICATION.value}


class Division(Calculation):
    """Divide the first input by each of the rest."""

    __mapper_args__ = {"polymorphic_identity": CalculationType.DIVISION.value}


# Declared after the subclasses so every polymorphic identity can be resolved.
_SUBCLASSES: dict[CalculationType, type[Calculation]] = {
    CalculationType.ADDITION: Addition,
    CalculationType.SUBTRACTION: Subtraction,
    CalculationType.MULTIPLICATION: Multiplication,
    CalculationType.DIVISION: Division,
}


def subclass_for(calculation_type: CalculationType | str) -> type[Calculation]:
    """Return the mapped subclass registered for an operation name."""

    return _SUBCLASSES[parse_calculation_type(calculation_type)]


# Imported after the classes for type resolution without a runtime import cycle.
from app.models.user import User  # noqa: E402,F401
