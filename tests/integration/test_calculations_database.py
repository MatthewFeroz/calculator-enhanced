"""Integration tests for calculations against an actual PostgreSQL database."""

from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Calculation, User
from app.schemas.calculation import CalculationBase, CalculationResponse, CalculationUpdate
from app.services.calculations import (
    UserNotFoundError,
    create_calculation,
    update_calculation,
)


pytestmark = pytest.mark.postgres


def persist_user(postgres_session: Session) -> User:
    """Insert the owner required by calculation foreign-key tests."""

    user = User(
        username="calculation_owner",
        email="owner@example.com",
        first_name="Calc",
        last_name="Owner",
        password_hash="$2b$12$abcdefghijklmnopqrstuuuuuuuuuuuuuuuuuuuuuuuuuuuuu",
    )
    postgres_session.add(user)
    postgres_session.flush()
    postgres_session.refresh(user)
    return user


@pytest.mark.parametrize(
    "calculation_type, inputs, expected_result",
    [
        ("addition", [8, 4], 12.0),
        ("subtraction", [8, 4], 4.0),
        ("multiplication", [8, 4], 32.0),
        ("division", [8, 4], 2.0),
    ],
)
def test_create_calculation_persists_each_operation(
    postgres_session: Session,
    calculation_type: str,
    inputs: list[float],
    expected_result: float,
) -> None:
    """The service computes and stores every supported operation correctly."""

    user = persist_user(postgres_session)
    calculation = create_calculation(
        postgres_session,
        user.id,
        CalculationBase(inputs=inputs, type=calculation_type),
    )
    postgres_session.commit()
    postgres_session.expire_all()

    stored = postgres_session.scalar(
        select(Calculation).where(Calculation.id == calculation.id)
    )

    assert stored is not None
    assert stored.user_id == user.id
    assert stored.type == calculation_type
    assert stored.result == expected_result
    assert stored.created_at is not None
    assert stored.user.username == "calculation_owner"

    public_data = CalculationResponse.model_validate(stored).model_dump()
    assert public_data["result"] == expected_result
    assert "user" not in public_data


def test_update_calculation_changes_type_and_result(postgres_session: Session) -> None:
    """The PUT-path service handles operation changes, not only input changes."""

    user = persist_user(postgres_session)
    calculation = create_calculation(
        postgres_session,
        user.id,
        CalculationBase(inputs=[3, 4], type="multiplication"),
    )

    updated = update_calculation(
        postgres_session,
        calculation,
        CalculationUpdate(type="division", inputs=[30, 5]),
    )
    postgres_session.commit()

    assert updated.type == "division"
    assert updated.inputs == [30.0, 5.0]
    assert updated.result == 6.0


def test_user_relationship_contains_calculation(postgres_session: Session) -> None:
    """The bidirectional ORM relationship exposes an owner's history."""

    user = persist_user(postgres_session)
    calculation = create_calculation(
        postgres_session,
        user.id,
        CalculationBase(inputs=[3, 7], type="addition"),
    )
    postgres_session.commit()

    assert user.calculations == [calculation]
    assert calculation.user is user


def test_service_rejects_unknown_user(postgres_session: Session) -> None:
    """A friendly domain error is raised before PostgreSQL receives an insert."""

    with pytest.raises(UserNotFoundError, match="does not exist"):
        create_calculation(
            postgres_session,
            uuid4(),
            CalculationBase(inputs=[1, 2], type="addition"),
        )

    calculation_count = postgres_session.scalar(
        select(func.count()).select_from(Calculation)
    )
    assert calculation_count == 0


def test_foreign_key_rejects_direct_orphan_insert(
    postgres_session: Session,
) -> None:
    """PostgreSQL protects ownership even when code bypasses the service."""

    postgres_session.add(
        Calculation(
            user_id=uuid4(),
            inputs=[1.0, 2.0],
            type="addition",
            result=3.0,
        )
    )

    with pytest.raises(IntegrityError):
        postgres_session.commit()
    postgres_session.rollback()


def test_deleting_user_cascades_to_calculation(postgres_session: Session) -> None:
    """Deleting an account cannot leave orphan calculation history."""

    user = persist_user(postgres_session)
    calculation = create_calculation(
        postgres_session,
        user.id,
        CalculationBase(inputs=[6, 3], type="division"),
    )
    postgres_session.commit()
    calculation_id = calculation.id

    postgres_session.delete(user)
    postgres_session.commit()
    postgres_session.expunge_all()

    assert postgres_session.get(Calculation, calculation_id) is None


def test_invalid_division_never_reaches_postgres(
    postgres_session: Session,
) -> None:
    """Pydantic rejects a zero divisor before the calculations table changes."""

    persist_user(postgres_session)

    with pytest.raises(ValidationError, match="Cannot divide by zero"):
        CalculationBase(inputs=[10, 0], type="division")

    calculation_count = postgres_session.scalar(
        select(func.count()).select_from(Calculation)
    )
    assert calculation_count == 0
