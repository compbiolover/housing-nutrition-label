"""What ``data/tornado.py`` and ``data/wildfire.py`` share: both read a FEMA
National Risk Index crosswalk with the same columns behind a hazard prefix
(``trnd_`` / ``wfir_``) and return the same dict shape."""
from __future__ import annotations

from housing_label.data._util import num, place_name


def national_average(table, prefix: str) -> float | None:
    """Population-blind national mean EAL rate (the unmapped fallback)."""
    rates = [r for r in (num(row.get(f"{prefix}_eal_rate")) for row in table.values())
             if r is not None]
    return round(sum(rates) / len(rates), 9) if rates else None


def us_result(label: str, rate: float | None) -> dict:
    """National-average fallback (used when no county/tract row resolves)."""
    return {
        "label": label,
        "eal_rate": rate or 0.0,
        "risk_rating": None,
        "resolved": False,
        "geo_level": "us",
    }


def resolved_result(row: dict, geo_level: str, geoid: str, prefix: str,
                    vintage: str) -> dict | None:
    """Build a resolved hazard result from a raw NRI row, or None if it has no rate."""
    rate = num(row.get(f"{prefix}_eal_rate"))
    if rate is None:
        return None
    return {
        "label": f"{place_name(row, geo_level, geoid)} ({vintage})",
        "eal_rate": rate,
        "risk_rating": (row.get(f"{prefix}_risk_rating") or "").strip() or None,
        "resolved": True,
        "geo_level": geo_level,
    }
