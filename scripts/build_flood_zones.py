#!/usr/bin/env python3
"""Pack FEMA's flood zones into one file a label can read a bit of.

FEMA's National Flood Hazard Layer is about six million polygons, published one study
(usually a county) at a time. Neighboring zones share a border, so this keeps each
border once with the zone on either side, thins it, and cuts it into 0.05-degree tiles
compressed on their own. Two outputs:

  flood_zones.bin, in --cache                  every tile, end to end. Attach it to the
                                               GitHub release named in fema_flood.FLOOD_URL.
  src/housing_label/data/flood_zones_index.npz which tile is where. Ships with the package,
                                               and only matches the .bin built alongside it.

The download takes hours. Each finished study is kept in --cache, so a run that stops
picks up where it left off. FEMA revises its maps all year; for a newer copy, name a new
release in fema_flood.py and run with an empty cache:
    python scripts/build_flood_zones.py --cache flood_2027_01
"""
import argparse
import pathlib
import time
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import requests

from housing_label.enrich.fema_flood import (
    FLOOD_INDEX, STEPS_PER_DEG, TILES_PER_DEG, ZONES, classify_risk, tile_id)
from scripts.build_roads import thin

URL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
WORKERS = 6         # connections to FEMA at once
PAGE = 200          # flood areas per request
THIN_M = 2.0
SLICE = 3_000_000   # edges matched at a time
RAW = 10_000_000    # steps per degree at which two polygons' shared vertices match
STEPS = STEPS_PER_DEG // TILES_PER_DEG      # coordinate steps along one side of a tile
SESSION = requests.Session()    # FEMA resets many new connections, so keep the ones that work


def ask(tries: int = 8, **params) -> dict:
    """One answer from FEMA, which drops connections often enough to need patience."""
    for attempt in range(tries):
        try:
            r = SESSION.post(URL, data={"f": "json", **params}, timeout=(10, 20 if tries < 8 else 90))
            r.raise_for_status()
            answer = r.json()
            if "error" not in answer:
                return answer
            problem = str(answer["error"])
            if tries < 8:
                break       # usually an answer too big to send, which a retry won't change
        except (requests.RequestException, ValueError) as exc:
            problem = str(exc)
        time.sleep(attempt)
    raise RuntimeError(f"FEMA did not answer: {problem[:200]}")


def areas(ids: list[int]) -> list[dict]:
    """These flood areas, in smaller requests where FEMA can't return them together."""
    want = dict(objectIds=",".join(map(str, ids)), outFields="FLD_ZONE,ZONE_SUBTY",
                returnGeometry="true", outSR="4326", geometryPrecision="7")
    try:
        found = ask(3, **want)["features"]
    except RuntimeError:
        found = []
    if len(found) == len(ids):
        return found
    if len(ids) == 1:       # a few are too big even alone: have FEMA thin those to half a meter
        found = ask(maxAllowableOffset="0.000005", **want)["features"]
        if not found:
            raise RuntimeError(f"FEMA has no flood area {ids[0]}")
        return found
    half = len(ids) // 2
    return areas(ids[:half]) + areas(ids[half:])


def _matched(at: np.ndarray, vertex: np.ndarray, zone: np.ndarray):
    """(vertex it starts from, layer, zone begun * 16 + zone ended) of each edge that is
    still a border once every copy of it, in either direction, is added up."""
    a, b = vertex[at], vertex[at + 1]
    forward = a < b
    low, high = np.minimum(a, b), np.maximum(a, b)
    order = np.lexsort((high, low))
    low, high = low[order], high[order]
    new = np.ones(len(at), bool)
    new[1:] = (low[1:] != low[:-1]) | (high[1:] != high[:-1])
    edge = np.cumsum(new) - 1
    first = order[new]              # the first ring to draw each edge gives its direction
    sign = np.where(forward[order] == forward[first][edge], 1, -1)
    sides, where = np.unique(edge * 16 + zone[at[order]], return_inverse=True)
    net = np.zeros(len(sides), np.int64)
    np.add.at(net, where, sign)

    def layers(kept):
        """Each side of an edge, and a key pairing its nth zone begun with its nth ended."""
        side = np.repeat(sides[kept], np.abs(net[kept]))
        return side & 15, (side >> 4) * 256 + np.arange(len(side)) - np.searchsorted(side >> 4, side >> 4)
    begun, begun_key = layers(net > 0)
    ended, ended_key = layers(net < 0)
    keys = np.union1d(begun_key, ended_key)
    pair = np.zeros(len(keys), np.int64)
    pair[np.searchsorted(keys, begun_key)] += begun * 16
    pair[np.searchsorted(keys, ended_key)] += ended
    return at[first[keys >> 8]], keys & 255, pair


