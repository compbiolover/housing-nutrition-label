#!/usr/bin/env python3
"""Tests for the point-level noise refinement.

The Noise dimension scores the share of a CENSUS TRACT's residents exposed to
>=60 dB transportation noise — a population statistic. In a rural tract containing
one highway corridor, that exposure belongs to the homes beside the corridor and
every other parcel inherits it.

Census TIGER supplies the missing parcel-level fact: distance to the nearest primary
road, secondary road or railroad. What these tests defend is the discipline around
using it — the refinement may only ever IMPROVE a score, and only on positive
evidence.

Runs without network (the roads are bundled). This file alone: ``pytest tests/test_point_noise.py``.
"""

from __future__ import annotations

import pathlib
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import numpy as np
import pytest

_ROOT = pathlib.Path(__file__).resolve().parent.parent

from housing_label.enrich import road_noise as rn
from housing_label.data import noise as noise_data
from housing_label.simulate.location import Location
from housing_label.simulate.house import build_label_parts

# A quiet rural tract (below the national median) and a noisy one (above it).
QUIET_TRACT = "47123925302"      # 0.87% exposed -> scores 68.1 unrefined


def _sources(primary=None, secondary=None, rail=None):
    """A stubbed lookup result with the given distances in meters."""
    dist = {"primary": primary, "secondary": secondary, "rail": rail}
    within = [k for k, (_l, t) in rn._SOURCES.items()
              if dist[k] is not None and dist[k] <= t]
    return {"distances_m": dist,
            "thresholds_m": {k: t for k, (_l, t) in rn._SOURCES.items()},
            "within_threshold": within, "any_within_threshold": bool(within),
            "source": "test"}


# ── The lookup ───────────────────────────────────────────────────────────────
def test_local_roads_are_not_a_noise_source():
    """Every house in the country is on a local road, so including them would flag
    every parcel and the refinement would never fire. A local street also rarely
    clears 60 dB L_eq beyond its own right-of-way."""
    assert "local" not in rn._SOURCES
    assert set(rn._SOURCES) == {"primary", "secondary", "rail"}


def test_thresholds_are_attenuation_distances_not_hud_screening():
    """HUD's 1,000 ft / 3,000 ft screening distances decide when an assessment is
    required, not where noise is. At those distances almost every rural parcel sits
    near some state highway and nothing would ever resolve."""
    assert rn._SOURCES["primary"][1] == 300.0        # freeway, ~75-80 dBA at 15 m
    assert rn._SOURCES["secondary"][1] == 100.0      # arterial, ~65-70 dBA at 15 m
    assert rn._SOURCES["primary"][1] < 305.0         # below HUD's 1,000 ft
    assert rn._SOURCES["rail"][1] < 914.0            # below HUD's 3,000 ft


def test_search_box_is_wider_than_every_threshold():
    """So "nothing within the threshold" is a measured absence rather than an
    artifact of how far we looked."""
    assert rn._SEARCH_M > max(t for _l, t in rn._SOURCES.values())


@pytest.fixture
def packed(monkeypatch, tmp_path):
    """Serve (class, lon/lat vertices) lines through the real packer and reader."""
    from scripts import build_roads as B
    caches = (rn._sources_at, rn._tile, rn._packed)

    def serve(*lines):
        monkeypatch.setattr(B, "read_lines", lambda path: [
            (B.CODES[code], np.array(line, float)) for code, line in lines])
        with ThreadPoolExecutor(1) as pool:
            np.savez(tmp_path / "roads.npz", **B.pack(B.segments(None), pool))
        monkeypatch.setattr(rn, "ROADS_PATH", tmp_path / "roads.npz")
        for c in caches:
            c.cache_clear()
    yield serve
    for c in caches:
        c.cache_clear()


def test_distance_is_to_the_segment_not_its_vertices(packed):
    """TIGER puts few vertices on a long straight run, so a house beside the midpoint
    of a straight interstate could have looked hundreds of meters clear of it."""
    packed(("S1100", [[-84.4220, 35.5182], [-84.4220, 35.5382]]))
    out = rn.noise_sources_near(35.5282, -84.4230)      # nearest vertex: ~1.1 km
    assert 88 < out["distances_m"]["primary"] < 93
    assert out["within_threshold"] == ["primary"] and out["any_within_threshold"]


def test_a_line_is_found_from_every_tile_it_touches(packed):
    """One 60 km segment crosses tiles that hold neither of its ends, and a point just
    across a tile edge from a road must still see it."""
    packed(("R1011", [[-90.6, 35.1], [-89.9, 35.1]]), ("S1200", [[-90.001, 35.2], [-90.001, 35.21]]))
    assert rn.noise_sources_near(35.101, -90.3)["distances_m"]["rail"] == pytest.approx(111, abs=2)
    assert rn.noise_sources_near(35.205, -89.9995)["distances_m"]["secondary"] == pytest.approx(136, abs=3)


def test_separate_lines_are_not_joined_up(packed):
    """Two roads stored one after the other must not become a road between them."""
    packed(("S1200", [[-90.20, 35.05], [-90.20, 35.06]]), ("S1200", [[-90.05, 35.05], [-90.05, 35.06]]),
           ("S1100", [[-90.05, 35.06], [-90.05, 35.07]]))
    out = rn.noise_sources_near(35.055, -90.12)
    assert out["distances_m"] == {"primary": None, "secondary": None, "rail": None}
    assert not out["any_within_threshold"]


