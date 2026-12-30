#!/usr/bin/env python3
"""The Santa Clara County adapter: reading a one-line situs, on California's lookup.

No network: rows are recorded from the live layer. Choosing the parcel and the unit is
``ca.py``'s and is tested in ``test_assessor_ca.py``; what is this county's own is where
the street ends and the unit and the city begin, with nothing marking either.

This file alone: ``pytest tests/test_assessor_santa_clara.py``
"""

from __future__ import annotations

import pytest

from housing_label.enrich import assessor as A
from housing_label.enrich.assessor import _shared, santa_clara as sc


def _row(situs, year="1961", apn="44603043"):
    return {"APN": apn, "Year_Built": year, "Situs_Address_Full": situs}


_HOUSE = _row("2617 MALAGA DR SAN JOSE CA 95125-5841")
_ADDR = "2617 MALAGA DR, SAN JOSE, CA, 95125"


@pytest.fixture
def lookup(monkeypatch):
    def run(exact, near=(), address=None, calls=None):
        def fake(url, params, deadline, read_slice=None):
            if calls is not None:
                calls.append((url, params))
            rows = near if params.get("distance") else exact
            return {"features": [{"attributes": r} for r in rows]}
        monkeypatch.setattr(_shared, "_fetch_json", fake)
        sc._lookup_cached.cache_clear()
        return sc.lookup(37.28, -121.92, address)
    yield run
    sc._lookup_cached.cache_clear()


@pytest.mark.parametrize("situs, address, unit", [
    ("2617 MALAGA DR SAN JOSE CA 95125-5841", "2617 MALAGA DR", None),
    # A city that is also a street name.
    ("200 E SANTA CLARA ST SAN JOSE CA 95113", "200 E SANTA CLARA ST", None),
    ("25601 FERNHILL DR LOS ALTOS HILLS CA 94024-6335", "25601 FERNHILL DR", None),
    # Rural rows with no city, and rows with no ZIP.
    ("55305 MINES RD CA 94550-8440", "55305 MINES RD", None),
    ("2617 MALAGA DR SAN JOSE CA", "2617 MALAGA DR", None),
    # Units with no marker.
    ("1057 SAGINAW TR 101 SUNNYVALE CA 94089", "1057 SAGINAW TER", "101"),
    ("2585 EL CAMINO REAL 217 SANTA CLARA CA 95051-3003", "2585 EL CAMINO REAL", "217"),
    ("1005 BRYANT WY G SUNNYVALE CA 94087-3704", "1005 BRYANT WY", "G"),
    ("8550 WREN D-1 GILROY CA 95020-4148", "8550 WREN", "D1"),
    # Units with one.
    ("3120 LANDESS AV APT#C SAN JOSE CA 95132-1227", "3120 LANDESS AV", "C"),
    ("101 W WEDDELL DR #26 SUNNYVALE CA 94089-1540", "101 W WEDDELL DR", "26"),
    ("2655 SEELY AV BLDG 7 SAN JOSE CA 95134", "2655 SEELY AV", "BLDG7"),
    # Last words that look like units and are the street's own name.
    ("600 E 8TH GILROY CA 95020-6607", "600 E 8TH", None),
    ("980 HIGHWAY 25 GILROY CA 95020", "980 HIGHWAY 25", None),
    ("2760 AVENUE C SAN JOSE CA 95127-2303", "2760 AVENUE C", None),
    # No house number: not an address.
    ("4TH ST SARATOGA CA 95070", None, None),
    ("", None, None),
])
def test_the_one_line_situs_is_split(situs, address, unit):
    row = _row(situs)
    assert sc._address(row) == address
    assert sc.ca._unit_key(sc._split(row)[2]) == unit


def test_a_house_reports_its_year_and_nothing_else(lookup):
    calls = []
    got = lookup([_HOUSE], address=_ADDR, calls=calls)
    assert got.fields() == {"year_built": 1961}
    assert got.parcel_id == "44603043" and "Santa Clara" in got.source
    assert {(u, p["outFields"]) for u, p in calls} == {
        (sc.PARCEL_URL, "APN,Year_Built,Situs_Address_Full")}


@pytest.mark.parametrize("year", ["0000", None, "", "2109"])
def test_a_missing_or_impossible_year_is_no_answer(lookup, year):
    assert lookup([_row(_HOUSE["Situs_Address_Full"], year)], address=_ADDR) is None


def test_the_neighbors_parcel_is_not_taken(lookup):
    other = _row("2621 MALAGA DR SAN JOSE CA 95125-5841", "1999", "44603044")
    assert lookup([other], near=[other], address=_ADDR) is None
    got = lookup([other], near=[other, _HOUSE], address=_ADDR)
    assert got.parcel_id == "44603043"


def test_the_readers_unit_is_found_without_a_marker_in_the_roll(lookup):
    units = [_row("1057 SAGINAW TR 101 SUNNYVALE CA 94089", "1990", "1"),
             _row("1057 SAGINAW TR 102 SUNNYVALE CA 94089", "1991", "2")]
    got = lookup(units[:1], near=units, address="1057 SAGINAW TER #102, SUNNYVALE, CA, 94089")
    assert (got.parcel_id, got.year_built) == ("2", 1991)
    # No unit given, and the two disagree on the year.
    assert lookup(units, near=units, address="1057 SAGINAW TER, SUNNYVALE, CA, 94089") is None


def test_a_unit_filed_without_its_number_does_not_answer_for_another(lookup):
    """Recorded live: 2925 Florence Ave files unit 1 as the bare address."""
    bare = _row("2925 FLORENCE AV SAN JOSE CA 95127", "1964", "48460001")
    five = _row("2925 FLORENCE AV 5 SAN JOSE CA 95127", "1964", "48460005")
    got = lookup([bare], near=[bare, five], address="2925 FLORENCE AVE #61, SAN JOSE, CA, 95127")
    assert got.year_built == 1964 and got.parcel_id is None, "the building's year, no parcel"


def test_the_registry_routes_the_county_here():
    assert A.adapter_for_county("06085") is sc


@pytest.mark.parametrize("situs, typed", [
    ("2617 MALAGA DR SAN JOSE CA 95125-5841", "2617 MALAGA DR, San Jose, CA 95125"),
    ("1057 SAGINAW TR 101 SUNNYVALE CA 94089-1234", "1057 SAGINAW TER #101, Sunnyvale, CA 94089"),
    ("200 E SANTA CLARA ST SAN JOSE CA", "200 E SANTA CLARA ST, San Jose, CA 95113"),
    ("1057 SAGINAW TR APT 4 SUNNYVALE CA 94089", "1057 SAGINAW TER APT 4, Sunnyvale, CA 94089"),
    ("NO NUMBER RD", "NO NUMBER RD"),       # unreadable: passed on, not hidden
    (None, ""),
])
def test_the_benchmark_types_the_situs_as_a_resident_would(monkeypatch, situs, typed):
    from scripts.benchmark_samplers import santa_clara as sampler
    monkeypatch.setattr(sampler, "zip_at", lambda lat, lon: "95113")
    assert sampler._address(_row(situs), (37.3, -121.9)) == typed
