import math
from collections.abc import Iterable
from itertools import permutations

Stop = tuple[int, float, float]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_km * c


def route_distance_km(start_lat: float, start_lon: float, stops: list[Stop]) -> float:
    if not stops:
        return 0.0
    total = 0.0
    current_lat, current_lon = start_lat, start_lon
    for _, lat, lon in stops:
        total += haversine_km(current_lat, current_lon, lat, lon)
        current_lat, current_lon = lat, lon
    return total


def best_route_order(
    start_lat: float,
    start_lon: float,
    stops: Iterable[Stop],
) -> tuple[list[Stop], float]:
    stops_list = list(stops)
    if not stops_list:
        return [], 0.0

    best_order = stops_list
    best_distance = route_distance_km(start_lat, start_lon, stops_list)
    # Capacity is small in pooling cabs, so brute force permutation is safe here.
    for candidate in permutations(stops_list):
        candidate_list = list(candidate)
        dist = route_distance_km(start_lat, start_lon, candidate_list)
        if dist < best_distance:
            best_distance = dist
            best_order = candidate_list
    return best_order, best_distance


def passenger_trip_distance(
    start_lat: float,
    start_lon: float,
    order: list[Stop],
    destination_stop_id: int,
) -> float:
    current_lat, current_lon = start_lat, start_lon
    traveled = 0.0
    for stop_id, lat, lon in order:
        traveled += haversine_km(current_lat, current_lon, lat, lon)
        current_lat, current_lon = lat, lon
        if stop_id == destination_stop_id:
            return traveled
    return traveled
