#!/usr/bin/env python3
"""Public water system at a lat/lon — which utility, if any, serves this point.

The Water Quality dimension scores EPA SDWIS drinking-water compliance, which is a
property of a **community water system**, and joined it to a parcel by county. That
broadcasts a county aggregate onto every home in it, including homes on a private
well that are not on any system at all — a measurement of a population the
household is not part of. Until now the only way to say so was for the owner to
tell us (``water_source=well``).

This module supplies the missing join. Source: the **EPA Office of Research and
Development Public Water System Service Area Boundaries** — 44,000+ community water
systems covering ~99% of the US population served by one. A point-in-polygon test
returns the PWSID serving that point, or nothing.

The boundaries are bundled, so nothing here asks the network.
``scripts/build_water_areas.py`` packs them, thinned to within 5 m of EPA's own line.

Evidence, not proof
-------------------
EPA is explicit that the layer "cannot definitively determine if a specific
address is served" and should be used as a first step. The ``status`` says only
where the point is:

  * ``{"status": "served", ...}``  — inside a community system's mapped area;
    carries its PWSID.
  * ``{"status": "outside", ...}`` — inside no mapped community area. Evidence of a
    private well, not proof of one: ~40% of the boundaries are EPA-modeled rather
    than authoritative, and a small system may not be mapped at all.

Non-community systems (a campground, a school, a factory) are left out: they
are not what SDWIS's community-water-system compliance measures, and a home inside
one is not served by it.

Attribution: US EPA ORD, Public Water System Service Area Boundaries (v3), MIT
License: ``data/water_areas_license.txt``, which has to ship with the data.
"""

from __future__ import annotations

import pathlib
import zlib
from functools import lru_cache

import numpy as np

_SOURCE = "EPA ORD Public Water System Service Area Boundaries (May 2026)"
AREAS_PATH = pathlib.Path(__file__).resolve().parents[1] / "data" / "water_areas.npz"
STEPS_PER_DEG = 50_000      # stored coordinate precision (~2 m)


@lru_cache(maxsize=1)
def _areas() -> dict[str, np.ndarray]:
    """One row per community system, with where its boundary starts in ``data``."""
    with np.load(AREAS_PATH) as f:
        areas = {name: f[name] for name in f.files}
    areas["start"] = np.concatenate(([0], np.cumsum(areas["size"], dtype=np.int64)))
    return areas


@lru_cache(maxsize=32)
def _rings(k: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One boundary: each vertex's (x, y) in coordinate steps, and which vertex is next."""
    areas = _areas()
    raw = zlib.decompress(areas["data"][areas["start"][k]:areas["start"][k + 1]])
    rings = int.from_bytes(raw[:4], "little")
    sizes = np.frombuffer(raw, "<u4", rings, 4).astype(np.int64)
    n = int(sizes.sum())
    steps = np.frombuffer(raw, np.uint8, 8 * n, 4 + 4 * rings).reshape(4, 2 * n).T.tobytes()
    steps = np.frombuffer(steps, "<u4").astype(np.int64)
    x, y = np.cumsum((steps >> 1 ^ -(steps & 1)).reshape(2, n), axis=1)
    ends = np.cumsum(sizes)
    following = np.arange(1, n + 1)
    following[ends - 1] = ends - sizes      # a ring's last vertex joins back to its first
    return x, y, following


def _inside(k: int, x: float, y: float) -> bool:
    """Whether the point is in the boundary: a line east from it crosses an odd number
    of edges. A hole is just another ring, so this handles those too."""
    xs, ys, following = _rings(k)
    xe, ye = xs[following], ys[following]
    i = np.flatnonzero((ys > y) != (ye > y))
    east = xs[i] + (y - ys[i]) * (xe[i] - xs[i]) / (ye[i] - ys[i]) > x
    return bool(np.count_nonzero(east) % 2)


@lru_cache(maxsize=4096)
def _system_at(lat: float, lon: float) -> dict:
    areas = _areas()
    x, y = lon * STEPS_PER_DEG, lat * STEPS_PER_DEG
    west, south, east, north = areas["box"].T
    near = np.flatnonzero((west <= x) & (x <= east) & (south <= y) & (y <= north))
    serving = [k for k in near.tolist() if _inside(k, x, y)]
    if not serving:
        return {"status": "outside", "pwsid": None, "name": None,
                "population_served": None, "provenance": None, "source": _SOURCE}
    # Overlapping service areas happen (a wholesaler over a retailer). The system
    # serving the most people is the likelier retail provider at a dwelling.
    best = max(serving, key=lambda k: areas["population"][k])
    return {
        "status": "served",
        "pwsid": areas["pwsid"][best].decode() or None,
        "name": areas["name"][best].decode() or None,
        "population_served": int(areas["population"][best]) or None,
        "provenance": areas["provenance"][best].decode(),
        "source": _SOURCE,
    }


def water_system_for_point(lat: float, lon: float) -> dict:
    """The community water system serving (lat, lon), or the fact that none is mapped
    there.

    Result keys: ``status`` (``served`` | ``outside``), ``pwsid``, ``name``,
    ``population_served``, ``provenance`` (reported vs EPA-modeled), ``source``.
    """
    return _system_at(round(float(lat), 6), round(float(lon), 6))