def borders(rings: list[np.ndarray], zones: list[int]) -> list[tuple[int, int, np.ndarray]]:
    """(zone begun, zone ended, vertices) of each stretch of border, walking along it with
    the zone begun on the right.

    FEMA draws an outer ring clockwise and a hole the other way, so a zone is always to
    the right of its own ring. Two rings of one zone back to back cancel out. Where FEMA
    maps a place twice, both copies are kept, so they add up rather than cancel.
    """
    sizes = np.array([len(r) for r in rings])
    xy = np.concatenate(rings)
    vertex = xy[:, 0].astype(np.int64) << 32 | (xy[:, 1].astype(np.int64) + 2 ** 31)
    zone = np.repeat(np.array(zones, np.uint8), sizes)
    drawn = vertex[:-1] != vertex[1:]
    drawn[np.cumsum(sizes)[:-1] - 1] = False        # a ring's last vertex starts nothing
    at = np.flatnonzero(drawn)
    # Both copies of a shared edge land in the same slice, so slices can be matched one at
    # a time: the largest counties have tens of millions of edges.
    slices = len(at) // SLICE + 1
    which = np.minimum(vertex[at], vertex[at + 1]) % slices
    start, layer, pair = (np.concatenate(c) for c in zip(
        *(_matched(at[which == n], vertex, zone) for n in range(slices))))
    order = np.lexsort((start, layer))
    start, layer, pair = start[order], layer[order], pair[order]
    breaks = np.flatnonzero((np.diff(start) != 1) | (np.diff(layer) != 0) | (np.diff(pair) != 0)) + 1
    return [(int(pair[i]) >> 4, int(pair[i]) & 15, xy[start[i]:start[j - 1] + 2])
            for i, j in zip(np.r_[0, breaks], np.r_[breaks, len(start)]) if j > i]


def thinned(lines: list[tuple[int, int, np.ndarray]]) -> dict[str, np.ndarray]:
    """The same borders, thinned, in coordinate steps east of -180 and north of -90."""
    kept, sides = [np.zeros((0, 2), np.int32)], []
    for begun, ended, line in lines:
        p = np.rint((thin(line / RAW, THIN_M) + (180, 90)) * STEPS_PER_DEG).astype(np.int32)
        p = p[np.r_[True, (np.diff(p, axis=0) != 0).any(axis=1)]]
        if len(p) > 1:
            kept.append(p)
            sides.append((begun, ended))
    return {"xy": np.concatenate(kept), "length": np.array([len(p) for p in kept[1:]], np.uint32),
            "sides": np.array(sides, np.uint8).reshape(-1, 2)}


def zone_code(attrs: dict) -> int:
    zone, subtype = attrs["FLD_ZONE"], attrs["ZONE_SUBTY"]
    return ZONES.index((zone, classify_risk(zone, subtype))) + 1    # ValueError on a new zone


def pack_study(study: str, cache: pathlib.Path) -> None:
    """Download and thin one study's flood zones, unless the cache has them."""
    path = cache / f"{study}.npz"
    if path.exists():
        return
    ids = ask(where=f"DFIRM_ID = '{study}'", returnIdsOnly="true")["objectIds"] or []
    rings, zones = [], []
    for i in range(0, len(ids), PAGE):
        for area in areas(ids[i:i + PAGE]):
            for ring in (area.get("geometry") or {}).get("rings", []):
                rings.append(np.rint(np.array(ring, float)[:, :2] * RAW).astype(np.int32))
                zones.append(zone_code(area["attributes"]))
    lines = thinned(borders(rings, zones) if rings else [])
    partial = path.with_suffix(".part")
    with partial.open("wb") as f:
        np.savez(f, areas=len(ids), **lines)
    partial.rename(path)


