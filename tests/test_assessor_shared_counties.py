"""Tulsa, Lake (IL), Solano, Santa Barbara and Doña Ana: what each adds to ca.py's lookup.

No network; rows are shaped as the live layers return them. Choosing the parcel is
``ca.py``'s and is tested there. Each county's own part is reading its address and
deciding which of its records describe a home.
"""
from __future__ import annotations

import itertools

import pytest

from housing_label.enrich import assessor as A
from housing_label.enrich.assessor import (
    _shared, dona_ana, lake_il, santa_barbara, solano, tulsa,
)

ALL = {tulsa: "40143", lake_il: "17097", solano: "06095", santa_barbara: "06083",
       dona_ana: "35013"}
_FRESH = itertools.count()      # a new cache bucket per lookup, so no case sees another's


@pytest.fixture
def look(monkeypatch):
    def run(mod, rows, address, near=None):
        def fake(url, params, deadline, read_slice=None):
            found = (rows if near is None else near) if params.get("distance") else rows
            return {"features": [{"attributes": r} for r in found]}
        monkeypatch.setattr(_shared, "_fetch_json", fake)
        monkeypatch.setattr(_shared, "cache_bucket", lambda: next(_FRESH))
        return mod.lookup(36.1, -95.9, address)
    return run


def _tulsa(address="425 S 50 AV W", account="R1", **kw):
    return {"AccountNo": account, "PropertyAddress": address, "PropertyType": "Residential",
            "BuiltAsOccCode": "Ranch 1 Story", "YearBuilt": 1935, "SF": 767.0,
            "Stories": 1.0, "Exterior": "Frame Vinyl", "Foundation": "Crawl Space",
            "BasementSF": None, "Condition": "Avg", **kw}


def _lake(**kw):
    return {"PIN": "0135110025", "situs_addr_line_1": "38580 N HILLTOP AVE",
            "situs_cmptaddr_untnum_legdat": None, "class_desc_pardat": "RES-Residential",
            "housetypecode": "11", "multi_bldg": "N", "improve_year_built": 1965,
            "liv_sq_ft": 1768.0, "stories": "1 STORY", **kw}


def _solano(**kw):
    return {"asmtnum": "0087491310", "rollyear": 2026, "usecode": "1000", "yrbuilt": 1978,
            "p_address": "434 LORI DRIVE", "unitbldg": "", "total_area": 2014, **kw}


def _sb(**kw):
    return {"APN": "011-260-022", "RollYear": 2026, "SNum": "815", "SFra": " ", "SDir": " ",
            "SStreet": "HOT SPRINGS", "SStreetSuf": "RD", "SUnitNumb": " ",
            "LandUse": "SINGLE FAMILY RESIDENCE", "SqFootage": 7255, "YearBuilt": "1999", **kw}


def _dac(situs="4703 CALLE DE NUBES", year=2005):
    return {"ACCOUNTNUMBER": "R0232216", "SITUSADDRS": situs, "RESIDENTIAL_YEAR_BUILT": year}


def test_each_county_is_routed_to_its_module():
    for mod, fips in ALL.items():
        assert A.adapter_for_county(fips) is mod and mod.COUNTY_FIPS == {fips}


def test_no_owner_mailing_or_value_column_is_requested():
    banned = ("OWNER", "NAME", "MAIL", "TAXPAYER", "ADDRESS1", "CITY", "VALUE", "SALE")
    for mod in ALL:
        fields = mod._COUNTY.fields.upper()
        assert "*" not in fields and not [b for b in banned if b in fields], mod.__name__


# ── Tulsa ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("roll, matched", [
    ("425 S 50 AV W", "425 S 50TH WEST AVE"),
    ("4631 S 72 PL E", "4631 S 72ND EAST PL"),
    ("5514 W 3 ST S", "5514 W 3RD ST"),
    ("7207 E 133 PL S", "7207 E 133RD PL S"),
    ("535 E 54 PL N", "535 E 54TH PL N"),
    ("2712 S 16 ST E", "2712 S 16TH ST"),
    ("618 N CHEYENNE AV W", "618 N CHEYENNE AVE"),
    ("1502 S BOULDER AV W", "1502 S BOULDER AVE W"),
    ("19523 S SHERIDAN  RD", "19523 S SHERIDAN RD"),
])
def test_tulsa_reads_the_side_of_town(look, roll, matched):
    assert look(tulsa, [_tulsa(roll)], f"{matched}, TULSA, OK, 74127") is not None


