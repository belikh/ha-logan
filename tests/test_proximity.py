"""Tests for WGS84 spatial proximity and geometry helpers."""

import math
from typing import Any

import pytest

from custom_components.logan.proximity import (
    bbox_envelope,
    bbox_envelope_str,
    count_nearby,
    feature_centroid,
    haversine_km,
)


def test_haversine_km_zero_and_known_distance() -> None:
    assert haversine_km(-27.6389, 153.1095, -27.6389, 153.1095) == 0.0
    # Logan Central to Brisbane CBD is roughly 20 km.
    dist = haversine_km(-27.6389, 153.1095, -27.4698, 153.0251)
    assert 18.0 < dist < 23.0


def test_haversine_antipodal_clamped_no_domain_error() -> None:
    dist = haversine_km(0.0, 0.0, 0.0, 180.0)
    assert math.isclose(dist, 20015.114, rel_tol=1e-3)


def test_feature_centroid_arcgis_geometries() -> None:
    assert feature_centroid({"x": 153.1, "y": -27.6}) == (-27.6, 153.1)
    assert feature_centroid({"x": True, "y": -27.6}) is None
    assert feature_centroid({"x": float("nan"), "y": -27.6}) is None
    assert feature_centroid({"points": [[153.0, -27.0], [153.2, -27.4]]}) == (
        pytest.approx(-27.2),
        pytest.approx(153.1),
    )
    assert feature_centroid({"paths": [[[153.0, -27.0], [153.2, -27.2]]]}) == (
        pytest.approx(-27.1),
        pytest.approx(153.1),
    )
    assert feature_centroid(
        {"rings": [[[153.0, -27.0], [153.2, -27.0], [153.2, -27.2], [153.0, -27.2]]]}
    ) == (pytest.approx(-27.1), pytest.approx(153.1))


def test_feature_centroid_geojson_geometries() -> None:
    assert feature_centroid({"type": "Point", "coordinates": [153.1, -27.6]}) == (
        -27.6,
        153.1,
    )
    assert feature_centroid({"type": "Point", "coordinates": [153.1]}) is None
    assert feature_centroid(
        {
            "type": "Polygon",
            "coordinates": [
                [[153.0, -27.0], [153.4, -27.0], [153.4, -27.4], [153.0, -27.4]]
            ],
        }
    ) == (pytest.approx(-27.2), pytest.approx(153.2))
    assert feature_centroid({}) is None
    assert feature_centroid(None) is None
    assert feature_centroid({"type": "Unknown", "coordinates": []}) is None


def test_bbox_envelope_scales_longitude_by_cos_lat() -> None:
    xmin, ymin, xmax, ymax = bbox_envelope(-27.6389, 153.1095, 5.0)
    dlat = ymax - ymin
    dlon = xmax - xmin
    assert dlon > dlat
    env_str = bbox_envelope_str(-27.6389, 153.1095, 5.0)
    parts = env_str.split(",")
    assert len(parts) == 4
    assert all(float(p) for p in parts)


def test_count_nearby_filters_sorts_and_limits() -> None:
    features: list[dict[str, Any]] = [
        {"geometry": {"x": 153.15, "y": -27.65}, "attributes": {"id": "mid"}},
        {"geometry": {"x": 153.11, "y": -27.64}, "attributes": {"id": "near"}},
        {"geometry": {"x": 154.0, "y": -28.0}, "attributes": {"id": "far"}},
        {"geometry": None, "attributes": {"id": "none"}},
    ]
    res = count_nearby(features, latitude=-27.6389, longitude=153.1095, radius_km=10.0)
    assert [r["id"] for r in res] == ["near", "mid"]
    assert res[0]["distance_km"] < res[1]["distance_km"]
    limited = count_nearby(
        features, latitude=-27.6389, longitude=153.1095, radius_km=10.0, limit=1
    )
    assert [r["id"] for r in limited] == ["near"]
