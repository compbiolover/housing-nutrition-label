"""scripts/find_sources.py: what counts as a year built, and what a rerun may overwrite."""
from urllib.error import URLError

import pytest

from scripts import find_sources as fs


def _columns(*names, type_="esriFieldTypeInteger"):
    return [n for n, _ in fs.year_columns({"fields": [{"name": n, "type": type_}
                                                      for n in names]})]


def test_year_columns_takes_the_spellings_counties_use():
    real = ["YEARBLT", "YearBuilt", "yr_blt", "YRBUILT", "RESYRBLT", "RESIDENTIAL_YEAR_BUILT",
            "improve_year_built", "CONST_YEAR", "BuildingPrimaryYearBuilt", "AYB"]
    assert _columns(*real) == real


def test_year_columns_leaves_out_effective_years_and_other_things():
    assert _columns("improve_eff_year_built", "EffYearBuilt", "EYB", "YearRemodeled",
                    "RoadYearBuilt", "TaxYear", "YEARANX", "BUILDING") == []
    assert _columns("YEAR_BUILT", type_="esriFieldTypeDate") == []


@pytest.mark.parametrize("filled, recent, status", [
    (80, 5, "candidate"), (80, 0, "stale"), (20, 5, "partial"), (0, 0, "partial")])
def test_classify(filled, recent, status):
    assert fs.classify(100, filled, recent) == status


def test_a_rerun_keeps_the_human_columns_and_the_last_known_source():
    old = {"decision": "held", "note": "terms", "filled": "80", "url": "https://x/0"}
    lost = fs.merge(old, {"status": "token"})
    assert (lost["status"], lost["decision"], lost["note"]) == ("token", "held", "terms")
    assert (lost["filled"], lost["url"]) == ("80", "https://x/0")
    # A server that answered and no longer has the column is news, not an outage.
    assert "url" not in fs.merge(old, {"status": "no_year"})


def test_search_looks_beside_a_service_only_where_one_county_owns_the_directory(monkeypatch):
    own = "https://a.example/rest/services/Roads/MapServer"
    shared = "https://b.example/rest/services/{}/MapServer"
    beside = "https://a.example/rest/services/Parcels/MapServer"
    hit = {"filled": 90, "recent": 3, "rows": 100, "year_field": "YB", "url": beside + "/0"}
    asked = []
    monkeypatch.setattr(fs, "county_units", lambda: {"00001": 100, "00002": 100, "00003": 100})
    monkeypatch.setattr(fs, "probe", lambda s: hit if s == beside else None)
    monkeypatch.setattr(fs, "siblings", lambda s: asked.append(s) or [beside])
    out = fs.search({"00001": {own}, "00002": {shared.format("X")}, "00003": {shared.format("Y")}})
    assert asked == [own]
    assert out["00001"]["status"] == "candidate" and out["00001"]["url"] == hit["url"]
    assert out["00002"] == out["00003"] == {"status": "no_year"}


def test_a_dead_host_is_asked_once_and_a_slow_one_twice():
    calls = []

    def fn(url):
        calls.append(url)
        if "dead" in url:
            raise URLError("no such host")
        if calls.count(url) == 1:
            raise TimeoutError
        return "ok"
    out = fs.run_by_host({u: u for u in ("https://dead.x/1", "https://dead.x/2",
                                         "https://slow.x/1")}, fn)
    assert calls.count("https://dead.x/1") + calls.count("https://dead.x/2") == 1
    assert isinstance(out["https://dead.x/2"], URLError) and out["https://slow.x/1"] == "ok"


def test_one_slow_host_cannot_hold_up_the_search(monkeypatch):
    monkeypatch.setattr(fs, "LANE_SECONDS", -1)
    out = fs.run_by_host({"a": "https://slow.x/1"}, lambda url: "never asked")
    assert isinstance(out["a"], TimeoutError)


def test_a_service_named_for_the_next_county_is_not_this_countys():
    names = {"53077": "Yakima", "53005": "Benton", "41003": "Benton"}
    url = "https://a.example/rest/services/{}/FeatureServer"
    assert fs.names_a_neighbor(url.format("Benton_County_Parcels"), "53077", names)
    assert not fs.names_a_neighbor(url.format("Benton_County_Parcels"), "53005", names)
    assert not fs.names_a_neighbor(url.format("Parcels"), "53077", names)
