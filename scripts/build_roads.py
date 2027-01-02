#!/usr/bin/env python3
"""Pack the nation's highways, arterials and railroads for the noise check.

Downloads the Census TIGER/Line primary-and-secondary-roads file of every state and
territory plus the national rail file (about 315 MB), keeps the feature classes in
``road_noise._SOURCES``, thins each line and groups the segments into 0.25-degree tiles.

Output: src/housing_label/data/roads.npz. Census publishes a new edition yearly; to
move to one, change the year in ``road_noise.SOURCE`` and here, then run:
    python scripts/build_roads.py --cache tiger_2026
"""
import argparse
import pathlib
import re
import struct
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
import requests

from housing_label.enrich.road_noise import (
    _M_PER_DEG_LAT, _SOURCES, ROADS_PATH, STEPS_PER_DEG, THIN_M, TILES_PER_DEG,
    segment_m, tile_id)
from scripts._common import download

YEAR = 2026
BASE = f"https://www2.census.gov/geo/tiger/TIGER{YEAR}"
STEPS = STEPS_PER_DEG // TILES_PER_DEG      # coordinate steps along one side of a tile
CODES = {mtfcc: n for n, (mtfcc, _limit) in enumerate(_SOURCES.values(), 1)}


def read_lines(path: pathlib.Path) -> list[tuple[int, np.ndarray]]:
    """(class code, lon/lat vertices) for every line of a kept class in a shapefile."""
    with zipfile.ZipFile(path) as z:
        shp, dbf = (z.read(path.stem + ext) for ext in (".shp", ".dbf"))
    count, header, width = struct.unpack_from("<IHH", dbf, 4)
    at, field = 1, 32
    while dbf[field:field + 11].split(b"\0")[0] != b"MTFCC":
        at += dbf[field + 16]
        field += 32
    size = dbf[field + 16]
    out, pos = [], 100
    for i in range(count):
        length = 2 * struct.unpack_from(">i", shp, pos + 4)[0]
        cell = header + i * width + at
        code = CODES.get(dbf[cell:cell + size].decode().strip())
        kind, = struct.unpack_from("<i", shp, pos + 8)
        if kind not in (0, 3):      # 0 = no geometry, 3 = PolyLine
            raise ValueError(f"{path.name}: unexpected shape type {kind}")
        if code and kind:
            parts, points = struct.unpack_from("<ii", shp, pos + 44)
            starts = np.frombuffer(shp, "<i4", parts, pos + 52)
            xy = np.frombuffer(shp, "<f8", 2 * points, pos + 52 + 4 * parts).reshape(-1, 2)
            out += [(code, line) for line in np.split(xy, starts[1:])]
        pos += 8 + length
    if pos != len(shp):
        raise ValueError(f"{path.name}: {count} records end at {pos}, not {len(shp)}")
    return out


