#!/usr/bin/env python3
"""FEMA flood-zone lookup library.

Finds the FEMA flood zone at a coordinate and its simplified risk label. Import
``fetch_flood_zone`` to look up a single point.

Source: FEMA's National Flood Hazard Layer, flood hazard zones, as downloaded in January
2027. ``scripts/build_flood_zones.py`` packs the national layer, thinned to within 2 m,
into one file on this repository's GitHub releases, and a label downloads only the
0.05-degree tile around its point, so no label waits on FEMA's map service.

Flood risk classification
--------------------------
  high     : A, AE, AO, AH, AR, AR/A*, AR/AE, AR/AH, AR/AO, AR/X,
             V, VE, A99  (Special Flood Hazard Areas – 1 % annual chance)
  moderate : X  with ZONE_SUBTY containing "0.2 PCT"  (shaded X, 500-yr zone)
  minimal  : X  (unshaded – outside 0.2 % annual chance flood zone)
  unknown  : D  (area of undetermined flood hazard) or no polygon found
"""

from __future__ import annotations

import pathlib
import zlib
from functools import lru_cache

import numpy as np
import pandas as pd

from housing_label import utils


class FloodDataUnavailable(RuntimeError):
    """The flood file could not be read. NOT the same as "no flood polygon at this point".

    The distinction is the whole point of this class: ``_flood_zone_at`` is
    memoized for the life of the process, and ``lru_cache`` does not memoize a
    raise. Returning the unknown dict for an outage would pin "we don't know"
    onto this coordinate forever — which is exactly what api._may_cache refuses
    to do for six hours one layer up.
    """


# Zones that constitute Special Flood Hazard Areas (high risk)
SFHA_ZONES  = {
    "A", "AE", "AO", "AH", "AR", "A99",
    "V", "VE",
    "AR/A", "AR/AE", "AR/AH", "AR/AO", "AR/X",
}


# What a packed tile calls each zone, worst first: where FEMA maps a place twice, the
# first one here wins. Codes start at 1. Changing this means rebuilding the file.
ZONES = (("VE", "high"), ("V", "high"), ("AE", "high"), ("AO", "high"), ("AH", "high"),
         ("A", "high"), ("A99", "high"), ("X", "moderate"), ("X", "minimal"),
         ("D", "unknown"), ("OPEN WATER", "unknown"))

# The packed copy and the bundled index into it. They are built as a pair: a rebuilt file
# needs a new URL, or deployed indexes point into the wrong bytes.
FLOOD_URL = ("https://github.com/compbiolover/housing-nutrition-label/releases/download/"
             "flood-2027-01/flood_zones.bin")
FLOOD_INDEX = pathlib.Path(__file__).resolve().parents[1] / "data" / "flood_zones_index.npz"
TILES_PER_DEG = 20
STEPS_PER_DEG = 100_000         # stored coordinate precision (~1 m)


# ── Helpers ───────────────────────────────────────────────────────────────────
def classify_risk(zone: str | None, subtype: str | None) -> str:
    """Map a raw FLD_ZONE + ZONE_SUBTY to a simplified risk label."""
    if not zone or pd.isna(zone):
        return "unknown"
    zone = str(zone).strip().upper()
    subtype = str(subtype).strip().upper() if subtype and not pd.isna(subtype) else ""
    if zone in SFHA_ZONES:
        return "high"
    if zone == "X":
        return "moderate" if "0.2" in subtype else "minimal"
    if zone == "D":
        return "unknown"
    # Catch any AR/* variants not explicitly listed
    if zone.startswith("AR/") or zone.startswith("A/"):
        return "high"
    return "unknown"


def tile_id(col, row):
    """One number for the tile ``col`` tiles east of -180 and ``row`` north of -90."""
    return row * 360 * TILES_PER_DEG + col


@lru_cache(maxsize=1)
def _index() -> tuple[np.ndarray, np.ndarray]:
    """(sorted tile ids, byte offset of each tile's start plus the file's end)."""
    with np.load(FLOOD_INDEX) as f:
        return f["tile"], np.concatenate(([0], np.cumsum(f["size"], dtype=np.int64)))


