#!/usr/bin/env python3
"""Tests for the parcel → public-water-system join, and what it now decides.

Water Quality scores EPA SDWIS compliance, which is a property of a **community
water system**. The project joined it to a parcel by COUNTY, which broadcasts a
county aggregate onto every home in it — including homes on a private well that
are on no system at all. Until now the only way to say so was for the owner to
tell us. EPA's service-area boundaries supply the missing join.

The behavior these tests pin is mostly about what happens when the answer is
*not* clean: no lookup must not read as "this house is on a well", and a stated source must always beat a detected one.

Runs without network (the boundaries are bundled). This file alone: ``pytest tests/test_water_system.py``.
"""

from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

_ROOT = pathlib.Path(__file__).resolve().parent.parent

from housing_label.enrich import water_system as ws_mod
from housing_label.simulate.location import Location, resolve_location
from housing_label.simulate.dimensions import resolve_water_source
from housing_label.simulate.house import build_label_parts
from scripts import build_water_areas as build

_SERVED = {"status": "served", "pwsid": "TN0000450",
           "name": "MEMPHIS LIGHT, GAS, & WATER", "population_served": 659500,
           "provenance": "State Agency", "source": "EPA"}
_OUTSIDE = {"status": "outside", "pwsid": None, "name": None,
            "population_served": None, "provenance": None, "source": "EPA"}


def _loc(water_system):
    return Location(lat=35.53, lon=-84.42, state_fips="47", county_fips="47123",
                    county_name="Monroe", tract=None, place_label="Monroe",
                    in_urban_area=False, climate_zone="4A", egrid_subregion=None,
                    egrid_factor=None, climate_projection=None, wildfire=None,
                    structure_type="single_family", num_units=1,
                    water_system=water_system, notes=None)


def _label(water_system, **kw):
    _cfg, _r, lbl = build_label_parts(location=_loc(water_system), allow_network=False,
                                      value=237_300, **kw)
    return lbl


def _water(lbl):
    return next(d["score"] for d in lbl["dimensions"] if d["key"] == "water")


# ── The lookup itself ────────────────────────────────────────────────────────
@pytest.fixture
def areas(monkeypatch, tmp_path):
    """Serve (attributes, rings) boundaries through the real packer and reader."""
    caches = (ws_mod._system_at, ws_mod._rings, ws_mod._areas)

    def serve(*features):
        page = tmp_path / "page.json"
        page.write_text(json.dumps({"features": [
            {"attributes": {"PWS_Name": "", "Population_Served_Count": None, **attrs},
             "geometry": {"rings": rings}} for attrs, rings in features]}))
        np.savez(tmp_path / "areas.npz", **build.columns(build.pack_page(page)[1]))
        monkeypatch.setattr(ws_mod, "AREAS_PATH", tmp_path / "areas.npz")
        for c in caches:
            c.cache_clear()
    yield serve
    for c in caches:
        c.cache_clear()


def _box(west, south, east, north):
    return [[west, south], [west, north], [east, north], [east, south], [west, south]]


def test_non_community_systems_are_left_out(areas):
    """SDWIS community-system compliance does not describe a campground's or a
    school's own well, and living inside its footprint is not being served by it."""
    assert build.is_community({"Service_Area_Type": "Residential Area"}) is True
    assert build.is_community({"Service_Area_Type": None}) is True
    for kind in ("Non-Community", "Transient Non-Community", "Other Non-transient Area"):
        assert build.is_community({"Service_Area_Type": kind}) is False, kind
    areas(({"PWSID": "TOWN"}, [_box(-89.1, 35.0, -89.0, 35.1)]),
          ({"PWSID": "CAMP", "Service_Area_Type": "Other Transient Area"}, [_box(-88.1, 35.0, -88.0, 35.1)]))
    assert ws_mod.water_system_for_point(35.05, -89.05)["pwsid"] == "TOWN"
    assert ws_mod.water_system_for_point(35.05, -88.05)["status"] == "outside"


def test_overlapping_areas_pick_the_larger_system(areas):
    """A wholesaler's area can sit over a retailer's; the system serving the most
    people is the likelier provider at a dwelling."""
    box = [_box(-89.1, 35.0, -89.0, 35.1)]
    areas(({"PWSID": "SMALL", "Population_Served_Count": 200}, box),
          ({"PWSID": "BIG", "PWS_Name": "CAÑON CITY", "Population_Served_Count": 90_000,
            "Model_Method": "Random Forest"}, box), ({"PWSID": "UNKNOWN"}, box))
    out = ws_mod.water_system_for_point(35.05, -89.05)
    assert (out["status"], out["pwsid"], out["name"]) == ("served", "BIG", "CAÑON CITY")
    assert out["population_served"] == 90_000
    assert out["provenance"] == "EPA-modeled (Random Forest)"