def thin(line: np.ndarray, within: float = THIN_M) -> np.ndarray:
    """The fewest vertices found that stay ``within`` meters of the line (Douglas-Peucker)."""
    x = line[:, 0] * _M_PER_DEG_LAT * np.cos(np.radians(line[0, 1]))
    y = line[:, 1] * _M_PER_DEG_LAT
    keep = np.zeros(len(line), bool)
    keep[[0, -1]] = True
    todo = [(0, len(line) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d = segment_m(x[a + 1:b], y[a + 1:b], x[a], y[a], x[b], y[b])
        far = int(d.argmax())
        if d[far] > within:
            mid = a + 1 + far
            keep[mid] = True
            todo += [(a, mid), (mid, b)]
    return line[keep]


def without_repeats(lines: list[tuple[int, np.ndarray]]) -> list[tuple[int, np.ndarray]]:
    """The same lines with each stretch of road kept once: one with two names (I-40,
    US-64) is published once for each, and the two often overlap only in part."""
    sizes = [len(line) for _code, line in lines]
    code = np.repeat([code for code, _line in lines], sizes)
    xy = np.concatenate([line for _code, line in lines])
    grid = np.rint((xy + (180, 90)) * 1_000_000).astype(np.int64)      # TIGER's own precision
    vertex = grid[:, 0] << 28 | grid[:, 1]
    starts = np.delete(np.arange(len(xy)), np.cumsum(sizes) - 1)    # a last vertex starts nothing
    ends = np.sort(np.column_stack((vertex[starts], vertex[starts + 1])), axis=1)
    _, first = np.unique(np.column_stack((code[starts], ends)), axis=0, return_index=True)
    fresh = np.zeros(len(xy), bool)         # keep the segment from this vertex to the next
    fresh[starts[first]] = True
    edge = np.flatnonzero(np.diff(fresh, prepend=False))    # each run's start, then its end
    return [(code[i], xy[i:j + 1]) for i, j in edge.reshape(-1, 2)]


def segments(path: pathlib.Path) -> np.ndarray:
    """One file's thinned segments: rows of (class, x0, y0, x1, y1) in coordinate steps."""
    out = []
    for code, line in without_repeats(read_lines(path)):
        p = np.rint((thin(line) + (180, 90)) * STEPS_PER_DEG).astype(np.int32)
        out.append(np.column_stack((np.full(len(p) - 1, code, np.int32), p[:-1], p[1:])))
    return np.concatenate(out)


def pack_tile(seg: np.ndarray) -> bytes:
    """One tile's segments as road_noise._tile reads them: joined up where one starts
    at the end of the last, as differences, and with like bytes side by side (the lowest
    byte of every number, then the next), which compresses far better."""
    new = np.ones(len(seg), bool)
    new[1:] = (seg[1:, :3] != seg[:-1, [0, 3, 4]]).any(axis=1)
    keep = np.column_stack((new, np.ones(len(seg), bool))).ravel()
    xy = seg[:, 1:].reshape(-1, 2)[keep]
    kind = np.column_stack((np.zeros(len(seg), np.uint8), seg[:, 0].astype(np.uint8))).ravel()[keep]
    steps = np.diff(xy, axis=0, prepend=0).T.astype("<i4").tobytes()
    return zlib.compress(np.frombuffer(steps, np.uint8).reshape(-1, 4).T.tobytes() + kind.tobytes(), 9)


def pack(seg: np.ndarray, pool) -> dict[str, np.ndarray]:
    """Every tile's bytes end to end, with which tile is where. A segment goes in each
    tile its bounding box touches, so a tile is never missing a line that crosses it."""
    col, row = np.sort(seg[:, [1, 3]] // STEPS), np.sort(seg[:, [2, 4]] // STEPS)
    ids, which = [], []
    for dc in range(np.ptp(col, axis=1).max() + 1):
        for dr in range(np.ptp(row, axis=1).max() + 1):
            hit = np.flatnonzero((col[:, 0] + dc <= col[:, 1]) & (row[:, 0] + dr <= row[:, 1]))
            ids.append(tile_id(col[hit, 0] + dc, row[hit, 0] + dr))
            which.append(hit)
    ids, which = np.concatenate(ids), np.concatenate(which)
    order = np.lexsort((which, ids))
    tiles, first = np.unique(ids[order], return_index=True)
    blobs = list(pool.map(pack_tile, np.split(seg[which[order]], first[1:])))
    return {"tile": tiles.astype(np.uint32), "size": np.array([len(b) for b in blobs], np.uint32),
            "data": np.frombuffer(b"".join(blobs), np.uint8)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=pathlib.Path, required=True, help="where to keep the downloads")
    cache = ap.parse_args().cache
    listing = requests.get(f"{BASE}/PRISECROADS/", timeout=60)
    listing.raise_for_status()
    names = sorted(set(re.findall(rf"tl_{YEAR}_\d\d_prisecroads\.zip", listing.text)))
    if len(names) != 56:        # 50 states, DC and five territories
        raise SystemExit(f"expected 56 state files, found {len(names)}")
    urls = [f"{BASE}/RAILS/tl_{YEAR}_us_rails.zip"]        # the largest, so packed first
    urls += [f"{BASE}/PRISECROADS/{n}" for n in names]
    with ThreadPoolExecutor(4) as threads:
        paths = list(threads.map(lambda u: download(u, cache / u.rsplit("/", 1)[1]), urls))
    with ProcessPoolExecutor() as pool:
        seg = np.concatenate(list(pool.map(segments, paths)))
        packed = pack(seg, pool)
    np.savez(ROADS_PATH, **packed)
    print(f"{len(seg):,} segments, {len(packed['tile']):,} tiles, "
          f"{ROADS_PATH.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
