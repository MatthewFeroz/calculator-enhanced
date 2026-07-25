"""Unit tests for calculation input validation and ORM serialization."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.calculations import CalculationType
from app.models.calculation import Calculation
from app.schemas.calculation import CalculationBase, CalculationResponse, CalculationUpdate


@pytest.mark.parametrize(
    "input_type, expected_type",
    [
        ("Addition", CalculationType.ADDITION),
        ("subtraction", CalculationType.SUBTRACTION),
        (" MULTIPLICATION ", CalculationType.MULTIPLICATION),
        (CalculationType.DIVISION, CalculationType.DIVISION),
    ],
)
def test_calculation_base_accepts_supported_operations(
    input_type: str | CalculationType,
    expected_type: CalculationType,
) -> None:
    """All required operation names normalize to the shared enum."""

    calculation = CalculationBase(inputs=[8, 2], type=input_type)

    assert calculation.inputs == [8.0, 2.0]
    assert calculation.type is expected_type


@pytest.mark.parametrize("zero", [0, 0.0, -0.0])
def test_calculation_base_rejects_zero_divisor(zero: float) -> None:
    """Every numeric representation of zero is invalid for division."""

    with pytest.raises(ValidationError, match="Cannot divide by zero"):
        CalculationBase(inputs=[8, zero], type="division")


def test_calculation_update_can_change_type_and_inputs() -> None:
    """The update schema accepts the transcript's type-changing PUT payload."""

    update = CalculationUpdate(type="division", inputs=[42, 7])

    assert update.type is CalculationType.DIVISION
    assert update.inputs == [42.0, 7.0]


@pytest.mark.parametrize(
    "values, expected_error",
    [
        ({"type": "power", "inputs": [8, 2]}, "Type must be one of"),
        ({"type": "addition", "inputs": "8"}, "valid list"),
        ({"type": "addition", "inputs": [8]}, "at least two numbers"),
        ({"type": "addition", "inputs": [8, True]}, "numbers"),
        ({"type": "addition", "inputs": [8, float("nan")]}, "finite"),
    ],
    ids=["invalid_type", "non_list", "too_short", "boolean", "nan"],
)
def test_calculation_base_rejects_malformed_input(
    values: dict[str, object],
    expected_error: str,
) -> None:
    """Strict validation prevents malformed values from reaching SQLAlchemy."""

    with pytest.raises(ValidationError, match=expected_error):
        CalculationBase.model_validate(values)


def test_calculation_response_serializes_orm_record() -> None:
    """The public schema exposes stored calculation data and no user object."""

    calc_id = uuid4()
    user_id = uuid4()
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    orm_calculation = Calculation(
        id=calc_id,
        user_id=user_id,
        inputs=[9.0, 3.0],
        type="division",
        result=3.0,
        created_at=created_at,
        updated_at=created_at,
    )

    response_data = CalculationResponse.model_validate(orm_calculation).model_dump(
        mode="json"
    )

    assert response_data["id"] == str(calc_id)
    assert response_data["user_id"] == str(user_id)
    assert response_data["type"] == "division"
    assert response_data["inputs"] == [9.0, 3.0]
    assert response_data["result"] == 3.0
    assert "user" not in response_data
    assert "password_hash" not in response_data
