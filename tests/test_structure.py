#!/usr/bin/env python3
"""Tests for the NSI building-structure lookup (enrich/structure.py).

Runs without network — the NSI read is monkeypatched. This file alone: ``pytest tests/test_structure.py``.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
import requests

from housing_label.enrich import structure as S


def test_classify_occupancy():
    assert S._classify("RES1-1SNB") == "single_family"
    assert S._classify("RES1-2SWB") == "single_family"
    assert S._classify("RES2") == "manufactured"
    assert S._classify("RES3A") == "multifamily"
    assert S._classify("RES3F") == "multifamily"
    assert S._classify("RES5") == "other_residential"
    assert S._classify("COM1") == "non_residential"
    assert S._classify("") == "non_residential"
    assert S._classify("AGR1") is None      # too often a farmhouse: FEMA's class decides


def test_units_for():
    assert S._units_for("RES3B", 12) == 12          # NSI resunits wins
    assert S._units_for("RES3C", None) == 7          # bin representative fallback
    assert S._units_for("RES1", None) is None        # no residential bin for RES1
    assert S._units_for("RES3B", "0") == 3           # zero/blank → bin fallback
    assert S._units_for("RES3A", 1) == 2             # one unit contradicts its class
    assert S._units_for("RES1-1SNB", 1) == 1
    assert S._units_for("RES3F", None) == 75         # 50+ units, size unknown
    assert S._units_for("RES3F", None, 300_000) == 400   # …or from its floor area
    assert S._units_for("RES3F", None, 2_000) == 50      # never below its own class


def _patch_nsi(monkeypatch, features):
    S._structure_at.cache_clear()
    monkeypatch.setattr(S, "_nsi_query", lambda *a: [f["properties"] for f in features])


def _feat(occ, resunits, story, x, y, sqft=1500, bt="W", yr=1990):
    return {"properties": {"occtype": occ, "resunits": resunits, "num_story": story,
                           "sqft": sqft, "bldgtype": bt, "med_yr_blt": yr,
                           "x": x, "y": y}}


def test_structure_for_point_multifamily(monkeypatch):
    # Two structures; the nearest to the query point is the RES3 building.
    feats = [_feat("RES1-1SNB", 1, 1, x=-87.700, y=41.900),      # far
             _feat("RES3B", 3, 4, x=-87.6531, y=41.9436, sqft=4600, bt="M")]  # near
    _patch_nsi(monkeypatch, feats)
    out = S.structure_for_point(41.9436, -87.6531)
    assert out["structure_type"] == "multifamily"
    assert out["num_units"] == 3
    assert out["stories"] == 4
    assert out["bldg_material"] == "masonry"
    assert out["source"] == "NSI 2026"


def test_cluster_of_mislabeled_res1_detects_multifamily(monkeypatch):
    """NSI models a garden-apartment complex as many identical single-family
    footprints (the Spruce Ridge case). The identical-footprint cluster is detected
    as multi-family with an *estimated* unit count and no (unreliable) shell."""
    # 10 RES1 structures all sharing the same 1332 sqft footprint, near the point.
    feats = [_feat("RES1-1SNB", 1, 1, x=-83.9288 + i * 1e-4, y=35.9373, sqft=1332)
             for i in range(10)]
    _patch_nsi(monkeypatch, feats)
    out = S.structure_for_point(35.9373, -83.9288)
    assert out["structure_type"] == "multifamily"
    assert out["detection"] == "nsi-cluster"
    assert out["units_confidence"] == "estimated"
    assert out["num_units"] == 10          # the 10 repeated (templated) footprints = the units
    assert out["bldg_material"] is None and out["stories"] is None   # shell unreliable


def test_res3_district_detects_multifamily_when_nearest_is_a_house(monkeypatch):
    """An apartment district where the nearest centroid is a single house is still
    detected as multi-family via the RES3-count signal, with an estimated count."""
    feats = [_feat("RES1-1SNB", 1, 1, x=-87.6531, y=41.9436, sqft=1500)]      # nearest house
    feats += [_feat("RES3D", None, 5, x=-87.6531 + (i + 1) * 2e-4, y=41.9436, sqft=9000)
              for i in range(16)]                                            # 16 RES3 → district
    _patch_nsi(monkeypatch, feats)
    out = S.structure_for_point(41.9436, -87.6531)
    assert out["structure_type"] == "multifamily"
    assert out["detection"] == "nsi-cluster"
    assert out["units_confidence"] == "estimated"
    assert out["num_units"] == 14                            # median RES3D bin (10–19 → 14)


def test_single_family_not_false_flagged(monkeypatch):
    """A normal single-family address — a house plus a few varied-footprint
    neighbors — stays single-family (no cluster, no RES3 district)."""
    feats = [_feat("RES1-1SNB", 1, 1, x=-83.90, y=35.90, sqft=1800),         # the house
             _feat("RES1-2SNB", 1, 2, x=-83.9002, y=35.9001, sqft=2400),
             _feat("RES1-1SNB", 1, 1, x=-83.8998, y=35.9002, sqft=1600)]
    _patch_nsi(monkeypatch, feats)
    out = S.structure_for_point(35.90, -83.90)
    assert out["structure_type"] == "single_family"
    assert out["detection"] == "nsi" and out["units_confidence"] == "detected"


def test_widens_box_when_narrow_query_has_no_usable_coords(monkeypatch):
    """The narrow box returns features but none with usable centroids; the wider box
    has a valid RES3. Detection must widen rather than give up (no false negative)."""
    S._structure_at.cache_clear()

    def fake_query(lat, lon, half):
        if half == S._BOX_DEG:
            return [{"occtype": "RES1", "x": None, "y": None}]          # present but unusable
        return [{"occtype": "RES3B", "resunits": 3, "num_story": 4,
                 "sqft": 4600, "bldgtype": "M", "x": lon, "y": lat}]    # valid in wide box
    monkeypatch.setattr(S, "_nsi_query", fake_query)
    out = S.structure_for_point(41.9436, -87.6531)
    assert out is not None
    assert out["structure_type"] == "multifamily" and out["num_units"] == 3


def test_structure_for_point_offline_and_empty(monkeypatch):
    # Offline never touches the network.
    assert S.structure_for_point(41.9, -87.6, allow_network=False) is None
    # No structures returned → None.
    _patch_nsi(monkeypatch, [])
    assert S.structure_for_point(41.9, -87.6) is None
    # Features present but all missing usable coordinates → None (no silent
    # mis-detection of the first feature).
    _patch_nsi(monkeypatch, [{"properties": {"occtype": "RES1", "x": None, "y": None}}])
    assert S.structure_for_point(41.9, -87.6) is None


def _packed_nsi(monkeypatch, tmp_path, buildings, status=206):
    """Serve ``buildings`` ((lon, lat, sqft, stories, year, units, occtype) each) from a packed
    file through the real reader; returns the byte ranges it asked for."""
    from scripts.build_nsi_2026 import STEPS, pack_tile
    tiles = {}
    for lon, lat, sqft, stories, year, units, occ in buildings:
        i, j = round((lon + 180) * S.STEPS_PER_DEG), round((lat + 90) * S.STEPS_PER_DEG)
        tiles.setdefault(S.tile_id(i // STEPS, j // STEPS), []).append(
            (i % STEPS, j % STEPS, sqft, stories, year, units, S.CODES["occtype"].index(occ),
             S.CODES["bldgtype"].index("M"), S.CODES["found_type"].index("B"), 1))
    blobs = [pack_tile(np.array(tiles[t], S.RECORD)) for t in sorted(tiles)]
    np.savez(tmp_path / "index.npz", tile=np.array(sorted(tiles), np.uint32),
             size=np.array([len(b) for b in blobs], np.uint32))
    monkeypatch.setattr(S, "NSI_INDEX", tmp_path / "index.npz")
    monkeypatch.setattr(S.utils, "retry_wait", lambda *a, **k: None)  # no back-off waits
    for cached in (S._structure_at, S._index, S._tile):
        cached.cache_clear()
    asked = []

    def get(url, headers, **_):
        first, last = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        asked.append((first, last))
        r = requests.Response()
        r.status_code, r._content = status, b"".join(blobs)[first:last + 1]
        return r

    monkeypatch.setattr(S.utils, "http_session", lambda: SimpleNamespace(get=get))
    return asked


@pytest.fixture
def forget_tiles():
    """The index and tiles are memoized: drop the test's before the next one runs."""
    yield
    for cached in (S._structure_at, S._index, S._tile):
        cached.cache_clear()


