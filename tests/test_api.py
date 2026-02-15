import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import models  # noqa: F401
from app.db.session import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def payload(name: str, d_lat: float, d_lon: float) -> dict:
    return {
        "passenger_name": name,
        "airport_code": "BLR",
        "airport_lat": 13.1986,
        "airport_lon": 77.7066,
        "destination_lat": d_lat,
        "destination_lon": d_lon,
        "seats_needed": 1,
        "luggage_units": 1,
        "detour_tolerance_pct": 40,
    }


@pytest.mark.asyncio
async def test_request_assignment_and_pool_listing():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.post("/api/v1/requests", json=payload("A", 13.0358, 77.5970))
        r2 = await client.post("/api/v1/requests", json=payload("B", 13.0622, 77.5806))
        assert r1.status_code == 200
        assert r2.status_code == 200
        pools = await client.get("/api/v1/pools")
        assert pools.status_code == 200
        assert len(pools.json()["pools"]) >= 1


@pytest.mark.asyncio
async def test_concurrent_requests_and_cancellation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        async def create(i: int):
            return await client.post(
                "/api/v1/requests",
                json=payload(f"Rider-{i}", 12.9 + (i * 0.01), 77.5 + (i * 0.01)),
            )

        create_responses = await asyncio.gather(*(create(i) for i in range(12)))
        assert all(item.status_code == 200 for item in create_responses)
        ids = [item.json()["request_id"] for item in create_responses]

        async def cancel(request_id: int):
            return await client.post(f"/api/v1/requests/{request_id}/cancel")

        cancel_responses = await asyncio.gather(*(cancel(i) for i in ids[:5]))
        assert all(item.status_code == 200 for item in cancel_responses)

        pools = await client.get("/api/v1/pools")
        assert pools.status_code == 200


@pytest.mark.asyncio
async def test_pool_status_consistent_with_active_requests():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        create_resp = await client.post("/api/v1/requests", json=payload("Solo", 13.0358, 77.5970))
        assert create_resp.status_code == 200
        req_id = create_resp.json()["request_id"]

        cancel_resp = await client.post(f"/api/v1/requests/{req_id}/cancel")
        assert cancel_resp.status_code == 200

        create_again = await client.post("/api/v1/requests", json=payload("Solo-2", 13.0450, 77.6060))
        assert create_again.status_code == 200

        pools_resp = await client.get("/api/v1/pools")
        assert pools_resp.status_code == 200

        pools = pools_resp.json()["pools"]
        for pool in pools:
            if pool["active_requests"] > 0:
                assert pool["status"] == "OPEN"
                assert pool["route_distance_km"] > 0
