"""Unit tests for calculation operation selection and execution."""

import pytest

from app.calculations.types import CalculationType, compute, parse_calculation_type
from app.models.calculation import (
    Addition,
    Calculation,
    Division,
    Multiplication,
    Subtraction,
)


@pytest.mark.parametrize(
    "calculation_type, expected_class, inputs, expected",
    [
        ("addition", Addition, [8, 4], 12.0),
        ("subtraction", Subtraction, [8, 4], 4.0),
        ("multiplication", Multiplication, [8, 4], 32.0),
        ("division", Division, [8, 4], 2.0),
    ],
    ids=["addition", "subtraction", "multiplication", "division"],
)
def test_factory_selects_each_polymorphic_model(
    calculation_type: str,
    expected_class: type[Calculation],
    inputs: list[float],
    expected: float,
) -> None:
    """Each operation name creates the matching SQLAlchemy subclass."""

    calculation = Calculation.create(calculation_type, __import__("uuid").uuid4(), inputs)

    assert isinstance(calculation, expected_class)
    assert calculation.get_result() == expected


def test_type_parser_accepts_trimmed_case_insensitive_type() -> None:
    """Text input is normalized before the model factory selects a subclass."""

    assert parse_calculation_type("  Multiplication  ") is CalculationType.MULTIPLICATION
    assert compute("  multiplication  ", [2.5, 4.0]) == 10.0


@pytest.mark.parametrize("invalid_type", ["power", "", 42, None])
def test_parse_calculation_type_rejects_unknown_values(invalid_type: object) -> None:
    """Unsupported operation values fail with a useful list of choices."""

    with pytest.raises(ValueError, match="addition, division, multiplication, subtraction"):
        parse_calculation_type(invalid_type)


def test_division_rejects_zero() -> None:
    """The domain operation remains safe even when called without Pydantic."""

    with pytest.raises(ValueError, match="Cannot divide by zero"):
        compute(CalculationType.DIVISION, [10.0, 0.0])
