#!/usr/bin/env python3
"""National seismic hazard lookup — 2%/50yr & 10%/50yr PGA for any US lat/lon.

Primary source: a bundled copy of the **USGS 2023 National Seismic Hazard Model**
map (CONUS 2023.R2, 0.05° grid, Vs30 760 m/s), read between its grid points. Both
return periods are USGS's own values:
  * 2% in 50 yr  (~2475-yr return period)
  * 10% in 50 yr (~475-yr return period)

This used to ask the live USGS service for the full hazard curve at every address.
That was the slowest thing a label waited on (1-2 s), for a number that changes only
when USGS publishes a new model. ``scripts/build_seismic_grid.py`` builds the grid
and records how closely it matches the service.

Fallback: the USGS ASCE7 design-maps service (2%/50yr MCEG) × a national ratio, for
Alaska, Hawaii and the territories, which are outside the grid. If neither answers,
``get_pga`` returns None and the caller decides (the CLI simulator falls back to the
legacy New Madrid model).
"""

from __future__ import annotations

import math
import pathlib
from functools import lru_cache

import numpy as np

from housing_label.config import TIMEOUT, RETRIES, BACKOFF, HEADERS
from housing_label import utils

GRID_PATH = pathlib.Path(__file__).resolve().parents[1] / "data" / "seismic_pga_grid.npz"
GRID_LAT0, GRID_LON0, GRID_PER_DEG = 24.4, -125.0, 20   # south-west corner; 0.05° apart

USGS_URL = "https://earthquake.usgs.gov/ws/designmaps/asce7-16.json"

# 10%/50yr PGA ≈ this fraction of the 2%/50yr PGA — a national approximation used
# ONLY in the design-maps fallback (the grid carries both).
PGA_10_2_RATIO = 0.43


class SeismicDataUnavailable(RuntimeError):
    """USGS did not answer. NOT "no hazard data for this point".

    The lookup below is memoized for the life of the process and ``lru_cache``
    does not memoize a raise, so an outage must leave by this door rather than as
    a ``None``, which would be remembered long after USGS came back.
    """


# ── Primary: the bundled USGS 2023 NSHM map ─────────────────────────────────────
@lru_cache(maxsize=1)
def _grid() -> np.ndarray:
    """[2%/50yr, 10%/50yr] × lat × lon, in ten-thousandths of a g; 0 = no data."""
    with np.load(GRID_PATH) as f:
        return f["pga"]


def _grid_pga(lat: float, lon: float) -> tuple[float, float] | None:
    """(pga_2pct, pga_10pct) in g between the four surrounding grid points.

    None unless all four carry a value: a missing one is outside USGS's map, and
    averaging the rest would be a guess.
    """
    grid = _grid()
    y, x = (lat - GRID_LAT0) * GRID_PER_DEG, (lon - GRID_LON0) * GRID_PER_DEG
    i, j = math.floor(y), math.floor(x)
    if not (0 <= i < grid.shape[1] - 1 and 0 <= j < grid.shape[2] - 1):
        return None
    cell = grid[:, i:i + 2, j:j + 2]
    if not cell.all():
        return None
    fy, fx = y - i, x - j
    weights = np.outer((1 - fy, fy), (1 - fx, fx))
    p2, p10 = (cell * weights).sum(axis=(1, 2)) / 1e4
    return round(float(p2), 3), round(float(p10), 3)


# ── Fallback: USGS ASCE7 design-maps 2%/50yr (× national ratio) ─────────────────
@lru_cache(maxsize=2048)
def _usgs_pga(lat: float, lon: float) -> float | None:
    """2%/50yr PGA (g, site class B) from USGS design maps.

    None when the response carries no PGA for this point (a real verdict). Raises
    :class:`SeismicDataUnavailable` when the service did not answer.
    """
    params = {"latitude": lat, "longitude": lon,
              "riskCategory": "II", "siteClass": "B", "title": "hnl"}
    for attempt in range(1, RETRIES + 1):
        try:
            r = utils.http_session().get(USGS_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            data = (r.json().get("response") or {}).get("data") or {}
            pga = data.get("pga")
            return float(pga) if pga is not None else None
        except Exception as exc:  # noqa: BLE001
            if attempt == RETRIES:
                raise SeismicDataUnavailable(
                    f"USGS design maps failed after {RETRIES} attempts: {exc}") from exc
            utils.retry_wait(attempt, BACKOFF)
    raise SeismicDataUnavailable("USGS design maps retries exhausted")   # unreachable


# ── Public API ──────────────────────────────────────────────────────────────────
def get_pga(lat: float, lon: float,
            allow_network: bool = True) -> tuple[float, float, str] | None:
    """Return (pga_2pct, pga_10pct, source) for a lat/lon, or None if unavailable."""
    lat, lon = round(float(lat), 3), round(float(lon), 3)
    hz = _grid_pga(lat, lon)
    if hz is not None:
        return hz[0], hz[1], "USGS 2023 NSHM hazard map (2%/50yr + 10%/50yr)"
    if allow_network:
        try:
            pga2 = _usgs_pga(lat, lon)
        except SeismicDataUnavailable:
            pga2 = None
        if pga2 is not None:
            return round(pga2, 3), round(pga2 * PGA_10_2_RATIO, 3), "USGS ASCE7 (2%/50yr) × ratio"
    return None
