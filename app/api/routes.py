from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas import (
    CancelRequestResponse,
    CreateRideRequest,
    PoolsResponse,
    RideRequestResponse,
)
from app.services.matching import matching_service

router = APIRouter(prefix="/api/v1", tags=["ride-pooling"])


@router.post("/requests", response_model=RideRequestResponse)
def create_request(
    payload: CreateRideRequest,
    session: Session = Depends(get_db_session),
) -> RideRequestResponse:
    request = matching_service.create_and_assign_request(session, payload)
    return RideRequestResponse(
        request_id=request.id,
        pool_id=request.pool_id,
        status=request.status.value,
        assigned_fare=request.assigned_fare,
        stop_order=request.stop_order,
    )


@router.post("/requests/{request_id}/cancel", response_model=CancelRequestResponse)
def cancel_request(
    request_id: int,
    session: Session = Depends(get_db_session),
) -> CancelRequestResponse:
    request = matching_service.cancel_request(session, request_id)
    return CancelRequestResponse(
        request_id=request.id,
        status=request.status.value,
        pool_id=request.pool_id,
        canceled_at=request.canceled_at,  # type: ignore[arg-type]
    )


@router.get("/pools", response_model=PoolsResponse)
def list_pools(session: Session = Depends(get_db_session)) -> PoolsResponse:
    pools = matching_service.list_pools(session)
    return PoolsResponse(pools=pools)
