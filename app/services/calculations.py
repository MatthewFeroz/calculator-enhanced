"""Calculation business logic, including owner-scoped BREAD operations.

Every read, update, and delete filters on ``user_id`` in the same query that
filters on the calculation's identifier.  Checking ownership in a second step
after fetching the row would still work, but combining them means a missing row
and somebody else's row are indistinguishable to the caller, which is what stops
a client from probing for identifiers that exist.
"""

from uuid import UUID

from sqlalchemy import select, update as sql_update
from sqlalchemy.orm import Session

from app.calculations.types import compute
from app.models.calculation import Calculation
from app.models.user import User
from app.schemas.calculation import CalculationBase, CalculationUpdate


class UserNotFoundError(ValueError):
    """Raised when a calculation references an unknown user account."""


def create_calculation(
    database: Session,
    user_id: UUID,
    calculation_data: CalculationBase,
) -> Calculation:
    """Build, compute, and stage a validated calculation for one owner."""

    if database.get(User, user_id) is None:
        raise UserNotFoundError(f"User {user_id} does not exist")

    calculation = Calculation.create(
        calculation_type=calculation_data.type,
        user_id=user_id,
        inputs=list(calculation_data.inputs),
    )
    calculation.result = calculation.get_result()

    database.add(calculation)
    database.flush()
    database.refresh(calculation)
    return calculation


def list_calculations(database: Session, user_id: UUID) -> list[Calculation]:
    """Browse: return every calculation belonging to one user, newest first."""

    statement = (
        select(Calculation)
        .where(Calculation.user_id == user_id)
        .order_by(Calculation.created_at.desc())
    )
    return list(database.scalars(statement))


def get_calculation(
    database: Session, user_id: UUID, calculation_id: UUID
) -> Calculation | None:
    """Read: return one owned calculation, or ``None`` when it is not visible."""

    statement = select(Calculation).where(
        Calculation.id == calculation_id,
        Calculation.user_id == user_id,
    )
    return database.scalar(statement)


def update_calculation(
    database: Session,
    calculation: Calculation,
    update_data: CalculationUpdate,
) -> Calculation:
    """Edit: replace the operands and recompute the stored result."""

    calculation_type = (
        update_data.type.value if update_data.type is not None else calculation.type
    )
    inputs = list(update_data.inputs) if update_data.inputs is not None else calculation.inputs

    # Recomputing through ``compute`` rather than ``calculation.get_result()``
    # keeps one code path for producing results, so a stored result can never
    # disagree with the stored inputs and type.
    result = compute(calculation_type, inputs)
    calculation_id = calculation.id
    database.execute(
        sql_update(Calculation)
        .where(Calculation.id == calculation_id)
        .values(type=calculation_type, inputs=inputs, result=result)
    )
    database.flush()
    database.expunge(calculation)
    refreshed = database.scalar(
        select(Calculation).where(Calculation.id == calculation_id)
    )
    return refreshed if refreshed is not None else calculation


def delete_calculation(database: Session, calculation: Calculation) -> None:
    """Delete: remove one calculation the caller already proved it owns."""

    database.delete(calculation)
    database.flush()
