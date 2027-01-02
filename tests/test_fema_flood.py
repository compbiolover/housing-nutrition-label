#!/usr/bin/env python3
"""The packed FEMA flood zones: the builder and the reader, end to end.

Runs without network (a small packed file is served from memory).
This file alone: ``pytest tests/test_fema_flood.py``.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
import requests

from housing_label.enrich import fema_flood as ff
from scripts import build_flood_zones as build

AE, SHADED, X = ("AE", None), ("X", "0.2 PCT ANNUAL CHANCE FLOOD HAZARD"), ("X", "AREA OF MINIMAL FLOOD HAZARD")


def _box(west, south, east, north, hole=False):
    """A rectangle as FEMA draws it: clockwise outside, the other way for a hole."""
    ring = [(west, south), (west, north), (east, north), (east, south), (west, south)]
    return ring[::-1] if hole else ring


@pytest.fixture
def serve(monkeypatch, tmp_path):
    """Publish studies, each a list of ((zone, subtype), rings), through the real packer and
    reader. Returns the byte ranges asked for; ``status`` is what the server answers."""
    caches = (ff._flood_zone_at, ff._index, ff._tile)

    def publish(*studies, status=206):
        tiles = {}
        for n, study in enumerate(studies):
            rings = [np.rint(np.array(r) * build.RAW).astype(np.int32) for _, rs in study for r in rs]
            zones = [build.zone_code({"FLD_ZONE": z, "ZONE_SUBTY": s}) for (z, s), rs in study for _ in rs]
            np.savez(tmp_path / f"{n}.npz", areas=len(study), **build.thinned(build.borders(rings, zones)))
            count, parts = build.pack_tiles(tmp_path / f"{n}.npz")
            assert count == len(study)
            for tid, part in parts:
                tiles.setdefault(tid, []).append(part)
        ids = sorted(tiles)
        blobs = [b"".join(tiles[t]) for t in ids]
        np.savez(tmp_path / "index.npz", tile=np.array(ids, np.uint32),
                 size=np.array([len(b) for b in blobs], np.uint32))
        monkeypatch.setattr(ff, "FLOOD_INDEX", tmp_path / "index.npz")
        for c in caches:
            c.cache_clear()
        asked = []

        def get(url, headers, **_):
            first, last = map(int, headers["Range"].removeprefix("bytes=").split("-"))
            asked.append((first, last))
            r = requests.Response()
            r.status_code, r._content = status, b"".join(blobs)[first:last + 1]
            return r
        monkeypatch.setattr(ff.utils, "retry_wait", lambda *a, **k: None)
        monkeypatch.setattr(ff.utils, "http_session", lambda: SimpleNamespace(get=get))
        return asked

    yield publish
    for c in caches:
        c.cache_clear()


def _at(lat, lon):
    found = ff.fetch_flood_zone(lat, lon)
    return found["flood_zone"], found["flood_risk"]


def test_zones_that_share_borders(serve):
    """A river, its 500-year fringe and the land around them, over several tiles."""
    asked = serve([
        (X, [_box(-90.2, 35.0, -90.0, 35.2), _box(-90.12, 35.0, -90.07, 35.2, hole=True)]),
        (SHADED, [_box(-90.12, 35.0, -90.11, 35.2)]),
        (AE, [_box(-90.11, 35.0, -90.07, 35.1)]),       # one zone drawn in two pieces
        (AE, [_box(-90.11, 35.1, -90.07, 35.2)]),
    ])
    for lat in (35.001, 35.049, 35.051, 35.0999, 35.1001, 35.199):
        assert _at(lat, -90.19) == _at(lat, -90.01) == _at(lat, -90.0699) == ("X", "minimal")
        assert _at(lat, -90.115) == ("X", "moderate")
        assert _at(lat, -90.1099) == _at(lat, -90.0701) == _at(lat, -90.09) == ("AE", "high")
    before = len(asked)
    for lat, lon in ((34.99, -90.1), (35.21, -90.1), (35.1, -90.201), (35.1, -89.99), (45.0, -100.0)):
        assert _at(lat, lon) == (None, "unknown"), (lat, lon)
    assert _at(35.05, -90.05) == ("X", "minimal")       # a tile's own corner
    assert len(asked) <= before + 4, "a tile already read is not downloaded again"


def test_a_place_mapped_twice(serve):
    """FEMA sometimes does this, in one study or across two. The copies must not cancel
    each other, and the worse zone wins where they disagree."""
    land = _box(-90.04, 35.01, -90.01, 35.04)
    serve([(X, [land]), (X, [land]), (X, [_box(-90.03, 35.02, -90.005, 35.03)])],
          [(AE, [_box(-90.02, 35.02, -90.015, 35.03)]), (SHADED, [_box(-90.02, 35.02, -90.015, 35.03)])])
    assert _at(35.015, -90.02) == _at(35.025, -90.025) == _at(35.025, -90.007) == ("X", "minimal")
    assert _at(35.025, -90.018) == ("AE", "high")
    assert _at(35.015, -90.007) == (None, "unknown")


def test_thinning_moves_a_border_by_meters_not_more(serve):
    """A wiggly bank, checked either side at 5 m: thinning allows 2, rounding 1."""
    y = np.arange(35.01, 35.04, 0.0001)
    x = -90.02 + 0.002 * np.sin(y * 900)
    bank = list(zip(x, y))
    serve([(AE, [[(-90.04, y[0]), (-90.04, y[-1]), *bank[::-1], (-90.04, y[0])]])])
    off = 5 / (111_195 * np.cos(np.radians(35)))
    for lon, lat in bank[5:-5:7]:
        # the bank slopes, so step well clear of it sideways
        assert _at(lat, lon - 3 * off) == ("AE", "high")
        assert _at(lat, lon + 3 * off) == (None, "unknown")


def test_an_outage_is_raised_and_not_remembered(serve):
    """Unreadable is not "no flood zone here": that would stick for the process's life."""
    study = [(AE, [_box(-90.04, 35.01, -90.01, 35.04)])]
    for status in (404, 200):       # gone; or the server ignored the range
        serve(study, status=status)
        with pytest.raises(ff.FloodDataUnavailable):
            ff.fetch_flood_zone(35.02, -90.02)
    down = ff.utils.http_session
    asked = serve(study)
    up = ff.utils.http_session
    ff.utils.http_session = down
    with pytest.raises(ff.FloodDataUnavailable):
        ff.fetch_flood_zone(35.02, -90.02)
    ff.utils.http_session = up
    assert _at(35.02, -90.02) == ("AE", "high")
    assert _at(45.0, -100.0) == (None, "unknown") and len(asked) == 1, "unmapped: nothing to ask for"


def test_risk_labels():
    assert ff.classify_risk("X", "0.2PCT ANNUAL CHANCE FLOOD HAZARD IN COASTAL ZONE") == "moderate"
    assert ff.classify_risk("X", "1 PCT FUTURE CONDITIONS") == "minimal"
    assert ff.classify_risk("D", None) == ff.classify_risk(None, None) == "unknown"
    assert all(ff.classify_risk(z, "0.2 PCT" if r == "moderate" else None) == r for z, r in ff.ZONES)