@pytest.mark.parametrize("roll, other", [
    ("425 S 50 AV W", "425 S 50TH EAST AVE"), ("425 S 50 AV W", "425 S 50TH AVE"),
    ("535 E 54 PL N", "535 E 54TH PL"), ("535 E 54 PL S", "535 E 54TH PL N"),
])
def test_tulsa_keeps_streets_on_opposite_sides_apart(look, roll, other):
    assert look(tulsa, [_tulsa(roll)], f"{other}, TULSA, OK, 74127") is None


def test_tulsa_reports_the_whole_record(look):
    got = look(tulsa, [_tulsa()], "425 S 50TH WEST AVE, TULSA, OK, 74127")
    assert got.fields() == {"year_built": 1935, "sqft": 767.0, "stories": 1,
                            "construction": "vinyl", "foundation": "crawl",
                            "condition": "average"}


def test_tulsa_leaves_out_what_the_roll_does_not_settle(look):
    row = _tulsa(Exterior="Frame Siding/Brick/Stone Veneer", BasementSF=500, Stories=1.5,
                 Condition="Very Good")
    got = look(tulsa, [row], "425 S 50TH WEST AVE, TULSA, OK, 74127")
    assert got.fields() == {"year_built": 1935, "sqft": 767.0}


@pytest.mark.parametrize("built_as", ["Detached Garage", "Storage Garage", "Barn",
                                      "Shed - Utility", "Office Building", None])
def test_tulsa_does_not_give_a_garages_year_to_a_house(look, built_as):
    row = _tulsa(BuiltAsOccCode=built_as)
    assert look(tulsa, [row], "425 S 50TH WEST AVE, TULSA, OK, 74127") is None


@pytest.mark.parametrize("typed", ["410 W 7TH ST", "410 W 7TH ST #12"])
def test_a_tulsa_condo_gives_the_buildings_year_and_no_neighbors_area(look, typed):
    def condo(account, year=1970):
        return _tulsa("410 W 7 ST S", account, PropertyType="Condo",
                      BuiltAsOccCode="Condo > 3 Stories", YearBuilt=year)
    address = f"{typed}, TULSA, OK, 74119"
    got = look(tulsa, [condo("R1")], address, near=[condo("R1"), condo("R2")])
    assert got.fields() == {"year_built": 1970} and got.parcel_id is None
    assert look(tulsa, [condo("R1")], address, near=[condo("R1"), condo("R2", 1985)]) is None


# ── Lake ────────────────────────────────────────────────────────────────────────

def test_lake_reads_the_actual_year_and_never_asks_for_the_effective_one(look):
    got = look(lake_il, [_lake()], "38580 N HILLTOP AVE, ANTIOCH, IL, 60002")
    assert got.fields() == {"year_built": 1965, "sqft": 1768.0, "stories": 1}
    assert "eff" not in lake_il._COUNTY.fields


def test_lake_refuses_shops_and_shared_years(look):
    address = "38580 N HILLTOP AVE, ANTIOCH, IL, 60002"
    assert look(lake_il, [_lake(class_desc_pardat="COM-Commercial")], address) is None
    assert look(lake_il, [_lake(multi_bldg="Y")], address) is None


def test_a_lake_condo_reports_area_only_to_its_own_unit(look):
    condo = _lake(situs_addr_line_1="450 N MAIN ST APT S107A", housetypecode="146",
                  situs_cmptaddr_untnum_legdat="S107A")
    town = "WAUCONDA, IL, 60084"
    assert look(lake_il, [condo], f"450 N MAIN ST #S107A, {town}").sqft == 1768.0
    assert look(lake_il, [condo], f"450 N MAIN ST, {town}").fields() == {"year_built": 1965}
    unnamed = dict(condo, situs_addr_line_1="450 N MAIN ST", situs_cmptaddr_untnum_legdat=None)
    assert look(lake_il, [unnamed], f"450 N MAIN ST, {town}").fields() == {"year_built": 1965}


def test_lake_state_routes_match_the_geocoders_spelling(look):
    row = _lake(situs_addr_line_1="37393 N IL ROUTE 59")
    assert look(lake_il, [row], "37393 N STATE RTE 59, LAKE VILLA, IL, 60046") is not None


