#!/usr/bin/env python3
"""Building-footprint geometry lookup — real area + perimeter at a lat/lon.

Resolves the actual building footprint at a point from **FEMA / Oak Ridge National
Lab USA Structures** — a keyless national inventory of ~125M building footprints
(>450 sq ft) covering all 50 states + DC + territories. This lets the embodied-carbon
model use a home's *real* footprint area and perimeter instead of estimating them
from floor area with a shape factor (P ≈ 4.1·√area).

Source: the national USA Structures view hosted in FEMA's ArcGIS Online org
(keyless, read-only ``Query`` service). We ask for the polygon whose footprint
intersects the geocoded point.

Three data gotchas, all handled here:
  * ``Shape__Area`` / ``Shape__Length`` come back in the service's native **Web
    Mercator** projection (inflated by ~1/cos²(lat) for area), so they are NOT real
    m²/m. We use the ORNL-precomputed ``SQMETERS`` for area, and compute the
    perimeter **geodesically** from the returned lon/lat rings.
  * Geocoders usually return a **parcel/street point, not the rooftop**, so an exact
    point-in-polygon test often misses the building. When it does, we search a box
    around the point and pick the **primary building whose footprint best matches the
    home's expected size** (NSI floor area ÷ stories, when known) — falling back to the
    nearest one — skipping outbuildings and staying within ~40 m.
  * A point may still hit no building (rural / <450 sq ft) → ``None``.

Network/API failure or ``allow_network=False`` degrades gracefully to ``None`` (the
embodied model falls back to its shape-factor estimate), so this is a best-effort
enrichment, never a hard dependency. Attribution: FEMA / ORNL USA Structures
(CC BY 4.0).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache

from housing_label import utils
from housing_label.config import BACKOFF, HEADERS, RETRIES, TIMEOUT

# National USA Structures view (keyless, Query-only). Layer 0 = footprints.
_URL = ("https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/"
        "USA_Structures_View/FeatureServer/0/query")

_EARTH_R_M = 6_371_008.8   # mean Earth radius (m), for the geodesic perimeter


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * _EARTH_R_M * math.asin(math.sqrt(a))


def _ring_perimeter_m(ring: list) -> float:
    """Geodesic perimeter of a lon/lat ring (sum of haversine edge lengths).

    Closes the ring if the service returned it unclosed (last point != first), so the
    final edge back to the start is never dropped."""
    r = ring if ring and ring[0] == ring[-1] else list(ring) + [ring[0]]
    total = 0.0
    for (lon1, lat1), (lon2, lat2) in zip(r, r[1:]):
        total += _haversine_m(lon1, lat1, lon2, lat2)
    return total


def _ring_area_deg2(ring: list) -> float:
    """Planar shoelace area (deg²) of a ring — used only to rank rings, so the outer
    boundary (largest) is chosen over interior holes / multipart pieces."""
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


# Geocoders (e.g. the Census geocoder) usually return a parcel/street point, not
# the rooftop, so an exact point-in-polygon test frequently misses the building.
# When it does, we search a box around the point and pick the addressed home.
_MAX_ASSOC_M = 40.0   # a footprint centroid farther than this isn't this address's home
_DEG_PER_M_LAT = 1.0 / 111_320.0   # meters → degrees latitude


def _num(v) -> float | None:
    """Finite float or None — tolerates the service returning strings / nulls / NaN."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _query(geometry: str, geometry_type: str) -> list[dict]:
    """Return USA Structures features intersecting the geometry (empty on failure).

    Requests the building centroid (LONGITUDE/LATITUDE) and OUTBLDG flag so the
    caller can pick the nearest primary building when several fall in the box."""
    params = {
        "geometry": geometry,
        "geometryType": geometry_type,
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "SQMETERS,OCC_CLS,PRIM_OCC,OUTBLDG,LONGITUDE,LATITUDE",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "json",
    }
    for attempt in range(1, RETRIES + 1):
        try:
            r = utils.http_session().get(_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json() or {}
            if "error" in data:
                # ArcGIS returns HTTP 200 with an error body for transient conditions
                # (rate-limit / overload) — treat it as a failure so the retry/backoff
                # loop gets a chance rather than giving up immediately.
                raise RuntimeError("arcgis error response")
            return data.get("features") or []
        except Exception:  # noqa: BLE001
            if attempt == RETRIES:
                return []
            utils.retry_wait(attempt, BACKOFF)
    return []


def _select_building(feats: list[dict], lat: float, lon: float,
                     expected_m2: float | None) -> dict | None:
    """Pick the addressed home from the buildings in the box: skip outbuildings
    (garages/sheds) and anything beyond ``_MAX_ASSOC_M``, then — since a parcel geocode
    can sit closer to a neighbor than to the home — prefer the footprint whose area
    best matches the home's expected footprint (NSI floor area ÷ stories) when that is
    known, falling back to the nearest centroid otherwise."""
    cands = []
    for f in feats:
        a = f.get("attributes") or {}
        if (a.get("OUTBLDG") or "").upper() == "Y":
            continue
        clon, clat, area = _num(a.get("LONGITUDE")), _num(a.get("LATITUDE")), _num(a.get("SQMETERS"))
        if clon is None or clat is None or area is None or area <= 0:
            continue
        dist = _haversine_m(lon, lat, clon, clat)
        if dist <= _MAX_ASSOC_M:
            cands.append((dist, area, f))
    if not cands:
        return None
    if expected_m2 is not None and expected_m2 > 0:
        # Best area match, with centroid distance as a deterministic tie-breaker so the
        # pick never depends on the service's feature-return order.
        return min(cands, key=lambda c: (abs(c[1] - expected_m2), c[0]))[2]
    return min(cands, key=lambda c: c[0])[2]


def _compact(feature: dict) -> dict:
    """What choosing a building and measuring it need, and nothing else.

    The candidates are memoized so a label can fetch them beside NSI; a raw
    feature carries every polygon ring of every building in the box, and a memo of
    thousands of those is the kind of retained geometry this 512 MB host cannot
    spare (``structure.py`` refuses to cache its feature lists for the same
    reason). So each is reduced on arrival to its attributes and the one number
    the label takes from its geometry: the exterior perimeter.
    """
    a = feature.get("attributes") or {}
    rings = [r for r in ((feature.get("geometry") or {}).get("rings") or []) if len(r) >= 4]
    # A polygon can have multiple rings (holes / multipart); the exterior wall
    # perimeter is the outer boundary — the largest-area ring.
    outer = max(rings, key=_ring_area_deg2) if rings else None
    return {"attributes": {k: a.get(k) for k in
                           ("SQMETERS", "OCC_CLS", "PRIM_OCC", "OUTBLDG", "LONGITUDE", "LATITUDE")},
            "perimeter_m": _ring_perimeter_m(outer) if outer else None}


@lru_cache(maxsize=1024)
def _candidates_at(lat: float, lon: float) -> tuple[dict | None, list[dict]]:
    """``(primary building containing the point, buildings in the box around it)``.

    Everything this module asks the service, and none of it depends on NSI's
    expected footprint — that only chooses among the box's buildings, in
    :func:`_footprint_at`. Split out so a label can fetch these at the same time as
    NSI (see :func:`warm`) instead of waiting for NSI's floor area to arrive first.
    The box is only searched when no primary building contains the point, exactly
    as before, so the split costs no request.
    """
    # 1) Exact: a footprint that contains the geocoded point (rooftop-accurate geocode).
    feats = _query(f"{lon},{lat}", "esriGeometryPoint")
    # Only a PRIMARY building containing the point counts as an exact hit; if the point
    # sits only inside an outbuilding (garage/shed) — or no footprint at all — fall
    # through to the box search for the addressed home nearby.
    primary = [f for f in feats
               if ((f.get("attributes") or {}).get("OUTBLDG") or "").upper() != "Y"]
    if primary:
        # >1 only on a shared edge / overlap; take the largest real footprint.
        best = max(primary, key=lambda f: _num((f.get("attributes") or {}).get("SQMETERS")) or 0.0)
        return _compact(best), []
    # 2) Parcel/street geocode → no containing footprint; pick the addressed home
    # from the primary buildings in a box around the point. Size the box in meters
    # (± _MAX_ASSOC_M, longitude widened by 1/cos(lat), the cos capped at 0.1 so the
    # span stays finite past ~84° — irrelevant for US addresses) so it covers the
    # full acceptance radius rather than a fixed degree span.
    dlat = _MAX_ASSOC_M * _DEG_PER_M_LAT
    dlon = dlat / max(math.cos(math.radians(lat)), 0.1)
    env = json.dumps({"xmin": lon - dlon, "ymin": lat - dlat,
                      "xmax": lon + dlon, "ymax": lat + dlat,
                      "spatialReference": {"wkid": 4326}})
    return None, [_compact(f) for f in _query(env, "esriGeometryEnvelope")]


def warm(lat: float, lon: float) -> None:
    """Fetch the candidates for this point now, for :func:`footprint_for_point` to
    find memoized later. Rounded exactly as that function rounds."""
    _candidates_at(round(float(lat), 6), round(float(lon), 6))


@lru_cache(maxsize=4096)
def _footprint_at(lat: float, lon: float, allow_network: bool,
                  expected_m2: float | None) -> dict | None:
    if not allow_network:
        return None
    best, nearby = _candidates_at(lat, lon)
    contains = best is not None
    if best is None:
        best = _select_building(nearby, lat, lon, expected_m2)
    if best is None:
        return None
    attrs = best.get("attributes") or {}
    area = attrs.get("SQMETERS")
    if not area or area <= 0:
        return None
    perim = best.get("perimeter_m")
    if not perim or perim <= 0:
        return None
    return {
        "footprint_area_m2": round(float(area), 1),
        "footprint_perimeter_m": round(perim, 1),
        "occ_cls": (attrs.get("OCC_CLS") or "").strip() or None,
        # The one building type worth taking from here when NSI has no answer (see
        # resolve_location), and only from the building the point is inside. The
        # merely nearest one is often a neighbor: it called 17 of 50 sampled New
        # York houses apartments, against 6 of 129 houses when the point was inside.
        # "Multi - Family Dwelling" is the service's own spelling.
        "multifamily": contains and (attrs.get("PRIM_OCC") or "").startswith("Multi - Family"),
        "source": "FEMA/ORNL USA Structures",
    }


def footprint_for_point(lat: float, lon: float, allow_network: bool = True,
                        expected_footprint_m2: float | None = None) -> dict | None:
    """Real building footprint at (lat, lon): ``{footprint_area_m2,
    footprint_perimeter_m, occ_cls, multifamily, source}``, or ``None`` when no building is found,
    the service is unavailable, or ``allow_network`` is False.

    ``expected_footprint_m2`` (the home's NSI floor area ÷ stories, if known) helps
    disambiguate when a parcel geocode falls among several buildings — the one whose
    area best matches is preferred over the merely-nearest.

    Area is ORNL's true 2-D ``SQMETERS``; perimeter is geodesic from the footprint
    rings (the service's ``Shape__Area``/``Shape__Length`` are Web-Mercator-distorted
    and deliberately not used)."""
    try:
        latf, lonf = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(latf) and math.isfinite(lonf)):
        return None
    exp = None
    try:
        e = float(expected_footprint_m2)
        if math.isfinite(e) and e > 0:
            exp = round(e, 1)
    except (TypeError, ValueError):
        exp = None
    return _footprint_at(round(latf, 6), round(lonf, 6), bool(allow_network), exp)
