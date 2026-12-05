import math

import pytest

from route_opt.geo import EARTH_RADIUS_KM, build_matrices, haversine_km, project

DEG_KM = 2 * math.pi * EARTH_RADIUS_KM / 360  # 111.195 km


def test_zero_distance():
    assert haversine_km(37.2, -101.4, 37.2, -101.4) == 0.0


def test_one_degree_longitude_on_equator():
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.195, abs=1e-3)


def test_one_degree_latitude_on_meridian():
    assert haversine_km(0, 0, 1, 0) == pytest.approx(DEG_KM, rel=1e-12)


def test_quarter_circumference():
    assert haversine_km(0, 0, 0, 90) == pytest.approx(math.pi * EARTH_RADIUS_KM / 2, rel=1e-12)


def test_antipodes_are_half_circumference():
    assert haversine_km(10, 20, -10, -160) == pytest.approx(math.pi * EARTH_RADIUS_KM, rel=1e-6)


def test_longitude_shrinks_with_latitude():
    # at 60 degrees latitude a degree of longitude is about half as long (small-angle check)
    d = haversine_km(60, 0, 60, 0.01)
    assert d == pytest.approx(DEG_KM * 0.01 * 0.5, rel=1e-4)


def test_symmetric():
    a = haversine_km(37.21, -101.43, 37.18, -101.36)
    b = haversine_km(37.18, -101.36, 37.21, -101.43)
    assert a == pytest.approx(b)


def test_matrix_applies_circuity_and_speed():
    dist, time = build_matrices([(0, 0), (0, 1)], speed_kmh=60, circuity=1.5)
    assert dist[0][1] == pytest.approx(111.195 * 1.5, abs=1e-2)
    assert time[0][1] == pytest.approx(dist[0][1], rel=1e-12)  # 60 km/h: minutes == km
    assert dist[0][0] == 0 and dist[1][0] == dist[0][1]


@pytest.mark.parametrize("speed,circ", [(0, 1.3), (-5, 1.3), (40, 0.9)])
def test_matrix_rejects_bad_settings(speed, circ):
    with pytest.raises(ValueError):
        build_matrices([(0, 0), (0, 1)], speed, circ)


def test_triangle_inequality_holds():
    pts = [(37.2, -101.4), (37.25, -101.35), (37.1, -101.5), (37.3, -101.6)]
    dist, _ = build_matrices(pts)
    for i in range(4):
        for j in range(4):
            for k in range(4):
                assert dist[i][k] <= dist[i][j] + dist[j][k] + 1e-9


def test_project_centres_and_scales():
    xy = project([(0, -1), (0, 1)])
    assert xy[0][0] == pytest.approx(-DEG_KM) and xy[1][0] == pytest.approx(DEG_KM)
    assert project([]) == []
