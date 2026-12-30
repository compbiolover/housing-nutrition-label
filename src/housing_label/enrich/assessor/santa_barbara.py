#!/usr/bin/env python3
"""Santa Barbara County, California, 160,592 homes, from the Assessor's public parcels.

The lookup is ``ca.py``'s. Measured 2026-12-30: 133,602 parcels, 102,116 with a year, on
the 2026 roll.

What is read
------------
* **Year.** ``YearBuilt``. Nothing says it is the actual year, so it was tested as
  Solano's was (see ``solano.py``): 1.9% of homes are 10 or more years newer than their
  map page, where actual years elsewhere give 1.8% and 2.9% and effective ones 17.9% and
  6.2%.
* **Which parcels.** Residential land uses. A farm with a year does not say the year is
  a house's, and is refused.
* **Area.** ``SqFootage``, on one-home uses; for a condominium or a mobile home in a park
  only to the reader who typed the unit the record names. 0 means not recorded.

Terms and privacy
-----------------
The item's license is a disclaimer of liability; it does not restrict use. The layer has
no owner or mailing column; assessed values are on it and are not requested.

End to end
----------
Homes with a year, drawn at random from the layer, geocoded through the Census matcher and
``assessor_address`` as the product does, then looked up through the registry (2026-12-30):

  ==================  =======  ========  =====
  draw                sampled  resolved  wrong
  ==================  =======  ========  =====
  homes                   300       255      0
  condominiums            102        71      0
  ==================  =======  ========  =====

Every year reported was the record's, and every area. Condominiums miss more often
because a complex has one address point, often far from the reader's building.
"""

from __future__ import annotations

from housing_label.enrich.assessor import ca
from housing_label.enrich.assessor._shared import num

NAME = "Santa Barbara County (CA) Assessor"
ATTRIBUTION = ("Santa Barbara County Clerk-Recorder-Assessor (public assessor parcels, "
               "keyless)")

PARCEL_URL = ("https://services.arcgis.com/KkJhFbLnXVqahKz2/arcgis/rest/services"
              "/Assessor_Parcels_Public1/FeatureServer/0/query")

COUNTY_FIPS = frozenset({"06083"})

_HOUSES = frozenset({"SINGLE FAMILY RESIDENCE", "RANCHO ESTATES (RURAL HOME SITES)"})
_UNITS = frozenset({"CONDOS,COMMUNITY APT PROJS", "MOBILE HOMES"})
_BUILDINGS = frozenset({"RESIDENTIAL INCOME, 2-4 UNITS", "APARTMENTS, 5 OR MORE UNITS"})


def _address(row: dict) -> str | None:
    return ca._street(row.get("SNum"), [row.get(c) for c in (
        "SFra", "SDir", "SStreet", "SStreetSuf")], None)


def _facts(row: dict) -> ca._Facts:
    use = ca._text(row.get("LandUse")).upper()
    if use not in _HOUSES | _UNITS | _BUILDINGS:
        return ca._Facts(home=False, year=None)
    area = None
    if use in _HOUSES or (use in _UNITS and ca._text(row.get("SUnitNumb"))):
        area = num(row.get("SqFootage"))
    return ca._Facts(home=True, year=ca._year(row.get("YearBuilt")),
                     sqft=area if area and area > 0 else None)


_COUNTY = ca._County(
    fips="06083", name="Santa Barbara", attribution=ATTRIBUTION,
    vintage="Santa Barbara County Assessor parcels", layers=(("parcel", PARCEL_URL),),
    fields=("APN,RollYear,SNum,SFra,SDir,SStreet,SStreetSuf,SUnitNumb,LandUse,SqFootage,"
            "YearBuilt"),
    id_field="APN", unit_field="SUnitNumb", roll_year_field="RollYear",
    is_record=lambda row: bool(ca._text(row.get("APN"))),
    address_of=_address, facts=_facts, bbox=(33.440, 35.128, -120.679, -119.027),
)

lookup = ca.one_county(_COUNTY)
