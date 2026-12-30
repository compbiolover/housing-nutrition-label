"""Santa Clara County (San Jose): parcels drawn from the county's public parcel layer.

Parcels carrying a year built, drawn uniformly at random. The layer has no use code,
so this cannot be narrowed to homes: a shop with a year is drawn too, and the
registry's ``scope`` says so on the page. The address is the one-line situs, split by
the adapter's own reader and typed with its unit; a line that reader cannot split is
passed on as written, so it is counted against the adapter instead of hidden. The
layer has no owner or mailing column.
"""

from __future__ import annotations

from housing_label.enrich.assessor import santa_clara as sc
from scripts.benchmark_samplers import allocate, arcgis_random, interior_point, typed, zip_at

ADAPTER = "santa_clara"
ASSESSMENT_YEAR = "current"     # updated weekly; the layer names no roll year

_FIPS = {"06085": "Santa Clara"}
_WHERE = "Year_Built > '0000'"
_FIELDS = "OBJECTID_1,APN,Situs_Address_Full"


def _address(a: dict, pt) -> str:
    line = " ".join(str(a.get("Situs_Address_Full") or "").upper().split())
    street, (_number, _words, unit) = sc._address(a), sc._split(a)
    if not street:
        return line
    # What follows the street and unit: "SAN JOSE CA 95125-5841", city or ZIP optional.
    tail = line[sc._LINE_RE.match(line).end("street"):]
    city, _, zip5 = tail.rpartition(" CA")
    if unit:
        street += " " + (unit if unit[:1] == "#" or " " in unit else f"#{unit}")
    return typed(street, city.strip() or None, "CA", zip5.strip()[:5] or zip_at(*pt))


def draw(rows: int, seed: int):
    out, attempted = [], 0
    for i, (fips, n) in enumerate(sorted(allocate(rows, _FIPS, seed).items())):
        feats, tried = arcgis_random(sc.PARCEL_URL, _WHERE, _FIELDS, n, seed + i,
                                     oid_field="OBJECTID_1")
        attempted += tried
        for f in feats:
            pt = interior_point(f.get("geometry"))
            if pt is None:
                continue
            a = f["attributes"]
            out.append({"fips": fips, "lat": pt[0], "lon": pt[1],
                        "address": _address(a, pt), "source_id": a.get("APN")})
    return out, attempted