def test_reads_a_box_across_tile_edges(monkeypatch, tmp_path, forget_tiles):
    """A point near a tile corner needs its neighbors, and only what is in the box."""
    asked = _packed_nsi(monkeypatch, tmp_path, [
        (-90.0005, 35.0505, 1500, 1, 1975, 1, "RES1-1SNB"),    # just west of the edge
        (-89.9995, 35.0495, 90000, 5, 0, 212, "RES3F"),          # just south-east of it
        (-89.9900, 35.0505, 1500, 1, 1975, 1, "RES1-1SNB"),    # same tile row, out of the box
    ])
    found = {p["occtype"]: p for p in S._nsi_query(35.05, -90.0, 0.001)}
    assert set(found) == {"RES1-1SNB", "RES3F"} and len(asked) == 3
    house = found["RES1-1SNB"]
    assert abs(house["x"] + 90.0005) < 2e-6 and abs(house["y"] - 35.0505) < 2e-6
    assert (house["sqft"], house["num_story"], house["med_yr_blt"]) == (1500, 1, 1975)
    assert (house["bldgtype"], house["found_type"], house["source"]) == ("M", "B", "P")
    assert found["RES3F"]["med_yr_blt"] is None             # 0 = not recorded
    assert found["RES3F"]["resunits"] == 212
    S._nsi_query(35.05, -90.0, 0.001)
    assert len(asked) == 3, "a tile already read is not downloaded again"


