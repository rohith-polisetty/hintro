from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class RequestStatusSchema(str, Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    CANCELED = "CANCELED"


class CreateRideRequest(BaseModel):
    passenger_name: str = Field(min_length=1, max_length=120)
    airport_code: str = Field(min_length=3, max_length=10)
    airport_lat: float
    airport_lon: float
    destination_lat: float
    destination_lon: float
    seats_needed: int = Field(ge=1, le=6)
    luggage_units: int = Field(ge=0, le=10)
    detour_tolerance_pct: float = Field(ge=0, le=100)


class RideRequestResponse(BaseModel):
    request_id: int
    pool_id: int | None
    status: RequestStatusSchema
    assigned_fare: float
    stop_order: int


class CancelRequestResponse(BaseModel):
    request_id: int
    status: RequestStatusSchema
    pool_id: int | None
    canceled_at: datetime


class PoolSummary(BaseModel):
    pool_id: int
    airport_code: str
    status: str
    seats_used: int
    seats_capacity: int
    luggage_used: int
    luggage_capacity: int
    route_distance_km: float
    active_requests: int


class PoolsResponse(BaseModel):
    pools: list[PoolSummary]
