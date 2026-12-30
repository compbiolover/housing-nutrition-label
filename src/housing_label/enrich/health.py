"""Census tract lookup for a point, via the U.S. Census Geocoder (free, keyless).

The tract keys the bundled national references (health, socioeconomic,
walkability). Health scores themselves come from ``data/health.py``.
"""

from __future__ import annotations

import logging

from housing_label import utils

# Module logger only — no logging.basicConfig() at import time (library code).
log = logging.getLogger(__name__)

# ── API endpoints ─────────────────────────────────────────────────────────────
GEOCODER_URL = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"

# ── Request settings ──────────────────────────────────────────────────────────
TIMEOUT     = 25     # seconds per HTTP call
MAX_RETRIES = 3
BACKOFF     = 2      # exponential back-off multiplier


# ── Census Geocoder ────────────────────────────────────────────────────────────
class TractLookupUnavailable(RuntimeError):
    """The Census geocoder did not answer. NOT "this point has no tract".

    simulate.dimensions._tract_for memoizes this lookup for the life of the
    process, and lru_cache does not memoize a raise. A cached failure would leave
    every tract-keyed dimension unscored at that coordinate until restart.
    """


def get_census_tract(lat: float, lon: float) -> str | None:
    """Return the 2020 census tract GEOID (11-digit string) for a lat/lon point.

    Uses the U.S. Census Bureau's public geocoder. None when the point falls
    outside a mapped tract — a real answer. Raises
    :class:`TractLookupUnavailable` when the geocoder could not be reached.
    """
    params = {
        "x":         lon,
        "y":         lat,
        "benchmark": "Public_AR_Current",
        "vintage":   "Current_Current",
        "format":    "json",
    }
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = utils.http_session().get(GEOCODER_URL, params=params, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json()
        except Exception as exc:
            log.warning("Geocoder attempt %d/%d: %s", attempt, MAX_RETRIES, exc)
            if attempt == MAX_RETRIES:
                raise TractLookupUnavailable(
                    f"Census geocoder failed after {MAX_RETRIES} attempts: {exc}") from exc
            utils.retry_wait(attempt, BACKOFF)
            continue

        try:
            tracts = data["result"]["geographies"]["Census Tracts"]
            if not tracts:
                return None
            return str(tracts[0]["GEOID"]).zfill(11)
        except (KeyError, IndexError, TypeError):
            return None

    raise TractLookupUnavailable("Census geocoder retries exhausted")   # unreachable
