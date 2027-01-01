#!/usr/bin/env python3
"""Pack the 2026 National Structure Inventory into one file a label can read a bit of.

USACE publishes the 2026 release as one national GeoPackage (54 GB unzipped); this
keeps the ten columns a label uses, groups buildings into 0.05-degree tiles and
compresses each tile on its own. Two outputs:

  nsi_2026.bin, beside the GeoPackage       every tile, end to end. Attach it to the
                                            GitHub release named in structure.NSI_URL.
  src/housing_label/data/nsi_2026_index.npz which tile is where. Ships with the package,
                                            and only matches the .bin built alongside it.

Get the GeoPackage first (research/dense-housing-research.md says how), then:
    python scripts/build_nsi_2026.py --src nsi_2026/nsi2026_public.gpkg
"""
import argparse
import pathlib
import sqlite3
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from housing_label.enrich.structure import (
    CODES, NSI_INDEX, RECORD, STEPS_PER_DEG, TILES_PER_DEG, tile_id)

CHUNK = 500_000     # row ids read at a time
STEPS = STEPS_PER_DEG // TILES_PER_DEG      # coordinate steps along one side of a tile
NUMBERS = ("sqft", "num_story", "med_yr_blt", "resunits")


def pack_rows(path: pathlib.Path, first: int) -> tuple[np.ndarray, np.ndarray]:
    """(tile id, record) for the buildings whose row id is in one CHUNK."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = db.execute(f"SELECT x, y, {', '.join((*NUMBERS, *CODES))} FROM nsi "
                      "WHERE fd_id >= ? AND fd_id < ? AND x IS NOT NULL AND y IS NOT NULL",
                      (first, first + CHUNK)).fetchall()
    db.close()
    rec = np.zeros(len(rows), RECORD)
    if not rows:
        return np.zeros(0, np.int64), rec
    x, y, *cols = zip(*rows)
    i = np.rint((np.array(x) + 180) * STEPS_PER_DEG).astype(np.int64)
    j = np.rint((np.array(y) + 90) * STEPS_PER_DEG).astype(np.int64)
    rec["x"], rec["y"] = i % STEPS, j % STEPS
    for name, vals in zip(NUMBERS, cols):
        v = np.rint([v or 0 for v in vals])     # 0 = not recorded
        if v.min() < 0 or v.max() > np.iinfo(RECORD[name]).max:
            raise ValueError(f"{name} {v.min()} to {v.max()} does not fit {RECORD[name]}")
        rec[name] = v
    for (name, known), vals in zip(CODES.items(), cols[len(NUMBERS):]):
        code = {v: n for n, v in enumerate(known)}
        rec[name] = [code[v or ""] for v in vals]       # KeyError on a new code
    return tile_id(i // STEPS, j // STEPS), rec


def pack_tile(rec: np.ndarray) -> bytes:
    """One tile, column by column (like values side by side compress far better)."""
    rec = rec[np.lexsort((rec["x"], rec["y"]))]
    return zlib.compress(b"".join(rec[n].tobytes() for n in RECORD.names), 9)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", type=pathlib.Path, required=True)
    src = ap.parse_args().src.resolve()
    db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    low, high = db.execute("SELECT (SELECT min(fd_id) FROM nsi), (SELECT max(fd_id) FROM nsi)").fetchone()
    expected, = db.execute("SELECT feature_count FROM gpkg_ogr_contents WHERE table_name = 'nsi'").fetchone()
    db.close()
    starts = range(low, high + 1, CHUNK)
    with ProcessPoolExecutor(4) as pool:
        ids, recs = zip(*pool.map(pack_rows, [src] * len(starts), starts))
        ids, recs = np.concatenate(ids), np.concatenate(recs)
        if len(recs) != expected:
            raise SystemExit(f"{len(recs):,} buildings read, the file says {expected:,}")
        order = np.argsort(ids, kind="stable")
        ids, recs = ids[order], recs[order]
        tiles, first = np.unique(ids, return_index=True)
        sizes = []
        with (src.parent / "nsi_2026.bin").open("wb") as f:
            for blob in pool.map(pack_tile, np.split(recs, first[1:]), chunksize=64):
                sizes.append(f.write(blob))
    np.savez_compressed(NSI_INDEX, tile=tiles.astype(np.uint32), size=np.array(sizes, np.uint32))
    print(f"{len(recs):,} buildings, {len(tiles):,} tiles, {sum(sizes):,} bytes "
          f"(largest {max(sizes):,}); index {NSI_INDEX.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
