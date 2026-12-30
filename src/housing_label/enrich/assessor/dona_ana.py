#!/usr/bin/env python3
"""Doña Ana County, New Mexico (Las Cruces), 92,436 homes: a year built, and only that.

The lookup is ``ca.py``'s. The layer is the County Assessor's own, extracted from its
appraisal system for the 2026 tax year. Measured 2026-12-30: 96,814 parcels, 61,731 with
``RESIDENTIAL_YEAR_BUILT``. The column is filled only for housing, so a year is also the
sign that a home stands there.

``TOTALSQFT`` is the lot's area, not the house's, and is not requested. A unit such as
"#1-6" is several homes on one parcel; its year is given to whoever lives at the address.

Terms and privacy
-----------------
No license text. Confirm before a commercial launch. Owner names and mailing addresses
are on the layer and are never requested.

End to end
----------
Homes with a year, drawn at random from the layer, geocoded through the Census matcher and
``assessor_address`` as the product does, then looked up through the registry (2026-12-30):

  ==================  =======  ========  =====
  draw                sampled  resolved  wrong
  ==================  =======  ========  =====
  homes                   300       216      0
  ==================  =======  ========  =====

Every year reported was the record's. 25 addresses were unknown to the Census matcher
and 59 did not resolve, mostly a geocode more than 80 m from its parcel.

A second draw of 150 resolved 115, one of them wrong: "618 E CHESTNUT 1/2", typed in the
roll's word order, lost its half to the matcher and was given the front house (same year).
The half is now read into place, and ``location._another_house`` refuses a match that has
dropped one.
"""

from __future__ import annotations

import re

from housing_label.enrich.assessor import ca
from housing_label.enrich.assessor._shared import strip_unit, unit_of

NAME = "Doña Ana County (NM) Assessor"
ATTRIBUTION = "Doña Ana County Assessor's Office (parcels, keyless)"

PARCEL_URL = ("https://services7.arcgis.com/JMIoqakAkedEx0oU/arcgis/rest/services"
              "/DAC_Parcels/FeatureServer/0/query")

COUNTY_FIPS = frozenset({"35013"})

# "VISTA DE TIERRA" comes back from the Census matcher as "VIS DE TIERRA".
_LEADING_VISTA_RE = re.compile(r"^(\d+ (?:[NSEW] )?)VISTA (?=\S)")

# The roll writes a rear house as "618 E CHESTNUT 1/2"; people and the matcher write
# "618 1/2 E CHESTNUT".
_TRAILING_HALF_RE = re.compile(r"^(\d+) (.+) (\d/\d)$")


def _respell(address: str) -> str:
    return _LEADING_VISTA_RE.sub(r"\1VIS ", address.upper())


def _address(row: dict) -> str | None:
    line = _TRAILING_HALF_RE.sub(r"\1 \3 \2", strip_unit(ca._text(row.get("SITUSADDRS"))))
    number, _, street = _respell(line).partition(" ")
    return ca._street(number, [street], None)


def _facts(row: dict) -> ca._Facts:
    year = ca._year(row.get("RESIDENTIAL_YEAR_BUILT"))
    return ca._Facts(home=year is not None, year=year)


_COUNTY = ca._County(
    fips="35013", name="Doña Ana", attribution=ATTRIBUTION,
    vintage="Doña Ana County Assessor parcels, 2026 tax year",
    layers=(("parcel", PARCEL_URL),),
    fields="ACCOUNTNUMBER,SITUSADDRS,RESIDENTIAL_YEAR_BUILT",
    id_field="ACCOUNTNUMBER", unit_field="_unit", respell=_respell,
    unit_of=lambda row: unit_of(ca._text(row.get("SITUSADDRS"))),
    is_record=lambda row: bool(ca._text(row.get("ACCOUNTNUMBER"))),
    address_of=_address, facts=_facts, bbox=(31.779, 33.052, -107.312, -106.339),
)

lookup = ca.one_county(_COUNTY)
