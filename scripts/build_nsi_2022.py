#!/usr/bin/env python3
"""Pack the 2022 National Structure Inventory into one file a label can read a bit of.

The NSI API has been down since December 2026, so labels read the 2022 release
instead (see enrich/structure.py). The 51 state GeoPackages are 12 GB zipped; this
keeps the nine columns a label uses, groups buildings into 0.05-degree tiles and
compresses each tile on its own. Two outputs:

  <src>/nsi_2022.bin                        every tile, end to end. Attach it to the
                                            GitHub release named in structure.NSI_URL.
  src/housing_label/data/nsi_2022_index.npz which tile is where. Ships with the package,
                                            and only matches the .bin built alongside it.

Get the state files first (the command is in research/dense-housing-research.md), then:
    python scripts/build_nsi_2022.py --src nsi_2022
"""
import argparse
import pathlib
import sqlite3
import tempfile
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from housing_label.enrich.structure import (
    CODES, NSI_INDEX, RECORD, STEPS_PER_DEG, TILES_PER_DEG, tile_id)

STATES = 51     # the 50 states and DC
STEPS = STEPS_PER_DEG // TILES_PER_DEG      # coordinate steps along one side of a tile


def pack_state(path: pathlib.Path) -> tuple[np.ndarray, np.ndarray]:
    """(tile id, record) for every building in one state's zip."""
    code = {col: {v: i for i, v in enumerate(vals)} for col, vals in CODES.items()}
    ids, recs = [], []
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp, zipfile.ZipFile(path) as z:
        db = sqlite3.connect(z.extract(path.name.removesuffix(".zip"), tmp))
        cur = db.execute("SELECT x, y, sqft, num_story, med_yr_blt, occtype, bldgtype, "
                         "found_type, source FROM nsi WHERE x IS NOT NULL AND y IS NOT NULL")
        while rows := cur.fetchmany(500_000):
            x, y, sqft, story, year, *cats = zip(*rows)
            i = np.rint((np.array(x) + 180) * STEPS_PER_DEG).astype(np.int64)
            j = np.rint((np.array(y) + 90) * STEPS_PER_DEG).astype(np.int64)
            rec = np.zeros(len(rows), RECORD)
            rec["x"], rec["y"] = i % STEPS, j % STEPS
            for name, vals in (("sqft", sqft), ("num_story", story), ("med_yr_blt", year)):
                rec[name] = np.rint([v or 0 for v in vals])     # 0 = not recorded
            for name, vals in zip(CODES, cats):
                rec[name] = [code[name][v or ""] for v in vals]  # KeyError on a new code
            ids.append(tile_id(i // STEPS, j // STEPS))
            recs.append(rec)
        db.close()
    return np.concatenate(ids), np.concatenate(recs)


def pack_tile(rec: np.ndarray) -> bytes:
    """One tile, column by column (like values side by side compress far better)."""
    rec = rec[np.lexsort((rec["x"], rec["y"]))]
    return zlib.compress(b"".join(rec[n].tobytes() for n in RECORD.names), 9)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", type=pathlib.Path, required=True)
    src = ap.parse_args().src
    zips = sorted(src.glob("nsi_2022_??.gpkg.zip"), key=lambda p: -p.stat().st_size)
    if len(zips) != STATES:
        raise SystemExit(f"{len(zips)} state files in {src}, expected {STATES}")
    with ProcessPoolExecutor(4) as pool:
        ids, recs = zip(*pool.map(pack_state, zips))
        ids, recs = np.concatenate(ids), np.concatenate(recs)
        order = np.argsort(ids, kind="stable")
        ids, recs = ids[order], recs[order]
        tiles, first = np.unique(ids, return_index=True)
        sizes = []
        with (src / "nsi_2022.bin").open("wb") as f:
            for blob in pool.map(pack_tile, np.split(recs, first[1:]), chunksize=64):
                sizes.append(f.write(blob))
    np.savez_compressed(NSI_INDEX, tile=tiles.astype(np.uint32), size=np.array(sizes, np.uint32))
    print(f"{len(recs):,} buildings, {len(tiles):,} tiles, {sum(sizes):,} bytes "
          f"(largest {max(sizes):,}); index {NSI_INDEX.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
