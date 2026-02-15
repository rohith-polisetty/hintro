import threading
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import PoolStatus, RequestStatus, RidePool, RideRequest
from app.schemas import CreateRideRequest
from app.services.geo import (
    best_route_order,
    haversine_km,
    passenger_trip_distance,
)
from app.services.pricing import calculate_fare


# =========================
# DATA STRUCTURES
# =========================

@dataclass
class CandidatePlan:
    pool: RidePool
    order: list[tuple[int, float, float]]
    total_distance_km: float
    incremental_distance_km: float


# =========================
# LOCK MANAGER
# =========================

class LockManager:
    def __init__(self) -> None:
        self._guard = threading.RLock()
        self._airport_locks: dict[str, threading.Lock] = {}
        self._pool_locks: dict[int, threading.Lock] = {}

    def airport_lock(self, airport_code: str) -> threading.Lock:
        with self._guard:
            return self._airport_locks.setdefault(
                airport_code, threading.Lock()
            )

    def pool_lock(self, pool_id: int) -> threading.Lock:
        with self._guard:
            return self._pool_locks.setdefault(
                pool_id, threading.Lock()
            )


lock_manager = LockManager()


# =========================
# MATCHING SERVICE
# =========================

class MatchingService:

    default_capacity_seats = 4
    default_capacity_luggage = 8

    # -----------------------------------
    # CREATE AND ASSIGN REQUEST
    # -----------------------------------
    def create_and_assign_request(
        self,
        session: Session,
        payload: CreateRideRequest,
    ) -> RideRequest:

        direct_distance = haversine_km(
            payload.airport_lat,
            payload.airport_lon,
            payload.destination_lat,
            payload.destination_lon,
        )

        request = RideRequest(
            passenger_name=payload.passenger_name,
            airport_code=payload.airport_code.upper(),
            airport_lat=payload.airport_lat,
            airport_lon=payload.airport_lon,
            destination_lat=payload.destination_lat,
            destination_lon=payload.destination_lon,
            seats_needed=payload.seats_needed,
            luggage_units=payload.luggage_units,
            detour_tolerance_pct=payload.detour_tolerance_pct,
            direct_distance_km=direct_distance,
            status=RequestStatus.PENDING,
        )

        session.add(request)
        session.flush()

        airport_lock = lock_manager.airport_lock(request.airport_code)

        with airport_lock:
            candidate = self._find_best_pool(session, request)

            if candidate is None:
                pool = RidePool(
                    airport_code=request.airport_code,
                    status=PoolStatus.OPEN,
                    capacity_seats=max(
                        self.default_capacity_seats,
                        request.seats_needed,
                    ),
                    capacity_luggage=max(
                        self.default_capacity_luggage,
                        request.luggage_units,
                    ),
                    origin_lat=request.airport_lat,
                    origin_lon=request.airport_lon,
                    route_distance_km=request.direct_distance_km,
                )

                session.add(pool)
                session.flush()

                request.pool_id = pool.id
                request.status = RequestStatus.ASSIGNED
                session.flush()
                self._recompute_pool_plan(session, pool)

            else:
                pool_lock = lock_manager.pool_lock(candidate.pool.id)

                with pool_lock:
                    request.pool_id = candidate.pool.id
                    request.status = RequestStatus.ASSIGNED
                    session.flush()
                    self._apply_candidate_plan(session, candidate)

        session.commit()
        session.refresh(request)
        return request

    # -----------------------------------
    # CANCEL REQUEST
    # -----------------------------------
    def cancel_request(self, session: Session, request_id: int) -> RideRequest:

        request = session.get(RideRequest, request_id)

        if request is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Request not found",
            )

        if request.status == RequestStatus.CANCELED:
            return request

        pool_id = request.pool_id

        if pool_id is not None:
            pool_lock = lock_manager.pool_lock(pool_id)

            with pool_lock:
                request.status = RequestStatus.CANCELED
                request.canceled_at = datetime.utcnow()
                session.flush()

                pool = session.get(RidePool, pool_id)
                if pool:
                    self._recompute_pool_plan(session, pool)
        else:
            request.status = RequestStatus.CANCELED
            request.canceled_at = datetime.utcnow()

        session.commit()
        session.refresh(request)
        return request

    # -----------------------------------
    # FIND BEST POOL
    # -----------------------------------
    def _find_best_pool(
        self,
        session: Session,
        request: RideRequest,
    ) -> CandidatePlan | None:

        stmt = (
            select(RidePool)
            .where(
                RidePool.airport_code == request.airport_code,
                RidePool.status == PoolStatus.OPEN,
            )
            .order_by(RidePool.created_at.asc())
        )

        pools = session.execute(stmt).scalars().all()

        best: CandidatePlan | None = None

        for pool in pools:
            plan = self._build_candidate_plan(session, pool, request)
            if plan is None:
                continue

            if best is None or (
                plan.incremental_distance_km
                < best.incremental_distance_km
            ):
                best = plan

        return best

    # -----------------------------------
    # BUILD CANDIDATE PLAN
    # -----------------------------------
    def _build_candidate_plan(
        self,
        session: Session,
        pool: RidePool,
        incoming_request: RideRequest,
    ) -> CandidatePlan | None:

        active_requests = self._active_pool_requests(session, pool.id)

        seats_used = sum(r.seats_needed for r in active_requests)
        luggage_used = sum(r.luggage_units for r in active_requests)

        if seats_used + incoming_request.seats_needed > pool.capacity_seats:
            return None

        if luggage_used + incoming_request.luggage_units > pool.capacity_luggage:
            return None

        combined = [*active_requests, incoming_request]

        stops = [
            (r.id, r.destination_lat, r.destination_lon)
            for r in combined
        ]

        best_order, total_distance = best_route_order(
            pool.origin_lat,
            pool.origin_lon,
            stops,
        )

        for item in combined:
            trip_distance = passenger_trip_distance(
                pool.origin_lat,
                pool.origin_lon,
                best_order,
                item.id,
            )

            max_allowed = item.direct_distance_km * (
                1 + item.detour_tolerance_pct / 100
            )

            if trip_distance > max_allowed + 1e-9:
                return None

        incremental = max(
            total_distance - pool.route_distance_km, 0.0
        )

        return CandidatePlan(
            pool=pool,
            order=best_order,
            total_distance_km=total_distance,
            incremental_distance_km=incremental,
        )

    # -----------------------------------
    def _apply_candidate_plan(
        self,
        session: Session,
        candidate: CandidatePlan,
    ) -> None:

        pool = candidate.pool
        pool.status = PoolStatus.OPEN
        pool.route_distance_km = candidate.total_distance_km
        self._apply_order_and_pricing(session, pool, candidate.order)

    # -----------------------------------
    def _recompute_pool_plan(
        self,
        session: Session,
        pool: RidePool,
    ) -> None:

        active_requests = self._active_pool_requests(session, pool.id)

        if not active_requests:
            pool.status = PoolStatus.CANCELED
            pool.route_distance_km = 0.0
            return
        pool.status = PoolStatus.OPEN

        stops = [
            (r.id, r.destination_lat, r.destination_lon)
            for r in active_requests
        ]

        best_order, total_distance = best_route_order(
            pool.origin_lat,
            pool.origin_lon,
            stops,
        )

        pool.route_distance_km = total_distance
        self._apply_order_and_pricing(session, pool, best_order)

    # -----------------------------------
    def _apply_order_and_pricing(
        self,
        session: Session,
        pool: RidePool,
        best_order: list[tuple[int, float, float]],
    ) -> None:

        if not best_order:
            return

        request_ids = [item[0] for item in best_order]

        stmt = select(RideRequest).where(
            RideRequest.id.in_(request_ids),
            RideRequest.status == RequestStatus.ASSIGNED,
        )

        request_map = {
            r.id: r for r in session.execute(stmt).scalars().all()
        }

        pool_size = len(request_ids)

        for idx, (request_id, _, _) in enumerate(best_order, start=1):
            item = request_map.get(request_id)
            if not item:
                continue

            item.stop_order = idx

            trip_distance = passenger_trip_distance(
                pool.origin_lat,
                pool.origin_lon,
                best_order,
                request_id,
            )

            item.assigned_fare = calculate_fare(
                route_distance_km=trip_distance,
                seats_needed=item.seats_needed,
                luggage_units=item.luggage_units,
                pool_size=pool_size,
            )

    # -----------------------------------
    def _active_pool_requests(
        self,
        session: Session,
        pool_id: int,
    ) -> list[RideRequest]:

        stmt = select(RideRequest).where(
            RideRequest.pool_id == pool_id,
            RideRequest.status == RequestStatus.ASSIGNED,
        )

        return session.execute(stmt).scalars().all()

    # -----------------------------------
    def list_pools(self, session: Session) -> list[dict]:

        pools = session.execute(
            select(RidePool).order_by(RidePool.created_at.desc())
        ).scalars().all()

        response: list[dict] = []

        for pool in pools:
            stmt = select(
                func.coalesce(func.sum(RideRequest.seats_needed), 0),
                func.coalesce(func.sum(RideRequest.luggage_units), 0),
                func.count(RideRequest.id),
            ).where(
                RideRequest.pool_id == pool.id,
                RideRequest.status == RequestStatus.ASSIGNED,
            )

            seats_used, luggage_used, active_requests = session.execute(stmt).one()

            response.append(
                {
                    "pool_id": pool.id,
                    "airport_code": pool.airport_code,
                    "status": pool.status.value,
                    "seats_used": int(seats_used or 0),
                    "seats_capacity": pool.capacity_seats,
                    "luggage_used": int(luggage_used or 0),
                    "luggage_capacity": pool.capacity_luggage,
                    "route_distance_km": round(pool.route_distance_km, 3),
                    "active_requests": int(active_requests or 0),
                }
            )

        return response


matching_service = MatchingService()
