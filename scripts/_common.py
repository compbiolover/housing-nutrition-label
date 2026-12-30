"""What several crosswalk builders and calibrators need: a cached, retried
download, the ACS Summary File readers, and a weighted quantile."""
from __future__ import annotations

import pathlib
import sys
import time

import requests

# ACS GEO_ID prefixes by summary level, and the national row's id in and out.
TRACT_PREFIX = "1400000US"
COUNTY_PREFIX = "0500000US"
NATION_GEOID = "0100000US"
NATIONAL_OUT = "00000"

ATTEMPTS = 4


def download(url: str, dest: pathlib.Path, *, min_size: int = 1024,
             headers: dict | None = None, timeout: float = 180) -> pathlib.Path:
    """Fetch ``url`` to ``dest`` unless a copy of at least ``min_size`` bytes is
    already there. Streamed to a ``.part`` file first, so an interrupted run never
    leaves a truncated file that the next one would take for a cached copy."""
    if dest.exists() and dest.stat().st_size >= min_size:
        print(f"  cached {dest.name} ({dest.stat().st_size/1e6:.1f} MB)", file=sys.stderr)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(ATTEMPTS):
        try:
            with requests.get(url, headers=headers, timeout=timeout, stream=True) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
            tmp.replace(dest)
            print(f"  downloaded {dest.name} ({dest.stat().st_size/1e6:.1f} MB)",
                  file=sys.stderr)
            return dest
        except requests.RequestException as exc:
            print(f"  download attempt {attempt + 1} failed: {exc}", file=sys.stderr)
            tmp.unlink(missing_ok=True)
            if attempt == ATTEMPTS - 1:
                raise
            time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def max_record_count(service: str, headers: dict, default: int = 2000) -> int:
    """An ArcGIS layer's page size, or ``default`` if it will not say."""
    try:
        r = requests.get(service, params={"f": "json"}, headers=headers, timeout=60)
        r.raise_for_status()
        return int(r.json().get("maxRecordCount") or default)
    except (requests.RequestException, ValueError, TypeError):
        return default


def acs_columns(path: pathlib.Path, cols: list[str]) -> dict[str, dict]:
    """GEO_ID -> {col: float} for the wanted cols, tract/county/national rows only.

    ACS suppression jam values (large negatives) become None.
    """
    keep_prefix = (TRACT_PREFIX, COUNTY_PREFIX)
    out: dict[str, dict] = {}
    with path.open(encoding="latin-1") as f:
        header = f.readline().rstrip("\n").split("|")
        idx = {c: header.index(c) for c in cols if c in header}
        missing = [c for c in cols if c not in idx]
        if missing:
            raise SystemExit(f"{path.name}: missing columns {missing}")
        for line in f:
            parts = line.rstrip("\n").split("|")
            geoid = parts[0]
            if not (geoid == NATION_GEOID or geoid.startswith(keep_prefix)):
                continue
            row = {}
            for c, i in idx.items():
                try:
                    v = float(parts[i])
                except (ValueError, IndexError):
                    v = None
                row[c] = v if (v is not None and v > -1e8) else None
            out[geoid] = row
    return out


def acs_estimate(path: pathlib.Path) -> dict[str, float]:
    """GEO_ID → first-column estimate (E001) for all geographies in a table file.

    Returns the national row under the key ``NATION_GEOID`` too. Non-numeric /
    suppressed estimates (negative ACS jam values) are skipped.
    """
    out: dict[str, float] = {}
    with path.open(encoding="latin-1") as f:
        header = f.readline().rstrip("\n").split("|")
        try:
            est_col = header.index([h for h in header if h.endswith("_E001")][0])
        except (ValueError, IndexError):
            raise SystemExit(f"No *_E001 estimate column in {path.name}")
        for line in f:
            parts = line.rstrip("\n").split("|")
            if len(parts) <= est_col:
                continue
            try:
                val = float(parts[est_col])
            except ValueError:
                continue
            if val >= 0:          # ACS uses large negatives as suppression jam values
                out[parts[0]] = val
    return out


def norm_geoid(geo_id: str) -> str:
    """An ACS GEO_ID as the bare GEOID the crosswalks are keyed on."""
    if geo_id == NATION_GEOID:
        return NATIONAL_OUT
    return geo_id.removeprefix(TRACT_PREFIX).removeprefix(COUNTY_PREFIX)


def weighted_quantile(pairs: list[tuple[float, float]], pct: float) -> float:
    """`pairs` sorted by value; pct in 0-100. Lower-weighted-CDF convention."""
    total = sum(w for _, w in pairs)
    if total <= 0:
        raise ValueError("total weight is zero")
    target, acc = total * pct / 100.0, 0.0
    for v, w in pairs:
        acc += w
        if acc >= target:
            return v
    return pairs[-1][0]
