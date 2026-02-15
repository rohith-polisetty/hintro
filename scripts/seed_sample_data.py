import asyncio

import httpx


SAMPLE_REQUESTS = [
    {
        "passenger_name": "Alice",
        "airport_code": "BLR",
        "airport_lat": 13.1986,
        "airport_lon": 77.7066,
        "destination_lat": 13.0358,
        "destination_lon": 77.5970,
        "seats_needed": 1,
        "luggage_units": 1,
        "detour_tolerance_pct": 30,
    },
    {
        "passenger_name": "Bob",
        "airport_code": "BLR",
        "airport_lat": 13.1986,
        "airport_lon": 77.7066,
        "destination_lat": 13.0622,
        "destination_lon": 77.5806,
        "seats_needed": 1,
        "luggage_units": 2,
        "detour_tolerance_pct": 25,
    },
    {
        "passenger_name": "Charlie",
        "airport_code": "BLR",
        "airport_lat": 13.1986,
        "airport_lon": 77.7066,
        "destination_lat": 12.9716,
        "destination_lon": 77.5946,
        "seats_needed": 1,
        "luggage_units": 1,
        "detour_tolerance_pct": 35,
    },
]


async def seed() -> None:
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000") as client:
        for item in SAMPLE_REQUESTS:
            resp = await client.post("/api/v1/requests", json=item)
            print(resp.status_code, resp.json())
        pools = await client.get("/api/v1/pools")
        print("Pools:", pools.json())


if __name__ == "__main__":
    asyncio.run(seed())
