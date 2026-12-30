#!/usr/bin/env python3
"""Santa Clara County, California (San Jose), 698,837 homes: a year built, and only that.

The lookup is ``ca.py``'s: which parcel an address means, which condominium unit is
the reader's, and when a building's year may stand in for a unit's. This module holds
what is Santa Clara's own, the source and how to read its one-line address. It is a
module of its own, as Los Angeles and San Francisco are, because the coverage page
describes each module and this county supplies less than the three in ``ca.py``.

The source
----------
``Parcels_Public_View`` layer 0, published by the county's Department of Planning and
Development and described as "Weekly parcel update with public data fields". Measured
2026-12-30: 505,060 parcels, 474,824 of them (94%) with a year. The rest read "0000" or
null, mostly vacant or common land. (The October 2026 survey recorded this county as
publishing nothing; it missed this item, created that April.)

``Year_Built`` is the actual year, not the effective one
--------------------------------------------------------
Nothing published says which, and California assessors keep both, so it was tested:

* Los Gatos staff reports quote both from the assessor's database. 212-216 N Santa Cruz
  Ave is "1939", effective 2007; this layer says 1939.
* Of 146,586 homes in tracts built all at once in 1950-1975, 2.3% carry a year 10 or more
  later than their tract: 1.7% in San Jose, 7.4% in Los Altos, where teardowns are common.
  An effective year would move every remodeled house.
* Of 17 Palo Alto and Campbell houses dated by a historic inventory, 15 agree within ten
  years. The two that do not (364 Kingsley Ave, 1899, here 2008; 225 Emerson St, 1893,
  here 1998) and the Hewlett-Packard house (367 Addison Ave, about 1905, here 2005) show
  that a house rebuilt within its old walls can carry the year of the rebuilding.

What the layer does not say
---------------------------
* **The use.** There is no use code, so a shop's year is reported at a shop's address.
  With an address in hand only the parcel at that address is read, so this cannot give a
  home another building's year.
* **How many houses.** Contra Costa and San Joaquin flag a parcel with two residences and
  ``ca.py`` refuses its year. Here such a parcel cannot be told apart, and its one year is
  reported.
* **Area, stories, materials, condition.** ``Sq_Ft_Rec`` is the lot's area, not the
  house's, and is not requested.

End to end
----------
Parcels with a year, drawn at random from the layer, geocoded through the Census matcher
and ``assessor_address`` as the product does, then looked up (2026-12-30):

  ==================  =======  ========  ========  =====  ==========
  draw                sampled  geocoded  resolved  wrong  year exact
  ==================  =======  ========  ========  =====  ==========
  all parcels             400       384       354      0     354/354
  condominium units       120       109        95      0       95/95
  ==================  =======  ========  ========  =====  ==========

An earlier run gave one reader a neighbor's parcel: 2925 Florence Ave files unit 1 with no
unit text, and it answered for unit 61. ``ca._for_reader`` now refuses that, for all four
counties. Half of the all-parcel sample was drawn after that fix. What stays unresolved is
mostly a geocode more than 80 m from the parcel, or a directional the matcher adds
("732 ALMADEN AV" comes back "732 S ALMADEN AVE").

Timing, 384 lookups: containment median 0.11 s, buffered 0.12 s, a whole lookup 0.23 s,
worst 0.71 s. The clock is ``ca.py``'s.

Terms and privacy
-----------------
The item's license reads "There are no Use Constraints", with a disclaimer of warranty and
liability. The layer has no owner, mailing or value column. Three columns are requested.
"""

from __future__ import annotations

import re
from functools import lru_cache

from housing_label.enrich.assessor import _shared, ca
from housing_label.enrich.assessor._shared import SUFFIXES, guarded_lookup
from housing_label.enrich.assessor.base import AssessorRecord

NAME = "Santa Clara County (CA) Assessor"
ATTRIBUTION = ("Santa Clara County Assessor via the Department of Planning and "
               "Development (public parcels, keyless)")
DATA_VINTAGE = "Santa Clara County parcels, updated weekly"

PARCEL_URL = ("https://services2.arcgis.com/tcv2cMrq63AgvbHF/arcgis/rest/services"
              "/Parcels_Public_View/FeatureServer/0/query")

COUNTY_FIPS = frozenset({"06085"})