def test_nsi_unavailable_raises_distinct_from_empty(monkeypatch, tmp_path, forget_tiles):
    """An unreadable file raises NSIUnavailable (not an empty result), so the caller can
    fall back to defaults *without* caching a degraded single-family label onto the
    coordinate. A place with no buildings still returns None, and asks for nothing."""
    here = [(-87.6531, 41.9436, 1500, 1, 1975, 1, "RES1-1SNB")]
    for status in (404, 200):       # gone; or the server ignored the range
        _packed_nsi(monkeypatch, tmp_path, here, status)
        with pytest.raises(S.NSIUnavailable):
            S.structure_for_point(41.9436, -87.6531)
    asked = _packed_nsi(monkeypatch, tmp_path, here)
    assert S.structure_for_point(41.9436, -87.6531)["sqft"] == 1500
    assert S.structure_for_point(45.0, -100.0) is None and len(asked) == 1


def test_bundled_index_covers_the_country():
    ids, offsets = S._index()
    assert len(ids) == len(offsets) - 1 and (np.diff(ids.astype(np.int64)) > 0).all()
    assert (np.diff(offsets) > 0).all()
    for lon, lat in ((-89.99, 35.13), (-157.85, 21.30), (-149.89, 61.21), (-77.03, 38.90)):
        assert S.tile_id(int((lon + 180) * S.TILES_PER_DEG), int((lat + 90) * S.TILES_PER_DEG)) in ids


def test_detected_multifamily_fires_caveat():
    """A resolved location detected as multi-family triggers the dense-housing
    caveat even when the caller didn't pass units > 1."""
    from types import SimpleNamespace
    from housing_label.simulate import house
    loc = SimpleNamespace(county_fips="17031", egrid_subregion="RFCW",
                          structure_type="multifamily", num_units=12)
    msg = " ".join(house._approx_caveats(loc, {"units": 1})).lower()
    assert "multi-unit building" in msg
    assert "12 units" in msg
    # NSI gave no usable material/stories here, so Resilience/Durability can't adjust:
    # the caveat prompts for those rather than over-claiming the full building context.
    assert "number of stories" in msg
    assert "single-family" in msg
    # With a usable material + height, it becomes the full building-context caveat.
    loc_full = SimpleNamespace(county_fips="17031", egrid_subregion="RFCW",
                               structure_type="multifamily", num_units=12,
                               bldg_material="concrete", stories=5)
    full = " ".join(house._approx_caveats(loc_full, {"units": 1})).lower()
    assert "single-family" not in full
    assert "12 units" in full


if __name__ == "__main__":
    import types
    mp = types.SimpleNamespace(setattr=lambda o, n, v: setattr(o, n, v))
    test_classify_occupancy()
    test_units_for()
    test_structure_for_point_multifamily(mp)
    test_structure_for_point_offline_and_empty(mp)
    test_detected_multifamily_fires_caveat()
    print("structure tests passed")
