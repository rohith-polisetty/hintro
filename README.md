# Smart Airport Ride Pooling Backend (FastAPI)

Production-style backend that pools airport passengers into shared cabs with seat/luggage constraints, detour tolerance, route optimization, dynamic pricing, and real-time cancellation support.

## Tech Stack

- Python 3.11+
- FastAPI
- SQLAlchemy ORM
- SQLite (local runnable)
- Pytest + HTTPX for tests

## Features Implemented

- Passenger request creation and smart pool assignment
- Shared pool matching with:
  - Seat capacity checks
  - Luggage capacity checks
  - Detour tolerance constraints per passenger
  - Route optimization by shortest stop ordering
- Real-time cancellation with route/fare recomputation
- Concurrency-safe critical sections (pooling + cancellation) using lock manager
- Pool lifecycle consistency:
  - `active_requests == 0` => `CANCELED`
  - `active_requests > 0` => `OPEN`
- Database schema + indexes
- OpenAPI docs at `/docs`

## Run Locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts/init_db.py
uvicorn app.main:app --reload
```

Alternative entrypoint:

```bash
uvicorn main:app --reload
```

Open:

- Swagger: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/health`

Optional sample data:

```bash
python scripts/seed_sample_data.py
```

## API Endpoints

- `POST /api/v1/requests`
  - Create passenger ride request and assign to a pool
- `POST /api/v1/requests/{request_id}/cancel`
  - Cancel a request and recompute pool route/pricing
- `GET /api/v1/pools`
  - List pool summaries and utilization
- `GET /health`
  - Service health

## Concurrency Handling Strategy

- `LockManager` maintains:
  - `airport_lock(airport_code)`: serializes matching decisions per airport
  - `pool_lock(pool_id)`: serializes modifications of a specific pool
- Critical updates are done under lock + DB transaction:
  - Request creation + assignment
  - Cancellation + recomputation
- This prevents race conditions like overbooking seats/luggage and inconsistent stop orders.

## DSA Approach + Complexity

### Core Algorithm

For each incoming request:

1. Fetch open pools for same airport.
2. For each candidate pool:
   - Reject if seat/luggage constraints fail.
   - Build stops = existing assigned requests + incoming request.
   - Compute best stop order via permutation search (small cab capacity).
   - Validate each passenger detour tolerance against route.
3. Pick pool with minimum incremental route distance.
4. If none valid, create new pool.

### Complexity

Let:

- `P` = number of open pools at airport
- `k` = passengers in a pool (small bounded by cab capacity, e.g., <= 4/6)

Per request:

- Candidate evaluation per pool: `O(k! * k)` (permutation route check)
- Across pools: `O(P * k! * k)`

Given small `k`, this is practical and yields high-quality routing decisions.

## Low-Level Design (LLD)

### Main Classes / Modules

- `MatchingService` (`app/services/matching.py`)
  - Orchestrates matching, constraints, assignment, cancellation recompute
- `LockManager` (`app/services/matching.py`)
  - Provides concurrency locks by airport and pool
- `geo` utilities (`app/services/geo.py`)
  - Haversine distance, route scoring, passenger trip distance
- `pricing` service (`app/services/pricing.py`)
  - Dynamic fare formula
- SQLAlchemy models (`app/db/models.py`)
  - `RidePool`, `RideRequest`
- API layer (`app/api/routes.py`)
  - Request/response orchestration

### Patterns Used

- Service layer pattern (`MatchingService`, `pricing`, `geo`)
- Strategy-style pluggable scoring (matching can swap heuristics)
- Repository-like separation via model + query boundaries in service
- Dependency Injection via FastAPI (`get_db_session`)

### Class Diagram (Mermaid)

```mermaid
classDiagram
    class RidePool {
      +int id
      +string airport_code
      +PoolStatus status
      +int capacity_seats
      +int capacity_luggage
      +float origin_lat
      +float origin_lon
      +float route_distance_km
    }

    class RideRequest {
      +int id
      +string passenger_name
      +string airport_code
      +float destination_lat
      +float destination_lon
      +int seats_needed
      +int luggage_units
      +float detour_tolerance_pct
      +float direct_distance_km
      +float assigned_fare
      +int stop_order
      +RequestStatus status
      +int pool_id
    }

    class MatchingService {
      +create_and_assign_request()
      +cancel_request()
      +list_pools()
    }

    class LockManager {
      +airport_lock()
      +pool_lock()
    }

    RidePool "1" --> "*" RideRequest : contains
    MatchingService --> LockManager
    MatchingService --> RidePool
    MatchingService --> RideRequest
```

## High-Level Architecture (HLD)

```mermaid
flowchart LR
    A[Client / Mobile App] --> B[FastAPI API Layer]
    B --> C[MatchingService]
    C --> D[Geo + Route Optimizer]
    C --> E[Pricing Service]
    C --> F[LockManager]
    C --> G[(SQLite / SQL DB)]
```

Scale-out path for 10k concurrent users / 100 RPS:

- Run multiple API instances behind load balancer
- Move locks to distributed lock (Redis)
- Use PostgreSQL with proper pooling + read replicas
- Use async queue for heavy recomputations and analytics

## Database Schema + Indexing

### Tables

- `ride_pools`
  - pool metadata and capacities
- `ride_requests`
  - passenger requests, assignments, fares, stop order, status

### Indexes

- `ride_pools`:
  - `(airport_code, status, created_at)` for quick candidate pool lookup
- `ride_requests`:
  - `(airport_code, status, created_at)` for request scanning
  - `(pool_id, status)` for active pool member scans
  - `pool_id` + status indexes for cancellation/recompute paths

## Dynamic Pricing Formula

Implemented in `app/services/pricing.py`.

For passenger `i`:

`fare_i = (base_fare + trip_km_i * per_km + luggage_i * luggage_fee) * congestion_multiplier * peak_multiplier * shared_discount(pool_size)`

Where:

- `peak_multiplier = 1.25` during peak windows (7-10, 17-21 UTC)
- `shared_discount = max(0.6, 1 - 0.12 * (pool_size - 1))`
- Larger pool => stronger discount (bounded at 40% minimum payable factor)

## Performance Notes

- Matching is bounded by small cab capacities; brute-force ordering is acceptable.
- Critical indexes reduce hot path query time.
- Lock granularity is scoped to airport/pool to reduce contention.
- Latency target (<300ms) is feasible for moderate `P` and bounded `k`.

## Tests

Run:

```bash
pytest -q
```

Current coverage includes:

- Request assignment and pool listing
- Concurrent request creation and cancellation workflow
- Regression: pool status remains `OPEN` whenever active requests exist

Current test result:

- `3 passed`

## Assumptions

- All rides are airport-origin drop-only pooling trips.
- Cab capacity defaults to 4 seats / 8 luggage units.
- SQLite is for local/dev; production should use PostgreSQL + distributed locks.

## Important Files

- `app/main.py`
- `app/api/routes.py`
- `app/services/matching.py`
- `app/services/geo.py`
- `app/services/pricing.py`
- `app/db/models.py`
- `scripts/init_db.py`
- `scripts/seed_sample_data.py`
- `tests/test_api.py`
- `main.py`
- `.gitignore`