def pack_tiles(path: pathlib.Path) -> tuple[int, list[tuple[int, bytes]]]:
    """(flood areas in one finished study, its compressed part of every tile it reaches),
    as fema_flood._tile reads them.

    A part starts with how many times each zone covers the tile's south-west corner. From
    there the lookup counts the borders it crosses on its way to the home, so a tile needs
    only the borders that pass through it.
    """
    with np.load(path) as f:
        count, xy, length, sides = int(f["areas"]), f["xy"].astype(np.int64), f["length"], f["sides"]
    if not len(length):
        return count, []
    line = np.repeat(np.arange(len(length)), length)
    at = np.flatnonzero(line[:-1] == line[1:])      # each segment runs from this vertex to the next
    a, b = xy[at], xy[at + 1]
    low, high = np.minimum(a, b) // STEPS, np.maximum(a, b) // STEPS
    wide, tall = (high - low + 1).T
    n = wide * tall
    seg = np.repeat(np.arange(len(at)), n)
    k = np.arange(len(seg)) - np.repeat(np.cumsum(n) - n, n)
    tile = tile_id(low[seg, 0] + k % wide[seg], low[seg, 1] + k // wide[seg])
    order = np.lexsort((seg, tile))
    tile, seg = tile[order], seg[order]
    ids, first = np.unique(tile, return_index=True)
    inside = dict(zip(ids.tolist(), np.split(seg, first[1:])))

    parts = []
    cols = np.arange(low[:, 0].min(), high[:, 0].max() + 1)
    for row in range(low[:, 1].min(), high[:, 1].max() + 1):
        y = row * STEPS - 0.5       # half a step off the grid, so no vertex is ever on it
        i = np.flatnonzero((a[:, 1] > y) != (b[:, 1] > y))
        x = a[i, 0] + (y - a[i, 1]) * (b[i, 0] - a[i, 0]) / (b[i, 1] - a[i, 1])
        i = i[np.argsort(x)]
        up = np.where(b[i, 1] > a[i, 1], 1, -1)
        covers = np.zeros((len(i) + 1, len(ZONES) + 1), np.int64)
        begun, ended = sides[line[at[i]]].T
        np.add.at(covers, (np.arange(1, len(i) + 1), begun), up)
        np.add.at(covers, (np.arange(1, len(i) + 1), ended), -up)
        corner = covers.cumsum(axis=0)[np.searchsorted(np.sort(x), cols * STEPS - 0.5)][:, 1:]
        for col, counts in zip(cols.tolist(), corner):
            tid = tile_id(col, row)
            segs = inside.get(tid, np.zeros(0, np.int64))
            if len(segs) or counts.any():
                parts.append((tid, _part(counts, segs, at, line, sides, xy,
                                         (col * STEPS, row * STEPS))))
    return count, parts


def _part(corner, segs, at, line, sides, xy, origin) -> bytes:
    """One study's part of one tile: the corner, then each run of joined-up segments."""
    new = np.flatnonzero(np.r_[True, (np.diff(segs) > 1) | (np.diff(line[at[segs]]) != 0)][:len(segs)])
    length = np.diff(np.r_[new, len(segs)]) + 1     # vertices: one more than its segments
    v = np.repeat(at[segs[new]] - np.r_[0, np.cumsum(length)[:-1]][:len(new)], length) + np.arange(length.sum())
    steps = np.diff(xy[v] - origin, axis=0, prepend=0).T.astype(np.int32)
    steps = (steps << 1 ^ steps >> 31).astype("<u4")    # sign in the lowest bit: small stays small
    numbers = np.r_[length.astype("<u4"), steps.ravel()].astype("<u4")
    return zlib.compress(
        corner.astype(np.int8).tobytes() + len(new).to_bytes(4, "little")
        + sides[line[at[segs[new]]]].T.tobytes()
        + numbers.view(np.uint8).reshape(-1, 4).T.tobytes(), 9)


def studies() -> list[str]:
    out, last = [], ""
    while True:
        page = ask(where=f"DFIRM_ID > '{last}'", outFields="DFIRM_ID", orderByFields="DFIRM_ID",
                   returnDistinctValues="true", returnGeometry="false")["features"]
        if not page:
            return out
        out += [f["attributes"]["DFIRM_ID"] for f in page]
        last = out[-1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=pathlib.Path, required=True, help="where to keep finished studies")
    cache = ap.parse_args().cache
    cache.mkdir(parents=True, exist_ok=True)
    names, failed = studies(), []
    with ProcessPoolExecutor(WORKERS, max_tasks_per_child=100) as pool:
        jobs = [(name, pool.submit(pack_study, name, cache)) for name in names]
        for n, (name, job) in enumerate(jobs, 1):
            try:
                job.result()
            except (RuntimeError, ValueError) as exc:
                failed.append(name)
                print(f"{name}: {exc}", flush=True)
            if n % 50 == 0:
                print(f"{n} of {len(names)} studies", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} studies failed; run again to retry them")

    tiles, read = {}, 0
    with ProcessPoolExecutor() as pool:
        for count, parts in pool.map(pack_tiles, [cache / f"{name}.npz" for name in names]):
            read += count
            for tid, part in parts:
                tiles.setdefault(tid, []).append(part)
    expected = ask(where="1=1", returnCountOnly="true")["count"]
    if read < 0.999 * expected:     # FEMA may publish a study or two during the download
        raise SystemExit(f"{read:,} flood areas read, FEMA has {expected:,}")
    ids = sorted(tiles)
    with (cache / "flood_zones.bin").open("wb") as f:
        sizes = [f.write(b"".join(tiles[tid])) for tid in ids]
    np.savez_compressed(FLOOD_INDEX, tile=np.array(ids, np.uint32), size=np.array(sizes, np.uint32))
    print(f"{read:,} flood areas (FEMA has {expected:,}), {len(ids):,} tiles, {sum(sizes):,} bytes "
          f"(largest {max(sizes):,}); index {FLOOD_INDEX.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