@lru_cache(maxsize=32)
def _tile(col: int, row: int) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """One tile, or None where FEMA has mapped nothing: how many times each zone covers its
    south-west corner, then each border segment's (zone begun, zone ended) and its
    (x0, y0, x1, y1) in steps from that corner."""
    ids, offsets = _index()
    tid = tile_id(col, row)
    k = int(np.searchsorted(ids, tid))
    if k == len(ids) or ids[k] != tid:
        return None
    try:
        left = utils.read_range(FLOOD_URL, int(offsets[k]), int(offsets[k + 1]) - 1)
    except Exception as exc:  # noqa: BLE001
        raise FloodDataUnavailable(f"flood zone read failed: {exc}") from exc
    corner, sides, segments = np.zeros(len(ZONES), np.int64), [], []
    while left:         # one part from each study that reaches this tile
        part = zlib.decompressobj()
        raw, left = part.decompress(left), part.unused_data
        at = len(ZONES)
        corner += np.frombuffer(raw, np.int8, at)
        lines = int.from_bytes(raw[at:at + 4], "little")
        side = np.frombuffer(raw, np.uint8, 2 * lines, at + 4).reshape(2, lines)
        numbers = np.frombuffer(raw, np.uint8, offset=at + 4 + 2 * lines).reshape(4, -1).T.tobytes()
        numbers = np.frombuffer(numbers, "<u4").astype(np.int64)
        length, steps = numbers[:lines], numbers[lines:]
        x, y = np.cumsum((steps >> 1 ^ -(steps & 1)).reshape(2, -1), axis=1)
        line = np.repeat(np.arange(lines), length)
        i = np.flatnonzero(line[:-1] == line[1:])
        sides.append(side[:, line[i]])
        segments.append(np.stack((x[i], y[i], x[i + 1], y[i + 1])))
    return corner, np.concatenate(sides, axis=1), np.concatenate(segments, axis=1)


def fetch_flood_zone(lat: float, lon: float) -> dict:
    """The flood zone at (lat, lon): a dict with keys 'flood_zone' and 'flood_risk'.

    Memoized per rounded point, like the other point enrichers. The dict is copied out
    so a caller can't mutate the shared entry.

    Raises :class:`FloodDataUnavailable` when the file could not be reached, so the
    outage is not what gets memoized. A point genuinely outside the mapped area
    still returns the unknown dict — that answer is real and worth keeping.
    """
    return dict(_flood_zone_at(round(float(lat), 6), round(float(lon), 6)))


@lru_cache(maxsize=4096)
def _flood_zone_at(lat: float, lon: float) -> dict:
    x, y = (lon + 180) * STEPS_PER_DEG, (lat + 90) * STEPS_PER_DEG
    steps = STEPS_PER_DEG // TILES_PER_DEG
    col, row = int((x + 0.5) // steps), int((y + 0.5) // steps)
    tile = _tile(col, row)
    if tile is None:
        return {"flood_zone": None, "flood_risk": "unknown"}
    corner, (begun, ended), (x0, y0, x1, y1) = tile
    x, y = x - col * steps, y - row * steps
    covers = np.concatenate(([0], corner))
    # From the corner north to the point's latitude, then east to the point. Every border
    # crossed puts us in the zone on its far side. The corner is half a step off the grid.
    i = np.flatnonzero((x0 > -0.5) != (x1 > -0.5))
    at = y0[i] + (-0.5 - x0[i]) * (y1[i] - y0[i]) / (x1[i] - x0[i])
    north = i[(at > -0.5) & (at <= y)]
    i = np.flatnonzero((y0 > y) != (y1 > y))
    at = x0[i] + (y - y0[i]) * (x1[i] - x0[i]) / (y1[i] - y0[i])
    east = i[(at > -0.5) & (at <= x)]
    for crossed, into in ((north, x1[north] < x0[north]), (east, y1[east] > y0[east])):
        step = np.where(into, 1, -1)
        np.add.at(covers, begun[crossed], step)
        np.add.at(covers, ended[crossed], -step)
    found = np.flatnonzero(covers[1:] > 0)
    if not len(found):
        return {"flood_zone": None, "flood_risk": "unknown"}
    zone, risk = ZONES[found[0]]
    return {"flood_zone": zone, "flood_risk": risk}