# ── Solano ──────────────────────────────────────────────────────────────────────

def test_solano_house(look):
    got = look(solano, [_solano()], "434 LORI DR, BENICIA, CA, 94510")
    assert got.fields() == {"year_built": 1978, "sqft": 2014.0}
    assert got.data_vintage.endswith("2026 roll")


def test_solano_ignores_a_suite_the_site_address_does_not_have(look):
    got = look(solano, [_solano(unitbldg="STE 300 ")], "434 LORI DR, BENICIA, CA, 94510")
    assert got.sqft == 2014.0 and got.parcel_id


@pytest.mark.parametrize("tail, unit", [
    ("UNIT 0805", "805"), ("BLDG F UNIT 0001", "1"), ("UNIT A", "A")])
def test_solano_units_lose_their_padding(tail, unit):
    row = _solano(p_address=f"1201 GLEN COVE PARKWAY {tail}", unitbldg=tail + " ")
    assert solano._split(row) == ("1201 GLEN COVE PARKWAY", unit)


def test_solano_use_codes(look):
    address = "434 LORI DR, BENICIA, CA, 94510"
    assert look(solano, [_solano(usecode="1191")], address).fields() == {"year_built": 1978}
    assert look(solano, [_solano(usecode="2100")], address).fields() == {"year_built": 1978}
    for code in ("1020", "3520", "1116"):
        assert look(solano, [_solano(usecode=code)], address) is None, code


# ── Santa Barbara ───────────────────────────────────────────────────────────────

def test_santa_barbara_house_and_half_address(look):
    got = look(santa_barbara, [_sb()], "815 HOT SPRINGS RD, SANTA BARBARA, CA, 93108")
    assert got.fields() == {"year_built": 1999, "sqft": 7255.0}
    half = _sb(SFra="1/2")
    assert look(santa_barbara, [half], "815 HOT SPRINGS RD, SANTA BARBARA, CA, 93108") is None


def test_santa_barbara_uses(look):
    address = "815 HOT SPRINGS RD, SANTA BARBARA, CA, 93108"
    for use in ("VINEYARDS", "VACANT", "CHURCHES, RECTORY", " "):
        assert look(santa_barbara, [_sb(LandUse=use)], address) is None, use
    flat = _sb(LandUse="CONDOS,COMMUNITY APT PROJS")
    assert look(santa_barbara, [flat], address).fields() == {"year_built": 1999}
    unit = dict(flat, SUnitNumb="127")
    assert look(santa_barbara, [unit], address.replace("RD", "RD #127")).sqft == 7255.0


# ── Doña Ana ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("roll, matched", [
    ("4703 CALLE DE NUBES", "4703 CLL DE NUBES"), ("4703 CALLE DE NUBES", "4703 CALLE DE NUBES"),
    ("5151 VISTA DE TIERRA", "5151 VIS DE TIERRA"), ("615 E JUNIPER", "615 E JUNIPER AVE"),
])
def test_dona_ana_gives_a_year_and_only_that(look, roll, matched):
    got = look(dona_ana, [_dac(roll)], f"{matched}, LAS CRUCES, NM, 88012")
    assert got.fields() == {"year_built": 2005}


def test_dona_ana_no_year_is_no_home(look):
    assert look(dona_ana, [_dac(year=None)], "4703 CALLE DE NUBES, LAS CRUCES, NM") is None


def test_a_dona_ana_rear_house_is_not_the_front_house(look):
    """Recorded live: the matcher drops a half written after the street."""
    from housing_label.simulate.location import assessor_address
    front, rear = _dac("618 E CHESTNUT"), dict(_dac("618 E CHESTNUT 1/2"), ACCOUNTNUMBER="R2")
    town = "LAS CRUCES, NM, 88001"
    got = look(dona_ana, [front], f"618 1/2 E CHESTNUT AVE, {town}", near=[front, rear])
    assert got.parcel_id == "R2"
    typed = f"618 E CHESTNUT 1/2, {town}"
    assert assessor_address(f"618 E CHESTNUT AVE, {town}", typed) == typed
    whole = f"618 1/2 E CHESTNUT AVE, {town}"
    assert assessor_address(whole, whole.lower()) == whole
