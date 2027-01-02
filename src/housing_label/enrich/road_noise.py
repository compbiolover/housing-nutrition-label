#!/usr/bin/env python3
"""Transportation noise sources near a lat/lon — how far to the nearest one.

The Noise dimension scores the share of a CENSUS TRACT's residents exposed to
>=60 dB transportation noise. That is a population statistic, and a tract is a
poor unit for it: a rural tract containing one highway corridor reports a nonzero
exposure that belongs to the handful of homes beside the corridor, while every
other parcel in the tract — which may be miles away — inherits it.

True point-level noise is not obtainable. The BTS National Transportation Noise
Map exists as a 30 m raster, but its public ArcGIS service is ``TilesOnly`` (it
renders map images and cannot be queried at a point), the bundled upstream product
is already tract-aggregated, and the national raster is far too large to ship.

What IS obtainable at a point is the geometry of the noise SOURCES: the Census
TIGER/Line files hold every primary road, secondary road and railroad. Distance to the nearest one is a real parcel-level fact, and >=60 dB is a
loud bar that transportation noise only clears close to its source.

So this module answers a narrower question than "how loud is it here" — it answers
"is there anything near enough to be that loud". See ``simulate/dimensions.py`` for
how that is used, and for the limits it is used within.

Distances, and why they are not HUD's
-------------------------------------
HUD's screening distances (24 CFR 51B: 1,000 ft from a busy road, 3,000 ft from a
railroad) are deliberately over-inclusive — they decide when an assessment is
*required*, not where noise actually is. Using them here would be the wrong kind of
conservative: almost every rural parcel sits within 1,000 ft of some state highway,
so nothing would ever resolve.

These are attenuation distances instead, from line-source geometry (roughly
3-4.5 dB per doubling of distance over soft ground, FHWA TNM):

  * a freeway is ~75-80 dBA at 15 m, so >=60 dB reaches a few hundred meters
  * a busy arterial is ~65-70 dBA at 15 m, so >=60 dB reaches tens of meters
  * a local street rarely clears 60 dB L_eq beyond its own right-of-way, which is
    why local roads are not stored at all — including them would flag every
    parcel in the country, since every house is on a road.

The lines are bundled, so nothing here asks the network. ``scripts/build_roads.py``
packs them, thinned to within ``THIN_M`` of the published line; each label unpacks
only the 0.25-degree tile (or few) around its point.

Source: US Census Bureau TIGER/Line Shapefiles (not subject to copyright).
"""

from __future__ import annotations

import math
import pathlib
import zlib
from functools import lru_cache

import numpy as np

SOURCE = "US Census TIGER/Line 2026 (primary/secondary roads, railroads)"
ROADS_PATH = pathlib.Path(__file__).resolve().parents[1] / "data" / "roads.npz"
TILES_PER_DEG = 4
STEPS_PER_DEG = 100_000     # stored coordinate precision (~1 m)
THIN_M = 2.0                # TIGER's own accuracy is no better than several meters

# TIGER feature class codes (MTFCC), with the distance at which each class can still
# plausibly deliver >=60 dB. Local roads (S1400) are deliberately absent — see the
# module docstring. A segment's class is stored as its place here, counting from 1.
_SOURCES = {
    "primary":   ("S1100", 300.0),   # interstates + primary highways
    "secondary": ("S1200", 100.0),   # US/state highways, major arterials
    "rail":      ("R1011", 300.0),   # mainline railroads
}

# How far out to look. Wider than the largest threshold so "nothing within the
# threshold" is a measured absence rather than an artifact of the search radius.
_SEARCH_M = 1200.0
_M_PER_DEG_LAT = 111320.0


def segment_m(px, py, ax, ay, bx, by):
    """Distance from point(s) p to line SEGMENT(s) ab, all in planar meters.

    To the segment and not to its endpoints: a vertex is never closer than the line
    it belongs to, so vertex distance can only OVERstate how far a road is, and
    overstating is exactly what grants the quiet-parcel credit.
    """
    dx, dy = bx - ax, by - ay
    t = ((px - ax) * dx + (py - ay) * dy) / np.maximum(dx * dx + dy * dy, 1e-12)
    t = np.clip(t, 0.0, 1.0)
    return np.hypot(ax + t * dx - px, ay + t * dy - py)


def tile_id(col, row):
    """One number for the tile ``col`` tiles east of -180 and ``row`` north of -90."""
    return row * 360 * TILES_PER_DEG + col


@lru_cache(maxsize=1)
def _packed() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(sorted tile ids, offset of each tile's start plus the end, every tile's bytes)."""
    with np.load(ROADS_PATH) as f:
        return f["tile"], np.concatenate(([0], np.cumsum(f["size"], dtype=np.int64))), f["data"]


@lru_cache(maxsize=32)
def _tile(col: int, row: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One tile's vertices in line order: (lon, lat, class). The class is that of the
    segment arriving from the vertex before; 0 starts a new line."""
    ids, offsets, data = _packed()
    tid = tile_id(col, row)
    k = int(np.searchsorted(ids, tid))
    raw = b""
    if k < len(ids) and ids[k] == tid:
        raw = zlib.decompress(data[offsets[k]:offsets[k + 1]])
    n = len(raw) // 9
    steps = np.frombuffer(raw, np.uint8, 8 * n).reshape(4, 2 * n).T.tobytes()
    x, y = np.cumsum(np.frombuffer(steps, "<i4").reshape(2, n), axis=1, dtype=np.int64)
    return x / STEPS_PER_DEG - 180, y / STEPS_PER_DEG - 90, np.frombuffer(raw, "u1", n, 8 * n)


@lru_cache(maxsize=4096)
def _sources_at(lat: float, lon: float) -> dict:
    dlat = _SEARCH_M / _M_PER_DEG_LAT
    m_per_deg_lon = _M_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.1)
    dlon = _SEARCH_M / m_per_deg_lon
    west, east = (math.floor((lon + d + 180) * TILES_PER_DEG) for d in (-dlon, dlon))
    south, north = (math.floor((lat + d + 90) * TILES_PER_DEG) for d in (-dlat, dlat))
    nearest = dict.fromkeys(_SOURCES, math.inf)
    for row in range(south, north + 1):
        for col in range(west, east + 1):
            x, y, kind = _tile(col, row)
            # Meters east and north of the point: exact enough this close to it.
            x, y = (x - lon) * m_per_deg_lon, (y - lat) * _M_PER_DEG_LAT
            for code, name in enumerate(_SOURCES, 1):
                i = np.flatnonzero(kind == code)
                if len(i):
                    d = segment_m(0.0, 0.0, x[i - 1], y[i - 1], x[i], y[i]).min()
                    nearest[name] = min(nearest[name], float(d))
    within = [n for n, (_code, limit) in _SOURCES.items() if nearest[n] <= limit]
    return {
        "distances_m": {n: round(d, 1) if d <= _SEARCH_M else None for n, d in nearest.items()},
        "within_threshold": within,
        "thresholds_m": {n: limit for n, (_code, limit) in _SOURCES.items()},
        "any_within_threshold": bool(within),
        "source": SOURCE,
    }


def noise_sources_near(lat: float, lon: float) -> dict:
    """Nearest primary road, secondary road and railroad to a point.

    Keys: ``distances_m`` (per class, None when none within 1.2 km),
    ``thresholds_m``, ``within_threshold`` (class names inside their distance),
    ``any_within_threshold``, ``source``.
    """
    return _sources_at(round(float(lat), 6), round(float(lon), 6))
