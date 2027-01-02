#!/usr/bin/env python3
"""Pack EPA's community water system boundaries for the parcel-to-utility lookup.

Downloads every boundary in EPA ORD's service-area layer (about 740 MB, kept in
--cache), drops the systems that are not community systems and thins each boundary.

Output: src/housing_label/data/water_areas.npz. EPA revises the layer a few times a
year; to move to a newer one, set the date in ``water_system._SOURCE``, then run with an
empty cache directory:
    python scripts/build_water_areas.py --cache water_areas_2026_05
"""
import argparse
import json
import pathlib
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from urllib.parse import urlencode

import numpy as np
import requests

from housing_label.enrich.water_system import AREAS_PATH, STEPS_PER_DEG
from scripts._common import download
from scripts.build_roads import thin

URL = ("https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/"
       "Water_System_Boundaries/FeatureServer/0/query")
FIELDS = ("PWSID,PWS_Name,Service_Area_Type,Population_Served_Count,"
          "Model_Method,Data_Provider_Type")
CHUNK = 250         # boundaries per request: few enough that EPA never cuts a page short
THIN_M = 5.0        # a boundary is a utility's or a model's sketch, far rougher than this

# Service_Area_Type values that are NOT a community water system. SDWIS
# community-system compliance does not describe them, and living inside the
# footprint of a school's or campground's own well is not being served by it.
_NON_COMMUNITY = ("non-community", "noncommunity", "transient", "non-transient")


def is_community(attrs: dict) -> bool:
    """True when the feature is a community water system's service area."""
    # The layer's own rows mostly carry a descriptive area type ("Residential Area")
    # or none at all; only an explicit non-community marker excludes one.
    kind = str(attrs.get("Service_Area_Type") or "").strip().lower()
    return not any(marker in kind for marker in _NON_COMMUNITY)


def provenance(attrs: dict) -> str:
    """How this boundary was drawn — authoritative, or EPA-modeled.

    ~40% of the layer is modeled from building footprints, population density and
    service-connection counts. That is a materially weaker claim than a boundary a
    state or utility supplied, and the label should be able to say which it has.
    """
    provider = str(attrs.get("Data_Provider_Type") or "").strip()
    method = str(attrs.get("Model_Method") or "").strip()
    if method:
        return f"EPA-modeled ({method})"
    return provider or "reported boundary"


def pack_area(rings: list) -> tuple[tuple, bytes]:
    """((west, south, east, north), bytes) of one boundary, in coordinate steps, as
    water_system._rings reads it."""
    kept = []
    for ring in rings:
        ring = np.array(ring, float)
        small = thin(ring, THIN_M)
        # A ring thinned to a line would lose its homes, so a tiny one stays as drawn.
        p = np.rint((small if len(small) > 3 else ring) * STEPS_PER_DEG).astype(np.int32)
        kept.append(p[:-1])         # the last vertex repeats the first
    xy = np.concatenate(kept)
    steps = np.diff(xy, axis=0, prepend=0).T.astype(np.int32)
    steps = (steps << 1 ^ steps >> 31).astype("<u4")    # sign in the lowest bit: small stays small
    head = np.array([len(kept), *map(len, kept)], "<u4").tobytes()
    body = np.frombuffer(steps.tobytes(), np.uint8).reshape(-1, 4).T.tobytes()
    return (*xy.min(axis=0), *xy.max(axis=0)), zlib.compress(head + body, 9)


def pack_page(path: pathlib.Path) -> tuple[int, list[tuple]]:
    """(boundaries in one downloaded page, a row for each community system in it)."""
    page = json.loads(path.read_bytes())
    if "features" not in page or page.get("exceededTransferLimit"):
        path.unlink()       # an error or a partial page must not be taken for a cached copy
        raise SystemExit(f"{path.name}: incomplete answer from EPA; run again")
    rows = []
    for f in page["features"]:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings")
        if rings and is_community(a):
            rows.append(((a["PWSID"] or "").strip(), (a["PWS_Name"] or "").strip(),
                         a["Population_Served_Count"] or 0, provenance(a), *pack_area(rings)))
    return len(page["features"]), rows


def columns(rows: list[tuple]) -> dict[str, np.ndarray]:
    pwsid, name, population, drawn, box, blobs = zip(*rows)
    return {"pwsid": np.array([v.encode() for v in pwsid]),
            "name": np.array([v.encode() for v in name]),
            "population": np.array(population, np.int32),
            "provenance": np.array([v.encode() for v in drawn]),
            "box": np.array(box, np.int32),
            "size": np.array([len(b) for b in blobs], np.uint32),
            "data": np.frombuffer(b"".join(blobs), np.uint8)}


def _ask(**params) -> dict:
    r = requests.get(URL, params={"where": "1=1", "f": "json", **params}, timeout=60)
    r.raise_for_status()
    return r.json()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=pathlib.Path, required=True, help="where to keep the downloads")
    cache = ap.parse_args().cache
    expected = _ask(returnCountOnly="true")["count"]
    last = max(_ask(returnIdsOnly="true")["objectIds"])

    def fetch(first: int) -> pathlib.Path:
        query = urlencode({
            "where": f"OBJECTID >= {first} AND OBJECTID < {first + CHUNK}", "outFields": FIELDS,
            "outSR": "4326", "geometryPrecision": "6", "orderByFields": "OBJECTID", "f": "json"})
        return download(f"{URL}?{query}", cache / f"{first:06d}.json", min_size=1)

    with ThreadPoolExecutor(6) as threads:
        paths = list(threads.map(fetch, range(1, last + 1, CHUNK)))
    with ProcessPoolExecutor() as pool:
        counts, pages = zip(*pool.map(pack_page, paths))
    if sum(counts) != expected:
        raise SystemExit(f"{sum(counts):,} boundaries read, EPA has {expected:,}")
    rows = [row for page in pages for row in page]
    np.savez_compressed(AREAS_PATH, **columns(rows))
    print(f"{len(rows):,} community systems of {expected:,}, {AREAS_PATH.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
