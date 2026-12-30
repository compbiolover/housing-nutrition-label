#!/usr/bin/env python3
"""Tulsa County, Oklahoma, 297,882 homes, from the County Assessor's parcels at INCOG.

The lookup is ``ca.py``'s. What is Tulsa's own is how it writes an address and what its
building words mean. Measured 2026-12-30: 285,168 accounts, 238,950 with a year built.

Addresses
---------
The roll puts a side of town after the street type. On a numbered avenue it is half the
name: "425 S 50 AV W" is 425 S 50th West Ave, and 50th East Ave is another street, miles
away. On a numbered street N is part of the name ("54 PL N" is 54th Pl N) and S is the
default nobody writes. On a named street it says only which side of Main it is on ("N
CHEYENNE AV W"). The Census matcher sometimes adds the ones nobody writes, so they come
off the reader's address too.

Condominiums
------------
The roll gives no unit: dozens of accounts at 410 W 7th St read alike. Each is therefore
treated as an unnamed unit, never taken as the reader's own, and the building's year is
reported when every account at the address agrees on it.

What is read
------------
* **Year.** ``YearBuilt``; ``YearRemodeled`` is separate. Only where ``BuiltAsOccCode``
  is a dwelling: some accounts carry the year of a detached garage, barn or shed.
* **Area and stories.** ``SF`` and whole ``Stories``, only on a one-home account.
* **Wall.** Most say "Frame Siding/Brick/Stone Veneer" or "Frame Brick/Stone Veneer",
  which do not say which; those and masonry veneer are left out, as in ``co.py``.
* **Foundation.** Slab and crawl space, unless the account also has a basement.
  "Conventional" is not explained.

Terms and privacy
-----------------
No license text; the layer credits the "Tulsa County Assessor". Confirm before a
commercial launch. Its description says "Last updated February 3, 2025", but it holds
1,259 homes built in 2026. Owner names and mailing addresses are on the layer and are
never requested.

End to end
----------
Homes with a year, drawn at random from the layer, geocoded through the Census matcher and
``assessor_address`` as the product does, then looked up through the registry (2026-12-30):

  ==================  =======  ========  =====
  draw                sampled  resolved  wrong
  ==================  =======  ========  =====
  homes                   300       245      0
  condominiums            102        74      0
  ==================  =======  ========  =====

Every year reported was the record's, and every area. Condominiums were typed without a unit,
since the roll has none, and get the building's year.
What stays unresolved is mostly a geocode more than 80 m from its parcel.
"""

from __future__ import annotations

import re

from housing_label.enrich.assessor import ca
from housing_label.enrich.assessor._shared import num, strip_unit, unit_of

NAME = "Tulsa County (OK) Assessor"
ATTRIBUTION = "Tulsa County Assessor via INCOG (public parcels, keyless)"

PARCEL_URL = ("https://map11.incog.org/arcgis11wa/rest/services/Parcels_TulsaCo"
              "/FeatureServer/0/query")

COUNTY_FIPS = frozenset({"40143"})

_TYPES = {"AV": "AVE", "BV": "BLVD", "PY": "PKWY", "CR": "CIR"}
_SIDES = frozenset({"N", "S", "E", "W"})
_NUMBERED_RE = re.compile(r"\d+(?:ST|ND|RD|TH)?")

_DWELLING_RE = re.compile(r"RANCH|^\d½? STORY|SPLIT|BI LEVEL|DUPLEX|TRIPLEX|TOWNHOUSE"
                          r"|CONDO|DOUBLE WIDE|SINGLE WIDE|APARTMENT|BARNDOMINIUM|MODULAR"
                          r"|MULTIPLE - RESIDENTIAL")
_ONE_HOME = frozenset({"RESIDENTIAL", "TOWNHOUSE", "MOBILE HOME"})

_WALLS = {
    "FRAME SIDING/STUCCO VENEER": "frame", "FRAME SIDING": "frame", "LAP SIDING": "frame",
    "WOOD SIDING": "frame", "FRAME HARDBOARD": "frame", "HARDBOARD SHEET": "frame",
    "FRAME SHINGLE": "frame", "FRAME ASBESTOS": "frame", "FRAME PLYWOOD": "frame",
    "FRAME STUCCO": "frame", "FRAME VINYL": "vinyl", "MASONRY COMMON BRICK": "brick",
    "MASONRY CONCRETE BLOCK": "block", "MASONRY STUCCO BLOCK": "block",
    "MASONRY STONE": "stone",
}
_FOUNDATIONS = {"SLAB": "slab", "CRAWL SPACE": "crawl"}
# Very Good, Very Poor and Superior each fall between two of the label's words.
_CONDITIONS = {"AVG": "average", "FAIR": "fair", "GOOD": "good", "POOR": "poor",
               "EXCELLENT": "excellent", "UNSOUND": "unsound"}


def _word(row: dict, column: str) -> str:
    return ca._text(row.get(column)).upper()


def _settle(line: str) -> str:
    """One street line with its trailing side of town put where the name needs it, or
    dropped; see "Addresses" above. Applied to the roll and to the reader alike."""
    words = [_TYPES.get(w, w) for w in line.upper().split()]
    if len(words) > 3 and words[-1] in _SIDES:
        *words, side = words
        if _NUMBERED_RE.fullmatch(words[-2]):
            if side in "EW" and words[-1] in ("AVE", "PL"):
                words.insert(-1, side)      # 50 AV W: 50th West Ave
            elif side == "N":
                words.append(side)          # 54 PL N: 54th Pl N
    return " ".join(words)


def _address(row: dict) -> str | None:
    number, _, street = _settle(_word(row, "PropertyAddress")).partition(" ")
    return ca._street(number, [street], None)


def _respell(address: str) -> str:
    street, sep, tail = address.partition(",")
    unit = unit_of(street)
    return f"{_settle(strip_unit(street))}{f' #{unit}' if unit else ''}{sep}{tail}"


def _unit(row: dict) -> str | None:
    return _word(row, "AccountNo") if _word(row, "PropertyType") == "CONDO" else None


def _facts(row: dict) -> ca._Facts:
    if not _DWELLING_RE.search(_word(row, "BuiltAsOccCode")):
        return ca._Facts(home=False, year=None)
    year = ca._year(row.get("YearBuilt"))
    if _word(row, "PropertyType") not in _ONE_HOME:
        return ca._Facts(home=True, year=year)
    area, floors = num(row.get("SF")), num(row.get("Stories"))
    return ca._Facts(
        home=True, year=year, sqft=area if area and area > 0 else None,
        stories=int(floors) if floors and floors > 0 and floors.is_integer() else None,
        construction=_WALLS.get(_word(row, "Exterior")),
        foundation=None if num(row.get("BasementSF")) else
        _FOUNDATIONS.get(_word(row, "Foundation")),
        condition=_CONDITIONS.get(_word(row, "Condition")))


_COUNTY = ca._County(
    fips="40143", name="Tulsa", attribution=ATTRIBUTION,
    vintage="Tulsa County Assessor parcels", layers=(("parcel", PARCEL_URL),),
    fields=("AccountNo,PropertyAddress,PropertyType,BuiltAsOccCode,YearBuilt,SF,Stories,"
            "Exterior,Foundation,BasementSF,Condition"),
    id_field="AccountNo", unit_field="_unit", unit_of=_unit, respell=_respell,
    is_record=lambda row: bool(ca._text(row.get("AccountNo"))),
    address_of=_address, facts=_facts, bbox=(35.856, 36.424, -96.299, -95.761),
)

lookup = ca.one_county(_COUNTY)