def test_a_road_published_under_two_names_is_stored_once():
    from scripts.build_roads import without_repeats
    a, b, c, d, e = [-90.0, 35.0], [-90.0, 35.1], [-90.1, 35.1], [-90.2, 35.1], [-90.3, 35.1]
    got = without_repeats([(1, np.array(line)) for line in
                           ([a, b, c, d], [e, d, c, b], [a, b], [c, d], [a, c])]
                          + [(2, np.array([a, b]))])
    # Kept: the first line whole, what the second adds to it, a new link, another class.
    # (b to c is also where the third line ends and the fourth starts: not a road there.)
    assert [(code, line.tolist()) for code, line in got] == [
        (1, [a, b, c, d]), (1, [e, d]), (1, [a, c]), (2, [a, b])]


def test_thinning_stays_within_its_tolerance():
    from scripts.build_roads import thin
    t = np.linspace(0, 1, 500)
    line = np.column_stack((-90 + 0.01 * t, 35 + 0.002 * np.sin(9 * t)))
    kept = thin(line)
    assert len(kept) < 60 and (kept[[0, -1]] == line[[0, -1]]).all()
    k = np.array([rn._M_PER_DEG_LAT * np.cos(np.radians(35)), rn._M_PER_DEG_LAT])
    x, y = (line * k).T
    a, b = kept[:-1] * k, kept[1:] * k
    off = [rn.segment_m(px, py, a[:, 0], a[:, 1], b[:, 0], b[:, 1]).min() for px, py in zip(x, y)]
    assert max(off) <= rn.THIN_M + 0.01


def test_bundled_roads_cover_the_country():
    """One point beside a known highway in each corner of the coverage."""
    for lat, lon in ((35.1465, -90.0300), (21.3069, -157.8400), (61.2176, -149.8300),
                     (38.8720, -77.0200), (18.4300, -66.0700)):
        d = rn.noise_sources_near(lat, lon)["distances_m"]
        assert d["primary"] is not None or d["secondary"] is not None, (lat, lon)
    assert rn.noise_sources_near(40.0, -40.0)["distances_m"]["primary"] is None     # open ocean


# ── The refinement ───────────────────────────────────────────────────────────
def _loc(tract=QUIET_TRACT):
    return Location(lat=35.5282, lon=-84.4230, state_fips="47", county_fips="47123",
                    county_name="Monroe", tract=tract, place_label="Monroe",
                    in_urban_area=False, climate_zone="4A", egrid_subregion=None,
                    egrid_factor=None, climate_projection=None, wildfire=None,
                    structure_type="single_family", num_units=1, notes=None)


def _noise(sources_result, tract=QUIET_TRACT):
    """Score with the road lookup stubbed to a given result."""
    with mock.patch("housing_label.enrich.road_noise.noise_sources_near",
                    return_value=sources_result):
        _cfg, _r, lbl = build_label_parts(location=_loc(tract), allow_network=False,
                                          value=250_000)
    dim = next(d for d in lbl["dimensions"] if d["key"] == "noise")
    return dim["score"], lbl["location_notes"].get("noise", "")


def test_a_parcel_clear_of_every_source_is_refined_upward():
    unrefined, _ = _noise(_sources(primary=10.0))
    refined, note = _noise(_sources(secondary=240.0))
    assert refined > unrefined
    assert refined == noise_data.QUIET_FLOOR_SCORE
    assert "refined to this parcel" in note


def test_a_source_within_its_threshold_blocks_the_refinement():
    unrefined = noise_data.noise_for_tract(QUIET_TRACT)["score"]
    for close in (_sources(primary=250.0), _sources(secondary=80.0),
                  _sources(rail=200.0)):
        score, note = _noise(close)
        assert score == unrefined, close["within_threshold"]
        assert "refined" not in note


def test_the_refinement_only_ever_improves():
    """It is a floor, not a replacement. A tract already quieter than the floor
    must not be dragged down to it."""
    quiet_floor = noise_data.QUIET_FLOOR_SCORE
    with mock.patch("housing_label.data.noise.noise_for_tract",
                    return_value={"score": 97.0, "pct_ge60db": 0.01,
                                  "geo_level": "tract", "label": "test"}):
        score, _ = _noise(_sources(secondary=900.0))
    assert score == 97.0 > quiet_floor


def test_a_noisy_tract_is_not_refined_even_when_no_road_is_near():
    """Above the national median the driver may be aviation, which is in the BTS
    map and invisible to TIGER. Declining is the fail-safe direction."""
    noisy = {"score": 30.0, "pct_ge60db": noise_data.MEDIAN_TRACT_PCT + 1.0,
             "geo_level": "tract", "label": "test"}
    with mock.patch("housing_label.data.noise.noise_for_tract", return_value=noisy):
        score, note = _noise(_sources(secondary=900.0))
    assert score == 30.0
    assert "refined" not in note


def test_the_floor_and_gate_track_the_score_curve():
    """Both are read off the curve's own anchors, so they cannot drift from the
    distribution they describe when the noise data is rebuilt."""
    assert noise_data.MEDIAN_TRACT_PCT == noise_data._PCT_XS[3]
    assert noise_data.QUIET_FLOOR_SCORE == noise_data._PCT_YS[1]
    assert noise_data.QUIET_FLOOR_SCORE < 100.0, "must not claim zero exposure"


def test_the_note_admits_what_the_check_cannot_see():
    _score, note = _noise(_sources(secondary=240.0))
    assert "aviation" in note.lower()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
