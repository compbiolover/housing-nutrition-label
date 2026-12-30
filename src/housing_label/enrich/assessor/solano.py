#!/usr/bin/env python3
"""Solano County, California, 164,693 homes, from the county's public parcel layer.

The lookup is ``ca.py``'s. Measured 2026-12-30: 153,935 parcels, 134,604 with a year,
on the 2026 roll.

What is read
------------
* **Year.** ``yrbuilt``. Nothing says it is the actual year, so it was tested: on map
  pages built all at once in 1950-1975, 3.7% of homes carry a year 10 or more later than
  the page. Actual years give 1.8% in Sonoma and 2.9% in Lake County, IL; effective ones
  17.9% and 6.2%.
* **Which parcels.** Residential use codes. "MULTIPLE RESIDENCES ON ONE PCL" has one year
  for several homes and is refused. 1191 and 1192 are property-tax exclusions a homeowner
  filed, standing where the use should be: a home, of unknown kind, so year only.
* **Area.** ``total_area``, on one-home codes. ``stories`` is 0 on 97% of rows and is
  not requested.

Units
-----
``unitbldg`` is trusted only when the site address repeats it. 700 single-family houses
carry a suite ("STE 300") that is somebody's mailing address.

Terms and privacy
-----------------
The item's license is a disclaimer of warranty; it does not restrict use. The layer has
no owner or mailing column.

End to end
----------
Homes with a year, drawn at random from the layer, geocoded through the Census matcher and
``assessor_address`` as the product does, then looked up through the registry (2026-12-30):

  ==================  =======  ========  =====
  draw                sampled  resolved  wrong
  ==================  =======  ========  =====
  homes                   300       269      0
  condominiums            102        70      0
  ==================  =======  ========  =====

Every year reported was the record's, and every area. Condominiums miss more often
because a complex has one address point, often far from the reader's building.
"""

from __future__ import annotations

from housing_label.enrich.assessor import ca
from housing_label.enrich.assessor._shared import num

NAME = "Solano County (CA) Assessor"
ATTRIBUTION = "Solano County Assessor (public parcels, keyless)"

PARCEL_URL = ("https://services2.arcgis.com/SCn6czzcqKAFwdGU/arcgis/rest/services"
              "/Parcels_Public_Aumentum/FeatureServer/0/query")

COUNTY_FIPS = frozenset({"06095"})

# 1000 single family, 1011 custom, 1012 rural, 1013 manufactured, 1014 duet,
# 1500 condominium or PUD.
_ONE_HOME = frozenset({"1000", "1011", "1012", "1013", "1014", "1500"})
# 1019 misc. single family, 2100/2110/2190 multiple residential, 1191/1192: see above.
_HOMES = _ONE_HOME | {"1019", "1191", "1192", "2100", "2110", "2190"}
_SEVERAL = "1020"
_CONDO = "1500"


def _split(row: dict) -> tuple[str, str | None]:
    """(street line, unit), the unit only where the site address ends with it."""
    line = ca._text(row.get("p_address")).upper()
    tail = ca._text(row.get("unitbldg")).upper()
    if tail and line.endswith(" " + tail):
        # "BLDG F UNIT 0001": the reader's unit is the last part, without the padding.
        # Two buildings' unit 1 then look alike, and the lookup refuses to choose.
        return line[:-len(tail)].strip(), tail.rpartition("UNIT ")[2].lstrip("0") or None
    return line, None


def _address(row: dict) -> str | None:
    number, _, street = _split(row)[0].partition(" ")
    return ca._street(number, [street], None)


def _facts(row: dict) -> ca._Facts:
    use = ca._text(row.get("usecode"))
    if use == _SEVERAL:
        return ca._Facts(home=True, year=None)
    if use not in _HOMES:
        return ca._Facts(home=False, year=None)
    area = num(row.get("total_area")) if use in _ONE_HOME else None
    if use == _CONDO and _split(row)[1] is None:
        area = None
    return ca._Facts(home=True, year=ca._year(row.get("yrbuilt")),
                     sqft=area if area and area > 0 else None)


_COUNTY = ca._County(
    fips="06095", name="Solano", attribution=ATTRIBUTION,
    vintage="Solano County Assessor parcels", layers=(("parcel", PARCEL_URL),),
    fields="asmtnum,rollyear,usecode,yrbuilt,p_address,unitbldg,total_area",
    id_field="asmtnum", unit_field="_unit", unit_of=lambda row: _split(row)[1],
    roll_year_field="rollyear",
    is_record=lambda row: bool(ca._text(row.get("asmtnum"))),
    address_of=_address, facts=_facts, bbox=(38.038, 38.539, -122.406, -121.592),
)

lookup = ca.one_county(_COUNTY)
