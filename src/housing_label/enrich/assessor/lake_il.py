#!/usr/bin/env python3
"""Lake County, Illinois, 270,618 homes, from the county GIS "Tax Parcel Information" layer.

The lookup is ``ca.py``'s. Measured 2026-12-30: 279,269 parcels, 218,864 with a year.

What is read
------------
* **Year.** ``improve_year_built``. ``improve_eff_year_built`` beside it is the effective
  year, which a remodel moves (it differs on 14% of homes), and is not requested.
* **Which parcels.** Residential and farm classes. A parcel flagged with several
  buildings (``multi_bldg``, 16 of them) carries one year for all, so it is refused.
* **Area and stories.** ``liv_sq_ft`` and whole stories. For a condominium (house type
  146) only to the reader who typed the unit the record names.
* **Not the wall or the condition.** ``const_type`` is "Wood Frame" on 99% of homes,
  brick ones included, and ``condition`` is "Average" on 99%: defaults, not observations.

Terms and privacy
-----------------
No license text. Confirm before a commercial launch. Taxpayer names and addresses are on
the layer and are never requested.

End to end
----------
Homes with a year, drawn at random from the layer, geocoded through the Census matcher and
``assessor_address`` as the product does, then looked up through the registry (2026-12-30):

  ==================  =======  ========  =====
  draw                sampled  resolved  wrong
  ==================  =======  ========  =====
  homes                   300       252      0
  condominiums            102        90      0
  ==================  =======  ========  =====

Every year reported was the record's, and every area.
What stays unresolved is mostly a geocode more than 80 m from its parcel.
"""

from __future__ import annotations

import re

from housing_label.enrich.assessor import ca
from housing_label.enrich.assessor._shared import num

NAME = "Lake County (IL) assessors"
ATTRIBUTION = "Lake County, Illinois GIS and township assessors (tax parcels, keyless)"

PARCEL_URL = ("https://maps.lakecountyil.gov/arcgis/rest/services/GISMapping/WABParcels"
              "/MapServer/12/query")

COUNTY_FIPS = frozenset({"17097"})

_CONDO = "146"
_STATE_ROUTE_RE = re.compile(r"\b(?:IL|STATE) (?:ROUTE|RTE)\b")


def _respell(address: str) -> str:
    """"N IL ROUTE 59" in the roll is "N STATE RTE 59" to the Census matcher."""
    return _STATE_ROUTE_RE.sub("STATE RTE", address.upper())


def _address(row: dict) -> str | None:
    number, _, street = _respell(ca._text(row.get("situs_addr_line_1"))).partition(" ")
    return ca._street(number, [street], None)


def _facts(row: dict) -> ca._Facts:
    if not ca._text(row.get("class_desc_pardat")).upper().startswith(("RES", "FA-", "FB-")):
        return ca._Facts(home=False, year=None)
    if ca._text(row.get("multi_bldg")).upper() == "Y":
        return ca._Facts(home=True, year=None)
    year = ca._year(row.get("improve_year_built"))
    if ca._text(row.get("housetypecode")) == _CONDO and not ca._text(
            row.get("situs_cmptaddr_untnum_legdat")):
        return ca._Facts(home=True, year=year)
    area = num(row.get("liv_sq_ft"))
    floors = num(ca._text(row.get("stories")).upper().removesuffix(" STORY"))
    return ca._Facts(
        home=True, year=year, sqft=area if area and area > 0 else None,
        stories=int(floors) if floors and floors.is_integer() else None)


_COUNTY = ca._County(
    fips="17097", name="Lake", attribution=ATTRIBUTION,
    vintage="Lake County, Illinois tax parcels", layers=(("parcel", PARCEL_URL),),
    fields=("PIN,situs_addr_line_1,situs_cmptaddr_untnum_legdat,class_desc_pardat,"
            "housetypecode,multi_bldg,improve_year_built,liv_sq_ft,stories"),
    id_field="PIN", unit_field="situs_cmptaddr_untnum_legdat", respell=_respell,
    is_record=lambda row: bool(ca._text(row.get("PIN"))),
    address_of=_address, facts=_facts, bbox=(42.152, 42.496, -88.200, -87.758),
)

lookup = ca.one_county(_COUNTY)
