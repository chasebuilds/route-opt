"""Great-circle distance and the matrix approximation used when no matrix is supplied.

This is an approximation: straight-line (haversine) distance times a circuity
factor, divided by a constant speed. There is no road network, no traffic and
no one-way streets.
"""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0088  # IUGG mean Earth radius


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def build_matrices(points: list[tuple[float, float]], speed_kmh: float = 40.0,
                   circuity: float = 1.3) -> tuple[list[list[float]], list[list[float]]]:
    """Return (distance km, travel minutes) for (lat, lon) points."""
    if speed_kmh <= 0:
        raise ValueError("speed_kmh must be positive")
    if circuity < 1:
        raise ValueError("circuity must be >= 1 (roads are never shorter than a straight line)")
    n = len(points)
    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = haversine_km(*points[i], *points[j]) * circuity
            dist[i][j] = dist[j][i] = d
    time = [[d / speed_kmh * 60.0 for d in row] for row in dist]
    return dist, time


def project(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Equirectangular projection to km around the centroid. Good enough for a city-sized sketch."""
    if not points:
        return []
    lat0 = sum(p[0] for p in points) / len(points)
    lon0 = sum(p[1] for p in points) / len(points)
    k = math.cos(math.radians(lat0))
    return [(EARTH_RADIUS_KM * math.radians(lon - lon0) * k, EARTH_RADIUS_KM * math.radians(lat - lat0))
            for lat, lon in points]
