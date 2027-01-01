#!/usr/bin/env python3
"""Tests for the residential-only screen (non-residential addresses are refused).

A workplace / store / warehouse must not receive a "home" nutrition label. The
guard lives in ``build_label_parts`` (shared by the CLI and the HTTP API) and
fires only when a source *positively* classified the building as non-residential
and nothing positively contradicts it; an unknown building (NSI unavailable / no
match) is never blocked, and a "Residential" USA Structures footprint at the point
vetoes an NSI non-residential call.

Runs without network — a pre-resolved ``Location`` is injected and the location
dimensions are left unscored (``allow_network=False``). This file alone: ``pytest tests/test_residential_screen.py``.
"""

from __future__ import annotations

import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent

from housing_label.simulate.location import Location
from housing_label.simulate.house import (
    build_label_parts, NonResidentialProperty)


def _loc(structure_type, num_units=None, occ_cls=None):
    """A pre-resolved Location (no geocoding) carrying a detected structure type and
    (optionally) a USA Structures footprint occupancy class."""
    return Location(lat=35.13, lon=-89.99, county_fips="47157",
                    tract="47157003100", structure_type=structure_type,
                    num_units=num_units, occ_cls=occ_cls)


def _scores(**kwargs):
    """build_label_parts helper: offline, returns the composite score."""
    _cfg, _r, lbl = build_label_parts(allow_network=False, **kwargs)
    return lbl["composite_score"]


def test_non_residential_address_is_refused():
    """A real address (no preset) NSI flagged non-residential raises."""
    try:
        build_label_parts(location=_loc("non_residential"), allow_network=False)
    except NonResidentialProperty as exc:
        assert exc.structure_type == "non_residential"
        assert "residential" in str(exc).lower()
        return
    raise AssertionError("expected NonResidentialProperty for a non-residential address")


def test_user_message_has_no_cli_or_override_instructions():
    """The shared refusal message is shown verbatim in the website notice, where a
    visitor can't run a CLI flag or set an API param — so it must not mention them.
    The CLI appends its own --allow-non-residential hint separately (see main())."""
    import re
    from housing_label.simulate.house import _NON_RESIDENTIAL_MESSAGE
    lowered = _NON_RESIDENTIAL_MESSAGE.lower()
    for banned in ("--allow-non-residential", "allow_non_residential"):
        assert banned not in lowered, f"user-facing message leaks {banned!r}"
    # "cli" as a standalone word only — an unrelated word like "click" is fine.
    assert not re.search(r"\bcli\b", lowered), "user-facing message mentions the CLI"


def test_allow_override_scores_anyway():
    """allow_non_residential=True bypasses the screen (misclassified real home)."""
    assert _scores(location=_loc("non_residential"), allow_non_residential=True) is not None


def test_preset_is_a_hypothetical_and_bypasses():
    """A preset is a 'what if you built this here' scenario — never screened."""
    assert _scores(location=_loc("non_residential"), preset="baseline") is not None


def test_entered_units_gt_1_are_treated_residential():
    """An entered unit count > 1 asserts a residence (flips to multifamily)."""
    assert _scores(location=_loc("non_residential"), units=2) is not None


def test_residential_address_scores_normally():
    for st in ("single_family", "multifamily", "manufactured", "other_residential"):
        assert _scores(location=_loc(st, num_units=1)) is not None, st


def test_unknown_structure_is_not_blocked():
    """NSI unavailable / no match leaves structure_type None — must still score."""
    assert _scores(location=_loc(None)) is not None


def test_commercial_footprint_screens_unknown_structure():
    """A non-residential footprint OCC_CLS breaks the tie for an UNKNOWN structure
    (NSI had no match) — a store/office typed freehand is refused."""
    try:
        build_label_parts(location=_loc(None, occ_cls="Commercial"), allow_network=False)
    except NonResidentialProperty as exc:
        assert exc.structure_type == "non_residential"
        return
    raise AssertionError("expected refusal for an unknown structure on a Commercial footprint")


def test_a_commercial_footprint_refuses_nobody_while_nsi_is_down():
    """The footprint layer files many apartment buildings as offices or shops. With
    NSI answering, NSI outranks it; with NSI down, it was refusing the residents."""
    loc = _loc(None, occ_cls="Commercial")
    loc.structure_unavailable = True
    assert _scores(location=loc) is not None


