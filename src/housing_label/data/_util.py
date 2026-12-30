"""Small shared helpers for the bundled-data lookup modules (``data/*``).

The cell coercion, the small-CSV loader and the county / tract fallback chain
they would otherwise each copy.
"""
from __future__ import annotations

import csv
import pathlib

import numpy as np


def num(v) -> float | None:
    """Coerce a CSV cell to ``float``; return ``None`` for blank/None/non-numeric."""
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def interp(x: float, xs, ys) -> float:
    """Piecewise-linear interpolation of ``(xs, ys)`` at ``x``, flat outside the range.

    ``xs`` must be **strictly** increasing. On a repeated anchor numpy resolves to
    the later ``y`` while the hand-rolled loops this replaced resolved to the
    earlier one, so the two are not interchangeable for a curve that repeats an
    anchor — ``data/national_percentile.py`` keeps its own loop for exactly that
    reason (its durability curve is data-derived and does repeat anchors).

    Returns a plain ``float``: ``np.interp`` hands back ``np.float64``, which
    ``json.dumps`` refuses.
    """
    return float(np.interp(x, xs, ys))


def geoid_rows(path: pathlib.Path) -> dict[str, dict]:
    """A small bundled CSV as {5-digit zero-padded ``geoid``: raw row}; {} if absent."""
    table: dict[str, dict] = {}
    if not path.exists():
        return table
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            raw = (row.get("geoid") or "").strip()
            if raw:       # a blank padded to "00000" would clobber the national row
                table[raw.zfill(5)] = row
    return table


def place_name(row: dict, geo_level: str, geoid: str) -> str:
    """"Shelby, Tennessee" for a county row, "Census Tract … (Shelby, Tennessee)" for a tract."""
    name = (row.get("county_name") or "").strip()
    state = (row.get("state") or "").strip()
    place = f"{name}, {state}".strip(", ") or geoid
    return f"Census Tract {geoid} ({place})" if geo_level == "tract" else place


def resolve_county(county_fips: str | None, table, resolved, fallback) -> dict:
    """County → national. ``resolved(row, geo_level, geoid)`` shapes a row, or
    returns None when the row is unusable; ``fallback()`` is the national result."""
    fips = str(county_fips).strip().zfill(5) if county_fips else None
    row = table().get(fips) if fips else None
    result = resolved(row, "county", fips) if row is not None else None
    return result or fallback()


def resolve_tract(tract_geoid: str | None, table, resolved, for_county) -> dict:
    """Tract → its county (the GEOID's first 5 digits) → whatever that falls back to."""
    geoid = str(tract_geoid).strip().zfill(11) if tract_geoid else None
    row = table().get(geoid) if geoid else None
    result = resolved(row, "tract", geoid) if row is not None else None
    return result or for_county(geoid[:5] if geoid else None)
