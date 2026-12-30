#!/usr/bin/env python3
"""Tests for the USA Structures footprint lookup (enrich/footprint.py).

Pure/offline — the geodesic helpers are exercised directly and the network path is
only checked for its graceful fallbacks (no live call). This file alone: ``pytest tests/test_footprint.py``..
"""

from __future__ import annotations

from housing_label.enrich import footprint as fp


def test_haversine_one_degree_latitude():
    # 1° of latitude ≈ 111 km anywhere.
    assert 110_000 < fp._haversine_m(0, 0, 0, 1) < 112_000


def test_ring_perimeter_square_near_equator():
    # A 0.01° square near the equator has ~1.11 km sides → ~4.44 km perimeter.
    ring = [[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]
    assert 4_300 < fp._ring_perimeter_m(ring) < 4_500


def test_ring_perimeter_closes_an_unclosed_ring():
    closed = [[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]
    unclosed = [[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01]]
    assert abs(fp._ring_perimeter_m(closed) - fp._ring_perimeter_m(unclosed)) < 1.0


def test_ring_area_ranks_outer_boundary_over_hole():
    outer = [[0, 0], [0.02, 0], [0.02, 0.02], [0, 0.02], [0, 0]]
    hole = [[0.005, 0.005], [0.006, 0.005], [0.006, 0.006], [0.005, 0.006], [0.005, 0.005]]
    assert fp._ring_area_deg2(outer) > fp._ring_area_deg2(hole)


def _feat(area, dlat, outbldg="N"):
    return {"attributes": {"SQMETERS": area, "OUTBLDG": outbldg,
                           "LONGITUDE": -84.0, "LATITUDE": 35.0 + dlat,
                           "OCC_CLS": "Residential"}}


def test_select_prefers_area_match_over_nearest():
    lat, lon = 35.0, -84.0
    a = _feat(208, 0.00027)    # ~30 m away, matches the expected footprint
    b = _feat(307, 0.000135)   # ~15 m away (nearer) but wrong area
    assert fp._select_building([a, b], lat, lon, 203) is a   # area hint wins
    assert fp._select_building([a, b], lat, lon, None) is b   # no hint → nearest


def test_area_tie_broken_by_distance_deterministically():
    lat, lon = 35.0, -84.0
    near = _feat(200, 0.00009)   # ~10 m away, |200-203| = 3
    far = _feat(206, 0.0003)     # ~33 m away, |206-203| = 3 (same area delta)
    # Equal area delta → nearer centroid wins, regardless of return order.
    assert fp._select_building([far, near], lat, lon, 203) is near
    assert fp._select_building([near, far], lat, lon, 203) is near


def test_select_skips_outbuildings_and_too_far():
    lat, lon = 35.0, -84.0
    shed = _feat(50, 0.00001, outbldg="Y")   # very near but an outbuilding
    far = _feat(205, 0.001)                  # matches area but ~111 m away
    home = _feat(210, 0.0002)                # ~22 m — the real home
    assert fp._select_building([shed, far, home], lat, lon, 203) is home


def test_select_tolerates_bad_attribute_values():
    lat, lon = 35.0, -84.0
    junk = {"attributes": {"SQMETERS": "oops", "OUTBLDG": "N",
                           "LONGITUDE": None, "LATITUDE": float("nan")}}
    good = _feat(205, 0.0002)
    assert fp._select_building([junk, good], lat, lon, 203) is good
    assert fp._select_building([junk], lat, lon, 203) is None


def test_offline_returns_none():
    assert fp.footprint_for_point(38.9, -77.0, allow_network=False) is None


def test_bad_coords_return_none():
    assert fp.footprint_for_point(None, None) is None
    assert fp.footprint_for_point(float("nan"), -77.0) is None
    assert fp.footprint_for_point(float("inf"), -77.0) is None


def test_only_the_building_the_point_is_inside_is_called_apartments(monkeypatch):
    """The nearest building is often a neighbor, so it says nothing about the type."""
    apartments = fp._compact({"attributes": {**_feat(900, 0.0001)["attributes"],
                                             "PRIM_OCC": "Multi - Family Dwelling"},
                              "geometry": {"rings": [[[0, 0], [0, 1], [1, 1], [0, 0]]]}})
    for inside, want in ((True, True), (False, False)):
        monkeypatch.setattr(fp, "_candidates_at",
                            lambda *_: (apartments, []) if inside else (None, [apartments]))
        fp._footprint_at.cache_clear()
        assert fp.footprint_for_point(35.0, -84.0)["multifamily"] is want
    fp._footprint_at.cache_clear()