def test_an_outage_says_which_facts_are_stand_ins():
    """A full, graded label for a default house must say that is what it is, first,
    and must stop saying it about whatever the reader has filled in."""
    from housing_label.simulate.house import label_payload

    def caveats(down=True, **kw):
        loc = _loc(None)
        loc.structure_unavailable = down
        return label_payload(*build_label_parts(location=loc, allow_network=False, **kw))["caveats"]

    first = caveats()[0]
    assert "isn't responding" in first and "material, size and number of units" in first
    assert "the size and number of units used here are" in caveats(construction="brick")[0]
    assert "the number of units used here is a typical value" in caveats(
        construction="brick", sqft=900)[0]
    for quiet in (caveats(down=False), caveats(construction="brick", sqft=900, units=40),
                  caveats(preset="baseline")):
        assert not any("isn't responding" in c for c in quiet), quiet


def test_commercial_footprint_does_not_override_detected_residence():
    """The footprint OCC_CLS must NOT override a positive NSI residential detection:
    a mixed-use 'Commercial' footprint over NSI-detected apartments (or a detected
    single-family home) still scores. Regression guard for the occ_cls override bug."""
    assert _scores(location=_loc("multifamily", num_units=20, occ_cls="Commercial")) is not None
    assert _scores(location=_loc("single_family", num_units=1, occ_cls="Commercial")) is not None


def test_residential_footprint_class_never_blocks():
    """A Residential/Unclassified OCC_CLS is not in the non-residential set → no block,
    even for an otherwise-unknown structure."""
    assert _scores(location=_loc(None, occ_cls="Residential")) is not None
    assert _scores(location=_loc(None, occ_cls="Unclassified")) is not None


def test_residential_footprint_vetoes_nsi_non_residential():
    """A positive 'Residential' OCC_CLS on the addressed footprint outvotes an NSI
    non-residential classification: the two national datasets disagree about one
    building, and NSI's occupancy is modeled, not observed. Regression guard for
    1614 Jenkinsville-Jamestown Rd, Dyersburg TN — a rural home the live NSI
    typed non-residential while the USA Structures footprint at the rooftop geocode is Residential."""
    assert _scores(location=_loc("non_residential", occ_cls="Residential")) is not None


def test_veto_needs_a_positive_residential_footprint():
    """The veto fires only on a positive 'Residential' reading — an NSI-flagged
    non-residential building is still refused when the footprint is agriculture
    (a real barn), is unmapped, or carries no verdict."""
    for occ_cls in (None, "Agriculture", "Commercial", "Unclassified", "Utility and Misc"):
        try:
            build_label_parts(location=_loc("non_residential", occ_cls=occ_cls),
                              allow_network=False)
        except NonResidentialProperty:
            continue
        raise AssertionError(f"expected refusal for non_residential + occ_cls={occ_cls!r}")


def test_api_maps_refusal_to_422():
    """The HTTP API returns 422 (not 400/502) with the guidance in `detail`."""
    try:
        from fastapi.testclient import TestClient
    except ImportError:
        print("  skip test_api_maps_refusal_to_422 (fastapi not installed)")
        return
    import housing_label.api as api
    from housing_label.simulate.house import _NON_RESIDENTIAL_MESSAGE

    def _fake_build(**kw):
        # Mirror the real guard: refuse only a real address that didn't opt out.
        if kw.get("preset") is None and not kw.get("allow_non_residential"):
            raise NonResidentialProperty(_NON_RESIDENTIAL_MESSAGE,
                                         structure_type="non_residential")
        raise AssertionError("should not reach scoring in this test")

    orig = api.build_label_parts
    api.build_label_parts = _fake_build
    try:
        client = TestClient(api.app)
        r = client.get("/label?lat=35.13&lon=-89.99")
        assert r.status_code == 422, r.status_code
        assert "residential" in r.json()["detail"].lower()
    finally:
        api.build_label_parts = orig


if __name__ == "__main__":
    test_non_residential_address_is_refused()
    test_user_message_has_no_cli_or_override_instructions()
    test_allow_override_scores_anyway()
    test_preset_is_a_hypothetical_and_bypasses()
    test_entered_units_gt_1_are_treated_residential()
    test_residential_address_scores_normally()
    test_unknown_structure_is_not_blocked()
    test_commercial_footprint_screens_unknown_structure()
    test_a_commercial_footprint_refuses_nobody_while_nsi_is_down()
    test_an_outage_says_which_facts_are_stand_ins()
    test_commercial_footprint_does_not_override_detected_residence()
    test_residential_footprint_class_never_blocks()
    test_residential_footprint_vetoes_nsi_non_residential()
    test_veto_needs_a_positive_residential_footprint()
    test_api_maps_refusal_to_422()
    print("residential-screen tests passed")
