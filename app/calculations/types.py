"""Canonical operation names and the arithmetic behind each one.

Every operation is an n-ary reduction over a list of inputs rather than a pair of
operands, so ``[10, 3, 2]`` is one subtraction producing ``5`` instead of two
chained calls.

The functions here are pure and are keyed by operation name.  That matters more
than it looks: because ``compute`` can evaluate *any* type without needing an ORM
instance of the matching subclass, an update that changes a calculation's type can
recompute its result correctly.  Relying only on a method bound to the stored
row's class is what makes such an update silently do nothing.
"""

from collections.abc import Callable, Sequence
from enum import Enum
from math import isfinite


MINIMUM_INPUTS = 2


class CalculationType(str, Enum):
    """Supported operations as stable, human-readable stored values."""

    ADDITION = "addition"
    SUBTRACTION = "subtraction"
    MULTIPLICATION = "multiplication"
    DIVISION = "division"


def parse_calculation_type(value: object) -> CalculationType:
    """Return the canonical enum for a case-insensitive operation name.

    Centralizing this conversion keeps the schemas, the model, and the update
    path in agreement about accepted names while storing one consistent value.
    """

    if isinstance(value, CalculationType):
        return value
    if isinstance(value, str):
        normalized = value.strip().casefold()
        for calculation_type in CalculationType:
            if calculation_type.value == normalized:
                return calculation_type
    allowed = ", ".join(sorted(choice.value for choice in CalculationType))
    raise ValueError(f"Type must be one of: {allowed}")


def validate_inputs(inputs: object) -> list[float]:
    """Return the inputs as a list of finite numbers, or raise ``ValueError``.

    Validation happens here as well as in the request schema, because rows are
    also written by tests, fixtures, and any future caller that never passes
    through Pydantic.
    """

    if isinstance(inputs, str) or not isinstance(inputs, Sequence):
        raise ValueError("Inputs must be a list of numbers.")
    if len(inputs) < MINIMUM_INPUTS:
        raise ValueError("Inputs must be a list with at least two numbers.")

    numbers: list[float] = []
    for value in inputs:
        # ``bool`` is a subclass of ``int``, so it is excluded explicitly instead
        # of being silently accepted as 0 or 1.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Inputs must be a list of numbers.")
        if not isfinite(value):
            raise ValueError("Inputs must all be finite numbers.")
        numbers.append(float(value))
    return numbers


def _add(inputs: list[float]) -> float:
    """Return the sum of every input."""

    return float(sum(inputs))


def _subtract(inputs: list[float]) -> float:
    """Subtract each later input from the first."""

    result = inputs[0]
    for value in inputs[1:]:
        result -= value
    return result


def _multiply(inputs: list[float]) -> float:
    """Return the product of every input."""

    result = 1.0
    for value in inputs:
        result *= value
    return result


def _divide(inputs: list[float]) -> float:
    """Divide the first input by each of the rest, rejecting a zero divisor."""

    result = inputs[0]
    for value in inputs[1:]:
        if value == 0:
            raise ValueError("Cannot divide by zero.")
        result /= value
    return result


_OPERATIONS: dict[CalculationType, Callable[[list[float]], float]] = {
    CalculationType.ADDITION: _add,
    CalculationType.SUBTRACTION: _subtract,
    CalculationType.MULTIPLICATION: _multiply,
    CalculationType.DIVISION: _divide,
}


def compute(calculation_type: CalculationType | str, inputs: object) -> float:
    """Validate inputs and evaluate them with the named operation.

    This is the single place a result is produced.  Creation and update both call
    it, so a stored result can never disagree with its stored inputs and type.
    """

    canonical_type = parse_calculation_type(calculation_type)
    return _OPERATIONS[canonical_type](validate_inputs(inputs))
