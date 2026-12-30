#!/usr/bin/env python3
"""Build the bundled national seismic grid from USGS's published hazard maps.

Reads ONE table — peak ground acceleration at the BC-boundary reference site
(Vs30 760 m/s) — out of the CONUS 2023.R2 data release, and writes
src/housing_label/data/seismic_pga_grid.npz. The release is a 1.9 GB zip; only the
~7 MB holding that table is downloaded, by asking for those byte ranges.

This is the same model version the live nshmp service answers from. Compared at 60
places (2026-12-29), the grid was within 0.3% of it at the median, within 2% at
nine in ten, and 7.4% off at worst.

Source: Altekruse, Powers and Milner (2026), https://doi.org/10.5066/P14VGAV4
(public domain).

Run:  python scripts/build_seismic_grid.py
"""

import io
import zipfile

import numpy as np
import requests

from housing_label.enrich.seismic_lookup import GRID_LAT0, GRID_LON0, GRID_PER_DEG, GRID_PATH

URL = ("https://prod-is-usgs-sb-prod-publish.s3.amazonaws.com/691dfb9ad4be02142cbce6d8/"
       "conus_2023.R2-MPRS-scBC-vs760-0p05.zip")
MEMBER = "conus_2023.R2-MPRS-scBC-vs760-0p05/vs30-760/PGA/map.csv"


class _Remote(io.RawIOBase):
    """A remote file read by byte range, so zipfile fetches only what it opens."""

    def __init__(self, url: str) -> None:
        self.url, self.pos, self.http = url, 0, requests.Session()
        head = self.http.head(url, timeout=60)
        head.raise_for_status()
        self.size = int(head.headers["content-length"])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def readinto(self, buf) -> int:
        if self.pos >= self.size:
            return 0
        last = min(self.pos + len(buf), self.size) - 1
        r = self.http.get(self.url, headers={"Range": f"bytes={self.pos}-{last}"}, timeout=60)
        r.raise_for_status()
        if r.status_code != 206:
            raise RuntimeError("the server ignored the byte range; refusing 1.9 GB")
        buf[:len(r.content)] = r.content
        self.pos += len(r.content)
        return len(r.content)


def main() -> None:
    with zipfile.ZipFile(io.BufferedReader(_Remote(URL), 1 << 20)) as z:
        text = z.read(MEMBER).decode()
    header = text.partition("\n")[0].strip()
    if header != "lon,lat,475.0,975.0,2475.0":
        raise SystemExit(f"unexpected columns: {header}")
    rows = np.loadtxt(io.StringIO(text), delimiter=",", skiprows=1)
    i = np.rint((rows[:, 1] - GRID_LAT0) * GRID_PER_DEG).astype(int)
    j = np.rint((rows[:, 0] - GRID_LON0) * GRID_PER_DEG).astype(int)
    # Ten-thousandths of a g, 0 where USGS publishes nothing. [2% in 50 yr, 10% in 50 yr]
    grid = np.zeros((2, i.max() + 1, j.max() + 1), dtype=np.uint16)
    grid[0, i, j] = np.rint(rows[:, 4] * 1e4)
    grid[1, i, j] = np.rint(rows[:, 2] * 1e4)
    np.savez_compressed(GRID_PATH, pga=grid)
    print(f"Wrote {GRID_PATH} — {len(rows):,} points, {GRID_PATH.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
