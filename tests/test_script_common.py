"""The build scripts' shared helpers, and the NRI builder run for both hazards."""
from __future__ import annotations

import csv
import sys

import pytest
import requests

import scripts._common as C
import scripts.build_nri as nri


class _Response:
    def __init__(self, *, body=b"", payload=None):
        self.body, self.payload = body, payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload

    def iter_content(self, chunk_size):
        yield self.body[:2]
        if self.body == b"cut":
            raise requests.ConnectionError("dropped mid-file")
        yield self.body[2:]


def test_a_dropped_download_is_retried_and_leaves_no_partial_file(tmp_path, monkeypatch):
    bodies = iter([b"cut", b"whole file"])
    monkeypatch.setattr(C.requests, "get", lambda *a, **k: _Response(body=next(bodies)))
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    dest = tmp_path / "cache" / "table.dat"
    assert C.download("https://x", dest, min_size=5).read_bytes() == b"whole file"
    assert [p.name for p in dest.parent.iterdir()] == ["table.dat"]
    C.download("https://x", dest, min_size=5)       # cached: `bodies` is exhausted


def test_acs_readers_drop_suppressed_values(tmp_path):
    table = tmp_path / "t.dat"
    table.write_text("GEO_ID|T_E001|T_M001\n"
                     "0100000US|10|1\n"
                     "0500000US47157|-666666666|1\n"
                     "0400000US47|7|1\n"
                     "1400000US47157000100|3.5|1\n")
    assert C.acs_estimate(table) == {
        "0100000US": 10, "0400000US47": 7, "1400000US47157000100": 3.5}
    rows = C.acs_columns(table, ["T_E001"])         # no state rows
    assert {C.norm_geoid(g): r["T_E001"] for g, r in rows.items()} == {
        "00000": 10, "47157": None, "47157000100": 3.5}


@pytest.mark.parametrize("hazard, prefix", [("tornado", "TRND"), ("wildfire", "WFIR")])
def test_the_nri_builder_reads_and_names_its_own_hazards_fields(
        hazard, prefix, tmp_path, monkeypatch):
    def get(url, params, **kwargs):
        if not url.endswith("/query"):
            return _Response(payload={"maxRecordCount": 2000})
        wanted = params["outFields"].split(",")
        values = {f"{prefix}_AFREQ": 0.5, f"{prefix}_HLRB": 0.01,
                  f"{prefix}_RISKR": "Very High", "COUNTY": "Shelby", "STATE": "Tennessee",
                  "STCOFIPS": "47157", "TRACTFIPS": "47157000100"}
        return _Response(payload={"features": [{"attributes": {k: values[k] for k in wanted}}]})

    monkeypatch.setattr(requests, "get", get)
    out = tmp_path / "county.csv"
    monkeypatch.setattr(sys, "argv", ["build_nri.py", hazard, "--county", "47157",
                                      "--county-out", str(out),
                                      "--tract-out", str(tmp_path / "tract.csv.gz")])
    assert nri.main() == 0
    col = prefix.lower()
    assert list(csv.DictReader(out.open())) == [{
        "geoid": "47157", "geo_level": "county", "county_name": "Shelby",
        "state": "Tennessee", f"{col}_afreq": "0.5", f"{col}_hlrb": "0.01",
        f"{col}_eal_rate": "0.005", f"{col}_risk_rating": "Very High"}]
