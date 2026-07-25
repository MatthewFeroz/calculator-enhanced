"""Pydantic validation and serialization schemas for calculations."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.calculations.types import (
    MINIMUM_INPUTS,
    CalculationType,
    parse_calculation_type,
    validate_inputs as validate_operand_list,
)


class CalculationBase(BaseModel):
    """Operation name and operand list shared by requests and responses."""

    type: CalculationType = Field(
        description="addition, subtraction, multiplication, or division",
        examples=["addition"],
    )
    inputs: list[float] = Field(
        min_length=MINIMUM_INPUTS,
        description="Numeric inputs, applied left to right",
        examples=[[10.5, 3, 2]],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {"type": "addition", "inputs": [10.5, 3, 2]},
                {"type": "division", "inputs": [100, 2]},
            ]
        },
    )

    @field_validator("type", mode="before")
    @classmethod
    def validate_type(cls, value: object) -> CalculationType:
        """Accept operation names case-insensitively and store one spelling."""

        return parse_calculation_type(value)

    @field_validator("inputs", mode="before")
    @classmethod
    def check_inputs_is_list(cls, value: object) -> object:
        """Reject a bare number or string where a list of operands is required."""

        if not isinstance(value, list):
            raise ValueError("Input should be a valid list")
        validate_operand_list(value)
        return value

    @model_validator(mode="after")
    def validate_inputs(self) -> Self:
        """Reject division by zero before any database work occurs.

        Only the operands after the first are checked, because the first value is
        the numerator and zero divided by something is perfectly well defined.
        """

        self.inputs = validate_operand_list(self.inputs)
        if self.type is CalculationType.DIVISION and any(
            value == 0 for value in self.inputs[1:]
        ):
            raise ValueError("Cannot divide by zero")
        return self


class CalculationCreate(CalculationBase):
    """Server-side creation input that names the owning user explicitly.

    The HTTP route deliberately does not use this schema.  It accepts
    ``CalculationBase`` and takes the owner from the verified token, so a caller
    cannot create a calculation belonging to somebody else.
    """

    user_id: UUID = Field(description="UUID of the user who owns this calculation")


class CalculationUpdate(BaseModel):
    """Fields a client may change on an existing calculation."""

    type: CalculationType | None = Field(
        default=None,
        description="Replacement operation type",
        examples=["division"],
    )
    inputs: list[float] | None = Field(
        default=None,
        min_length=MINIMUM_INPUTS,
        description="Replacement list of numeric inputs",
        examples=[[42, 7]],
    )

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": {"type": "division", "inputs": [42, 7]}},
    )

    @field_validator("type", mode="before")
    @classmethod
    def validate_type(cls, value: object) -> CalculationType | None:
        """Accept omitted type updates while normalizing supplied values."""

        if value is None:
            return None
        return parse_calculation_type(value)

    @field_validator("inputs", mode="before")
    @classmethod
    def check_inputs_is_list(cls, value: object) -> object:
        """Reject a non-list replacement value."""

        if value is not None and not isinstance(value, list):
            raise ValueError("Input should be a valid list")
        if value is not None:
            validate_operand_list(value)
        return value

    @model_validator(mode="after")
    def validate_division_inputs(self) -> Self:
        """Reject a request that explicitly sets division with a zero divisor."""

        if self.inputs is not None:
            self.inputs = validate_operand_list(self.inputs)
        if self.type is CalculationType.DIVISION and self.inputs is not None:
            if any(value == 0 for value in self.inputs[1:]):
                raise ValueError("Cannot divide by zero")
        return self


class CalculationResponse(CalculationBase):
    """Serializable representation of a stored calculation."""

    id: UUID
    user_id: UUID
    result: float = Field(description="Result computed from the type and inputs")
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
