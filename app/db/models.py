from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, Enum as SqlEnum, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class PoolStatus(str, Enum):
    OPEN = "OPEN"
    COMPLETED = "COMPLETED"
    CANCELED = "CANCELED"


class RequestStatus(str, Enum):
    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    CANCELED = "CANCELED"


class RidePool(Base):
    __tablename__ = "ride_pools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    airport_code: Mapped[str] = mapped_column(String(10), index=True)
    status: Mapped[PoolStatus] = mapped_column(SqlEnum(PoolStatus), default=PoolStatus.OPEN, index=True)
    capacity_seats: Mapped[int] = mapped_column(Integer)
    capacity_luggage: Mapped[int] = mapped_column(Integer)
    origin_lat: Mapped[float] = mapped_column(Float)
    origin_lon: Mapped[float] = mapped_column(Float)
    route_distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    requests: Mapped[list["RideRequest"]] = relationship(back_populates="pool")

    __table_args__ = (
        Index("idx_pool_airport_status_created", "airport_code", "status", "created_at"),
    )


class RideRequest(Base):
    __tablename__ = "ride_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    passenger_name: Mapped[str] = mapped_column(String(120))
    airport_code: Mapped[str] = mapped_column(String(10), index=True)
    airport_lat: Mapped[float] = mapped_column(Float)
    airport_lon: Mapped[float] = mapped_column(Float)
    destination_lat: Mapped[float] = mapped_column(Float)
    destination_lon: Mapped[float] = mapped_column(Float)
    seats_needed: Mapped[int] = mapped_column(Integer)
    luggage_units: Mapped[int] = mapped_column(Integer)
    detour_tolerance_pct: Mapped[float] = mapped_column(Float)
    direct_distance_km: Mapped[float] = mapped_column(Float)
    assigned_fare: Mapped[float] = mapped_column(Float, default=0.0)
    stop_order: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[RequestStatus] = mapped_column(SqlEnum(RequestStatus), default=RequestStatus.PENDING, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    pool_id: Mapped[int | None] = mapped_column(ForeignKey("ride_pools.id"), nullable=True, index=True)

    pool: Mapped[RidePool | None] = relationship(back_populates="requests")

    __table_args__ = (
        Index("idx_request_airport_status_created", "airport_code", "status", "created_at"),
        Index("idx_request_pool_status", "pool_id", "status"),
    )