def test_holes_second_parts_and_corners_of_the_box(areas):
    """A town inside a district it is not part of, a system in two pieces, and a point
    inside a boundary's box but not the boundary."""
    areas(({"PWSID": "RING"}, [_box(-89.10, 35.0, -89.0, 35.1), _box(-89.07, 35.03, -89.03, 35.07),
                               _box(-88.90, 35.0, -88.8, 35.1)]),
          ({"PWSID": "WEDGE"}, [[[-87.0, 35.0], [-87.0, 35.1], [-86.9, 35.0], [-87.0, 35.0]]]))
    at = lambda lat, lon: ws_mod.water_system_for_point(lat, lon)["pwsid"]  # noqa: E731
    assert at(35.01, -89.05) == at(35.05, -89.09) == at(35.05, -88.85) == "RING"
    assert at(35.05, -89.05) is None, "in the hole"
    assert at(35.05, -88.95) is None, "between the two pieces"
    assert at(35.02, -86.98) == "WEDGE" and at(35.09, -86.91) is None


def test_a_system_too_small_to_thin_is_kept(areas):
    """A 3 m strip thins to a line, and a line holds no homes."""
    areas(({"PWSID": "TINY"}, [_box(-89.00004, 35.0, -89.0, 35.001)]))
    assert ws_mod.water_system_for_point(35.0005, -89.00002)["pwsid"] == "TINY"


def test_the_bundled_boundaries_answer_known_places():
    memphis = ws_mod.water_system_for_point(35.1495, -90.049)
    assert memphis["status"] == "served" and memphis["pwsid"] == "TN0000450"
    assert ws_mod.water_system_for_point(40.0, -40.0)["status"] == "outside"    # open ocean
    assert len(ws_mod._areas()["pwsid"]) > 44_000
    assert "Copyright (c) 2025 US EPA" in (
        ws_mod.AREAS_PATH.parent / "water_areas_license.txt").read_text()


# ── What it decides ──────────────────────────────────────────────────────────
def test_stated_source_always_beats_detection():
    """The owner knows, and EPA is explicit that the layer cannot confirm service
    by address. Both directions."""
    cfg_well = {"water_source": "well"}
    cfg_public = {"water_source": "public"}
    assert resolve_water_source(cfg_well, _loc(_SERVED)) == "well"
    assert resolve_water_source(cfg_public, _loc(_OUTSIDE)) == "public"


def test_detection_fills_an_unstated_source():
    assert resolve_water_source({}, _loc(_OUTSIDE)) == "well"
    assert resolve_water_source({}, _loc(_SERVED)) == "public"


def test_unknown_detection_resolves_to_public():
    """No water_system means no lookup was made. That is NOT "outside", and must not unscore Water Quality — it resolves to the
    pre-detection behavior."""
    assert resolve_water_source({}, _loc(None)) == "public"
    assert resolve_water_source({}, None) == "public"


def test_detection_works_offline():
    """The boundaries are bundled, so an offline batch run detects a well as a live
    label does."""
    geo = {"county_fips": "47157", "state_fips": "47"}
    served = resolve_location(lat=35.1495, lon=-90.049, allow_network=False, geography=geo)
    assert served.water_system["pwsid"] == "TN0000450"


def test_a_detected_well_leaves_water_quality_unscored():
    outside, served = _label(_OUTSIDE), _label(_SERVED)
    assert _water(outside) is None
    assert _water(served) is not None
    assert outside["n_scored"] == served["n_scored"] - 1


def test_the_note_says_detection_is_evidence_not_proof():
    """~40% of the layer is EPA-modeled and a small system may be unmapped, so the
    label must not overclaim a detection the owner never confirmed."""
    note = _label(_OUTSIDE)["location_notes"]["water"].lower()
    assert "evidence" in note and "not proof" in note
    stated = _label(_OUTSIDE, water_source="well")["location_notes"]["water"].lower()
    assert "as entered" in stated       # stated reads differently from detected


def test_a_served_parcel_is_scored_from_its_own_system_record():
    """Superseded the county-aggregate fallback: once the parcel resolves to a
    PWSID, that system's own SDWIS record is what is scored and reported. The
    per-system scoring itself is covered in tests/test_water_pwsid.py."""
    lbl = _label(_SERVED)
    note = lbl["location_notes"]["water"]
    assert "TN0000450" in note
    assert "county aggregate" not in note
    assert lbl["metrics"]["water_pwsid"] == "TN0000450"


def test_detection_is_reported_in_the_building_panel():
    """The one field the visitor most needs to confirm must not be the one field
    with nothing in it."""
    b = _label(_OUTSIDE)["building"]["water_source"]
    assert b["value"] == "well" and b["status"] == "estimated"
    assert "EPA service areas" in b["source"]
    # No detection at all: the model still proceeds as public, so the panel says so.
    b2 = _label(None)["building"]["water_source"]
    assert b2["value"] == "public" and b2["status"] == "assumed"


def test_a_detected_well_also_drops_the_public_water_cost():
    """The same fact has to reach the infrastructure model, not just the water
    dimension — a well household is not served by public mains either."""
    assert (_label(_OUTSIDE)["metrics"]["est_annual_infra_cost"]
            < _label(_SERVED)["metrics"]["est_annual_infra_cost"])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
