import pytest

from app.services.garages.geo import haversine_distance_m


def test_known_london_paris_distance() -> None:
    assert haversine_distance_m(51.5074, -0.1278, 48.8566, 2.3522) == pytest.approx(343_556, abs=1)


def test_distance_is_symmetric() -> None:
    assert haversine_distance_m(53.35, -6.26, 53.4, -6.3) == pytest.approx(
        haversine_distance_m(53.4, -6.3, 53.35, -6.26)
    )


def test_identical_points_have_zero_distance() -> None:
    assert haversine_distance_m(53.35, -6.26, 53.35, -6.26) == 0


def test_antipodal_points_are_finite() -> None:
    assert haversine_distance_m(0, 0, 0, 180) == pytest.approx(20_015_087, abs=1)