# The situs is one line with no comma: "1057 SAGINAW TR 101 SUNNYVALE CA 94089-1234".
# The city is taken off as a phrase, not as loose words, because Santa Clara and
# San Jose are street names here too ("200 E SANTA CLARA ST SAN JOSE CA").
_LINE_RE = re.compile(
    r"^(?P<number>\d+)\s+(?P<street>.+?)"
    r"(?:\s+(?:SAN JOSE|SANTA CLARA|PALO ALTO|MOUNTAIN VIEW|MORGAN HILL|LOS GATOS"
    r"|LOS ALTOS HILLS|LOS ALTOS|SUNNYVALE|MILPITAS|CAMPBELL|CUPERTINO|GILROY|SARATOGA"
    r"|SAN MARTIN|MONTE SERENO|STANFORD))?\s+CA(?:\s+\d{5}(?:-\d*)?)?$")
# The roll's two-letter street types, in the Census matcher's spelling (each checked
# against it). TR is a terrace here: the county spells its trails out. CM (common)
# is left alone: the matcher writes CMN in Milpitas and CM in San Jose.
_TYPES = {"CL": "CIR", "TR": "TER", "BL": "BLVD", "PY": "PKWY", "HY": "HWY",
             "EX": "EXPY", "LP": "LOOP", "WW": "WALKWAY"}
_UNIT_MARK_RE = re.compile(r"\s+(?=#|(?:APT|UNIT|STE|SUITE|PH|BLDG?)\b)")
_ORDINAL_RE = re.compile(r"^\d+(?:ST|ND|RD|TH)$")
_NUMBERED_ROADS = frozenset({"HWY", "HIGHWAY", "RTE", "ROUTE"})


def _split(row: dict) -> tuple[str | None, list[str], str | None]:
    """``(house number, street words, unit)`` from the one-line situs.

    Most units carry no marker ("SAGINAW TR 101", "EL CAMINO REAL 217", "BRYANT WY
    G"). A last word with a digit is a unit unless it is an ordinal ("E 8TH") or a
    road's number ("HIGHWAY 25"); a last single letter is one only after a street
    type that itself follows a name, so "AVENUE C" stays a street.
    """
    m = _LINE_RE.match(ca._text(row.get("Situs_Address_Full")).upper())
    if not m:
        return None, [], None
    street, *marked = _UNIT_MARK_RE.split(m["street"], maxsplit=1)
    words, unit = street.split(), marked[0] if marked else None
    if unit is None and len(words) > 1:
        before, last = words[-2:]
        numbered = (any(c.isdigit() for c in last) and not _ORDINAL_RE.match(last)
                    and before not in _NUMBERED_ROADS)
        lettered = (len(last) == 1 and last.isalpha() and len(words) > 2
                    and (before in _TYPES or before.lower() in SUFFIXES))
        if numbered or lettered:
            unit = words.pop()
    return m["number"], words, unit


def _address(row: dict) -> str | None:
    number, words, _unit = _split(row)
    if not words:
        return None
    return ca._street(number, words[:-1] + [_TYPES.get(words[-1], words[-1])], None)


def _facts(row: dict) -> ca._Facts:
    """The year, and nothing else: the layer has no use code, area or story count.
    A missing use is silence, not a refusal (Contra Costa's rule for a blank code)."""
    return ca._Facts(home=True, year=ca._year(row.get("Year_Built")))


_COUNTY = ca._County(
    fips="06085", name="Santa Clara",
    attribution=ATTRIBUTION, vintage=DATA_VINTAGE,
    layers=(("parcel", PARCEL_URL),),
    # AGOL_Situs_Search drops the directional ("428 15TH ST" for 428 N 15th St), so
    # it is never read.
    fields="APN,Year_Built,Situs_Address_Full",
    id_field="APN", unit_field="_unit", unit_of=lambda row: _split(row)[2],
    is_record=lambda row: bool(ca._text(row.get("APN"))),
    address_of=_address, facts=_facts,
    bbox=(36.885, 37.491, -122.206, -121.206),
)


@lru_cache(maxsize=4096)
def _lookup_cached(lat: float, lon: float, address: str | None,
                   _bucket: int = 0) -> AssessorRecord | None:
    try:
        return ca._county_lookup(_COUNTY, lat, lon, address)
    except _shared.TruncatedResponse:
        return None     # the same query truncates the same way next time


lookup = guarded_lookup("Santa Clara", _lookup_cached)
