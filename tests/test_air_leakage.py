"""Air leakage as an energy input, and the Building grade range a guessed year leaves.

Offline: real tracts, pre-joined geography. This file alone: ``pytest tests/test_air_leakage.py``.
"""

import csv
import pathlib
import re

import pytest
from fastapi.testclient import TestClient

from housing_label.api import app
from housing_label.badge import render_badge
from housing_label.data.resstock_eui import air_leakage_factor as factor
from housing_label.label_svg import render_sheet
from housing_label.simulate.house import (
    ACH50_MAX, ACH50_MIN, DRAFTS, build_label_parts, label_payload,
)

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_GEO = {"state_fips": "47", "county_fips": "47157", "tract": "47157003100"}


def _score(**fields):
    return label_payload(*build_label_parts(
        lat=35.15, lon=-89.85, geography=_GEO, allow_network=False, **fields))


def _dim(payload, key):
    return next(d["score"] for d in payload["dimensions"] if d["key"] == key)


def test_factor_is_neutral_until_someone_reports_something():
    assert factor("5A", "2010_plus", "sf_detached") == 1.0
    assert factor("5A", "2010_plus", "sf_detached", ach50=7) == 1.0      # the median


def test_leakier_costs_more_and_more_still_in_the_cold():
    tight, leaky = (factor("5A", "2010_plus", "sf_detached", ach50=a) for a in (1, 20))
    assert tight < 1 < leaky
    assert factor("2A", "2010_plus", "sf_detached", ach50=20) < leaky
    # A measurement outranks an impression.
    assert factor("5A", "2010_plus", "sf_detached", ach50=1, drafts="often") == tight


def test_draft_factors_are_the_surveys_and_average_out_to_the_typical_home():
    f = {d: factor("5A", "2010_plus", "sf_detached", drafts=d) for d in DRAFTS}
    assert f["never"] < 1 < f["sometimes"] < f["often"]
    with (_ROOT / "src/housing_label/data/recs_drafts.csv").open() as fh:
        rows = {r["answer"]: r for r in csv.DictReader(fh)}
    assert set(rows) == set(DRAFTS)
    homes = sum(int(r["homes"]) for r in rows.values())
    assert sum(f[d] * int(rows[d]["homes"]) for d in DRAFTS) / homes == pytest.approx(1, abs=0.005)


def test_every_zone_type_and_vintage_resolves_to_a_positive_factor():
    for zone in ("1A", "2B", "3C", "4A", "5B", "6A", "7", "8", None):
        for kind in ("sf_detached", "sf_attached", "mf_2_4", "mf_5plus", "mobile_home"):
            for era in ("pre_1950", "1950_1979", "1980_1999", "2000_2009", "2010_plus", "unknown"):
                assert 0 < factor(zone, era, kind, ach50=ACH50_MIN) < 1
                assert factor(zone, era, kind, ach50=ACH50_MAX) > 1


def test_drafts_lower_a_new_homes_scores_but_not_its_durability():
    typical, drafty = _score(year_built=2024), _score(year_built=2024, drafts="often")
    for key in ("energy", "environmental"):
        assert _dim(drafty, key) < _dim(typical, key)
    assert _dim(drafty, "durability") == _dim(typical, "durability")
    assert drafty["construction_score"] < typical["construction_score"]
    assert typical["details"]["energy"][-1]["value"] == (
        "Typical for a 2024 home; workmanship not checked")
    assert typical["confidence"]["energy"] == "moderate"


def test_only_a_test_result_lifts_the_confidence_cap():
    known = dict(year_built=2024, sqft=2000, foundation="slab")
    assert _score(**known, drafts="never")["confidence"]["energy"] == "moderate"
    assert _score(**known, ach50=3)["confidence"]["energy"] == "high"


def test_a_tight_result_is_not_credited_twice():
    def eui(**kw):       # not the score, which tops out at 100 for a passive house
        return _score(preset="icf-passive", **kw)["metrics"]["eui_kbtu_sqft_yr"]
    assert eui(ach50=0.6) == eui()
    assert eui(ach50=20) > eui()


def test_a_guessed_year_shows_the_building_grade_as_a_range_everywhere():
    p = _score()
    span = p["construction_range"]
    assert re.fullmatch(r"[A-D]–[B-F]", span["grades"]) and span["low"] < span["high"]
    assert span["low"] <= p["construction_score"] <= span["high"]
    for svg in (render_badge(p), render_badge(p, style="compact"), render_sheet(p)):
        assert f">{span['grades']}</text>" in svg
    assert _score(year_built=1950)["construction_range"] is None


def test_bad_values_are_refused():
    client = TestClient(app)
    for bad in ("ach50=0", "ach50=51", "ach50=nan", "drafts=lots"):
        assert client.get(f"/label?lat=35.1&lon=-89.9&{bad}").status_code == 400, bad
    with pytest.raises(ValueError):
        _score(ach50=500)


def test_the_form_accepts_what_the_scorer_does():
    form = (_ROOT / "docs" / "label-form.js").read_text(encoding="utf-8")
    attrs = re.search(r'key: "ach50".*?attrs: \'([^\']*)\'', form, re.S).group(1)
    assert f'min="{ACH50_MIN}"' in attrs and f'max="{ACH50_MAX}"' in attrs
    options = re.search(r'key: "drafts".*?options: (\[.*?\]\])', form, re.S).group(1)
    assert all(f'"{d}"' in options for d in DRAFTS)
