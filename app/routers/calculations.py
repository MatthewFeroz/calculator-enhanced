"""Authenticated BREAD routes for user-owned calculation history."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.auth.dependencies import CurrentUser, DatabaseSession
from app.schemas.calculation import CalculationBase, CalculationResponse, CalculationUpdate
from app.services.calculations import (
    create_calculation as create_calculation_record,
    delete_calculation as delete_calculation_record,
    get_calculation as get_calculation_record,
    list_calculations as list_calculation_records,
    update_calculation as update_calculation_record,
)


router = APIRouter(prefix="/calculations", tags=["calculations"])


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Calculation not found",
    )


@router.post(
    "",
    response_model=CalculationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a calculation for the current user",
)
def add_calculation(
    calculation_data: CalculationBase,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> CalculationResponse:
    """Create a calculation owned by the authenticated account."""

    try:
        calculation = create_calculation_record(
            database, current_user.id, calculation_data
        )
    except ValueError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    database.commit()
    database.refresh(calculation)
    return CalculationResponse.model_validate(calculation)


@router.get(
    "",
    response_model=list[CalculationResponse],
    summary="Browse the current user's calculations",
)
def browse_calculations(
    current_user: CurrentUser,
    database: DatabaseSession,
) -> list[CalculationResponse]:
    """Return every calculation visible to the authenticated account."""

    return [
        CalculationResponse.model_validate(calculation)
        for calculation in list_calculation_records(database, current_user.id)
    ]


@router.get(
    "/{calculation_id}",
    response_model=CalculationResponse,
    summary="Read one calculation",
)
def read_calculation(
    calculation_id: UUID,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> CalculationResponse:
    """Return one calculation when it belongs to the current user."""

    calculation = get_calculation_record(database, current_user.id, calculation_id)
    if calculation is None:
        raise _not_found()
    return CalculationResponse.model_validate(calculation)


@router.put(
    "/{calculation_id}",
    response_model=CalculationResponse,
    summary="Edit a calculation",
)
def edit_calculation(
    calculation_id: UUID,
    update_data: CalculationUpdate,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> CalculationResponse:
    """Replace a calculation's type and/or inputs, then recompute the result."""

    calculation = get_calculation_record(database, current_user.id, calculation_id)
    if calculation is None:
        raise _not_found()

    try:
        calculation = update_calculation_record(database, calculation, update_data)
    except ValueError as exc:
        database.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    database.commit()
    database.refresh(calculation)
    return CalculationResponse.model_validate(calculation)


@router.delete(
    "/{calculation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a calculation",
)
def remove_calculation(
    calculation_id: UUID,
    current_user: CurrentUser,
    database: DatabaseSession,
) -> None:
    """Delete one calculation when it belongs to the current user."""

    calculation = get_calculation_record(database, current_user.id, calculation_id)
    if calculation is None:
        raise _not_found()

    delete_calculation_record(database, calculation)
    database.commit()
    return None
