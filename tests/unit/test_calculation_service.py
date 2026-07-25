"""Focused unit tests for defensive calculation-service behavior."""

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.schemas.calculation import CalculationBase, CalculationUpdate
from app.services.calculations import UserNotFoundError, create_calculation, update_calculation


def test_create_calculation_rejects_unknown_user_before_computing() -> None:
    """A missing owner produces a domain error and no staged database row."""

    user_id = uuid4()
    database = MagicMock()
    database.get.return_value = None
    calculation_data = CalculationBase(inputs=[4, 2], type="division")

    with pytest.raises(UserNotFoundError, match=f"User {user_id} does not exist"):
        create_calculation(database, user_id, calculation_data)

    database.add.assert_not_called()
    database.flush.assert_not_called()


def test_update_calculation_can_change_operation_type() -> None:
    """The service fixes the transcript bug where PUT changed inputs only."""

    calculation = MagicMock()
    calculation.id = __import__("uuid").uuid4()
    calculation.type = "multiplication"
    calculation.inputs = [3.0, 4.0]
    refreshed = MagicMock()
    refreshed.type = "division"
    refreshed.inputs = [30.0, 5.0]
    refreshed.result = 6.0
    database = MagicMock()
    database.scalar.return_value = refreshed

    updated = update_calculation(
        database,
        calculation,
        CalculationUpdate(type="division", inputs=[30, 5]),
    )

    assert updated.type == "division"
    assert updated.inputs == [30.0, 5.0]
    assert updated.result == 6.0
    database.execute.assert_called_once()
    database.flush.assert_called_once_with()
    database.expunge.assert_called_once_with(calculation)
