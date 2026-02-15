from datetime import datetime

from app.core.config import settings


def is_peak_hour(now: datetime) -> bool:
    return 7 <= now.hour <= 10 or 17 <= now.hour <= 21


def calculate_fare(
    route_distance_km: float,
    seats_needed: int,
    luggage_units: int,
    pool_size: int,
    now: datetime | None = None,
) -> float:
    ts = now or datetime.utcnow()
    peak_mult = settings.peak_hour_multiplier if is_peak_hour(ts) else 1.0
    shared_discount = max(0.6, 1.0 - (pool_size - 1) * 0.12)
    raw = (
        settings.base_fare
        + (route_distance_km * settings.per_km_rate)
        + (luggage_units * settings.luggage_fee)
    ) * settings.congestion_multiplier * peak_mult
    return round((raw * seats_needed * shared_discount), 2)
