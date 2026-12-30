#!/usr/bin/env python3
"""Building structure lookup — what *kind* of building sits at a lat/lon.

The scoring engine was built on single-family detached parcels and otherwise has
no idea whether an address is a house, a townhome, a stacked condo, or a 200-unit
apartment building. This module resolves that from the **USACE National Structure
Inventory (NSI)** — a keyless national dataset (~123M structures) with, per
building, a FEMA Hazus occupancy class, residential unit count, stories, square
footage, construction material, and year built.

Source: the NSI web API (keyless), queried with a small polygon around the point;
the structure whose footprint most likely contains the geocoded location is
returned (see ``_select_structure``). This is a best-effort enrichment, never a
hard dependency: when NSI has no structure at the point, ``structure_for_point``
returns ``None`` and the caller keeps its single-family default. A transient NSI
outage (the API unreachable) instead raises ``NSIUnavailable`` — distinct from
``None`` so the caller can fall back to defaults *without caching* the degraded
result (which would otherwise pin a wrong label onto the coordinate).

Occupancy classes (Hazus): RES1 = single-family, RES2 = manufactured home,
RES3A–RES3F = multi-family binned by unit count (2, 3–4, 5–9, 10–19, 20–49, 50+),
RES4–RES6 = lodging / institutional, COM*/IND*/… = non-residential.
"""

from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache

from housing_label import utils
from housing_label.config import TIMEOUT, RETRIES, BACKOFF, HEADERS
from housing_label.data._util import num as _num


class NSIUnavailable(RuntimeError):
    """The NSI API could not be reached (every retry failed).

    Distinct from NSI returning *no structures* for a point: a transient outage
    must not look like "no building here", or callers would cache a degraded
    default (single-family) label for that coordinate across the outage. Raised by
    the query layer so ``structure_for_point`` propagates it and the caller can
    fall back to defaults *without* caching the result.
    """

NSI_URL = "https://nsi.sec.usace.army.mil/nsiapi/structures"

# Half-width (degrees) of the query box around the point (~110 m); widened once
# if the first query finds nothing.
_BOX_DEG = 0.0010
_BOX_DEG_WIDE = 0.0028

# Hazus RES3 sub-class → representative residential unit count, used only when the
# NSI ``resunits`` field is missing.
_RES3_UNITS = {"RES3A": 2, "RES3B": 3, "RES3C": 7, "RES3D": 14, "RES3E": 30, "RES3F": 75}

# NSI ``bldgtype`` code → human material.
_MATERIAL = {"W": "wood", "M": "masonry", "C": "concrete", "S": "steel",
             "H": "manufactured", "MH": "manufactured"}

# NSI ``bldgtype`` (5-class Hazus material) → a single-family *construction* /
# exterior-wall value from our vocabulary. This is a coarse mapping — NSI cannot
# distinguish brick vs. block vs. stone, or ICF/SIP — so an auto-filled
# construction is always surfaced as an *estimate*, editable by the user.
# "S" is Hazus's steel class and now maps to our own steel option; it used to fall
# back to "frame", which scored a steel home as wood on energy, durability and
# embodied carbon.
_CONSTRUCTION = {"W": "frame", "M": "brick", "C": "block", "S": "steel",
                 "H": "frame", "MH": "frame"}

# NSI ``found_type`` code → our foundation vocabulary. S=slab, C=crawl,
# B=basement, P=pier, I=pile, F=fill, W=solid wall. Piers/piles read closest to a
# crawlspace (elevated, open below); fill reads as slab-on-grade; a solid
# perimeter wall reads as a partial/unfinished basement.
_FOUND_TYPE = {"S": "slab", "C": "crawl", "B": "full-basement", "P": "crawl",
               "I": "crawl", "F": "slab", "W": "partial-basement"}


def _classify(occtype: str) -> str:
    """Hazus occupancy string → coarse structure_type category."""
    occ = (occtype or "").upper()
    if occ.startswith("RES1"):
        return "single_family"
    if occ.startswith("RES2"):
        return "manufactured"
    if occ.startswith("RES3"):
        return "multifamily"
    if occ.startswith(("RES4", "RES5", "RES6")):
        return "other_residential"
    return "non_residential"


def _units_for(occtype: str, resunits) -> int | None:
    """Best residential unit count: NSI ``resunits`` if present, else the RES3 bin."""
    try:
        n = int(round(float(resunits)))
        if n > 0:
            return n
    except (TypeError, ValueError):
        pass
    return _RES3_UNITS.get((occtype or "").upper()[:5])


# ── Multi-unit auto-detection thresholds ──────────────────────────────────────
# NSI mislabels many garden-apartment complexes as clusters of single-family
# structures (verified: 3720 Spruce Ridge Way, Knoxville → 30 structures sharing
# one 1,332 sqft footprint, zero RES3). Validated against Knoxville/LA/Montpelier
# NSI samples: single-family addresses show ≤2 identical footprints and few/no
# RES3, while apartment/condo sites show 13–30 identical footprints or 15+ RES3.
# (See research/dense-housing-research.md.) Structure *density* is deliberately NOT
# used as a signal — a dense small-town single-family street matches an apartment
# complex on that axis (false positives).
_CLUSTER_MIN = 8         # ≥ this many residential structures sharing one footprint
_RES3_DISTRICT_MIN = 15  # ≥ this many RES3 (multi-family) structures in the box
_DEFAULT_MF_UNITS = 8    # representative unit-count estimate when NSI gives no count


# ── Addressed-structure selection ─────────────────────────────────────────────
# Nearest-centroid alone mis-selects downtown: a geocoded point can sit closer to
# a small adjacent structure's centroid than to a large tower's centroid, which is
# far from its own edges (verified: 67 Madison Ave, Memphis — a 12-story, 157-unit
# tower flips to neighboring commercial structures under a ~40 m geocode shift). We
# instead score each structure by *footprint containment* — distance normalized by
# the structure's footprint radius — so a point inside a big building's footprint
# picks that building. And because this is a *housing* label scored from a typed
# residential address, a residential structure is preferred when several plausibly
# contain the point (a substantial multi-family tower most of all).
_FOOTPRINT_FLOOR_M = 10.0      # minimum footprint radius (m): a div-by-zero guard for
                               # zero-sqft structures and the smallest reach any structure
                               # gets — applied as max(radius, floor), so it never inflates
                               # a large building's own footprint.
_RES_WEIGHT = 0.70            # residential preferred over non-residential (lower score = better)
_RES3_WEIGHT = 0.55          # a multi-family (RES3) structure preferred even among residential


def _footprint_radius_m(sqft) -> float:
    """Radius (m) of a circle with the structure's footprint area (sqft → m²)."""
    a = _num(sqft)
    return math.sqrt(a * 0.092903 / math.pi) if a and a > 0 else 0.0


def _dist_m(p: dict, lat: float, lon: float) -> float | None:
    """Great-circle-ish meters from the point to a structure's centroid (x/y),
    or None when the structure has no usable coordinates."""
    try:
        py, px = float(p["y"]), float(p["x"])
    except (KeyError, TypeError, ValueError):
        return None
    return math.hypot((py - lat) * 111320.0,
                      (px - lon) * 111320.0 * math.cos(math.radians(lat)))


def _select_structure(props_list: list[dict], lat: float, lon: float) -> dict | None:
    """Pick the structure the address most likely refers to: the lowest
    footprint-containment score, with a residential (esp. multi-family) preference."""
    best, best_score = None, float("inf")
    for p in props_list:
        d = _dist_m(p, lat, lon)
        if d is None:
            continue
        score = d / max(_footprint_radius_m(p.get("sqft")), _FOOTPRINT_FLOOR_M)
        occ = str(p.get("occtype") or "").upper()
        if occ.startswith("RES3"):
            score *= _RES3_WEIGHT
        elif occ.startswith("RES"):
            score *= _RES_WEIGHT
        if score < best_score:
            best_score, best = score, p
    return best


def _nsi_query(lat: float, lon: float, half: float) -> list[dict]:
    """Query NSI for a box around the point; return the list of feature property
    dicts (empty when NSI has no structures there). NOT cached — the caller caches
    the small computed result instead of the large feature list.

    Raises ``NSIUnavailable`` when every attempt fails (timeout / connection error
    / HTTP error), so a transient outage is distinguishable from a genuine empty
    result and its degraded label is not cached."""
    d = half
    # NSI's bbox is a closed polygon ring of lon,lat pairs (not a min/max box).
    ring = [(lon - d, lat - d), (lon - d, lat + d), (lon + d, lat + d),
            (lon + d, lat - d), (lon - d, lat - d)]
    bbox = ",".join(f"{x:.5f},{y:.5f}" for x, y in ring)
    for attempt in range(1, RETRIES + 1):
        try:
            r = utils.http_session().get(NSI_URL, params={"fmt": "fc", "bbox": bbox},
                                         headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            feats = (r.json() or {}).get("features") or []
            return [f.get("properties") or {} for f in feats]
        except Exception as exc:  # noqa: BLE001
            if attempt == RETRIES:
                utils.gave_up(NSI_URL, exc)
                raise NSIUnavailable(
                    f"NSI query failed after {RETRIES} attempts: {exc}") from exc
            utils.retry_wait(attempt, BACKOFF)
    return []   # unreachable (loop either returns or raises); kept for the type


def _estimate_units(res3: list[dict]) -> int:
    """Best-effort unit-count estimate for a heuristically detected multi-family
    site: the median Hazus RES3 bin among any nearby RES3 structures, else a
    representative default. Always flagged ``units_confidence="estimated"``."""
    bins = sorted(b for b in (_units_for(p.get("occtype"), p.get("resunits"))
                              for p in res3) if b)
    return int(bins[len(bins) // 2]) if bins else _DEFAULT_MF_UNITS


def _estimate_cluster_units(footprints: Counter) -> int:
    """Unit count for a RES1-cluster site: the number of *templated* (repeated)
    single-family footprints — the apartment units NSI modeled as houses. Footprint
    sizes seen only once are likely stray neighboring houses (not part of the
    complex), so they're excluded. Far closer to reality than the flat default for a
    large complex (e.g. a 30×+30× repeated-footprint site → ~60, not 8), while a
    genuine single-family street can't reach it (no size repeats ≥ _CLUSTER_MIN).

    Floored at ``_DEFAULT_MF_UNITS`` so a borderline count never drops below the
    representative default. Intended only for confirmed RES1-cluster sites (the
    caller gates on ``cluster >= _CLUSTER_MIN``); always ``units_confidence="estimated"``."""
    repeated = sum(cnt for cnt in footprints.values() if cnt >= 2)
    return max(repeated, _DEFAULT_MF_UNITS)


def _cluster_unit(res1: list[dict], footprints: Counter) -> dict | None:
    """A representative single dwelling for an NSI apartment-cluster site (an
    apartment complex NSI modeled as identical single-family footprints): the RES1
    structure at the *modal* footprint size, whose sqft/year describe one unit —
    not the large clubhouse / commercial building the address point may have
    footprint-selected. None when there are no sized RES1 footprints (e.g. a
    RES3-district detection), leaving the caller's fallback in place.

    Deterministic: the modal is the most common finite, positive footprint size,
    ties broken toward the smaller (more unit-like) size; the representative is the
    RES1 closest to it, ties broken toward the smaller footprint."""
    sizes = [(size, cnt) for size, cnt in footprints.items()
             if isinstance(size, (int, float)) and math.isfinite(size) and size > 0]
    if not sizes:
        return None
    modal = max(sizes, key=lambda sc: (sc[1], -sc[0]))[0]   # most common, then smallest
    sized = []
    for p in res1:
        sq = _num(p.get("sqft"))
        if sq is not None and math.isfinite(sq) and sq > 0:
            sized.append((sq, p))
    if not sized:
        return None
    return min(sized, key=lambda t: (abs(t[0] - modal), t[0]))[1]   # closest, then smaller


def _result(props: dict, structure_type, num_units, *, units_confidence, detection,
            drop_shell: bool = False) -> dict:
    """Assemble the structure result dict from the addressed structure's props.

    ``drop_shell`` clears the material/stories for a heuristically detected site,
    where the selected structure is a mislabeled house and its shell is unreliable."""
    stories = _num(props.get("num_story"))
    yr = _num(props.get("med_yr_blt"))
    btype = (props.get("bldgtype") or "").upper()
    material = _MATERIAL.get(btype, "other")
    construction = _CONSTRUCTION.get(btype)
    foundation = _FOUND_TYPE.get((props.get("found_type") or "").upper())
    # NSI per-structure provenance: "P" = from parcel data (observed), otherwise
    # modeled/imputed. Drives the auto-fill's per-field confidence.
    attr_source = (props.get("source") or "").strip().upper() or None
    return {
        "structure_type": structure_type,
        "num_units": num_units,
        "stories": None if drop_shell else (int(stories) if stories else None),
        "sqft": _num(props.get("sqft")),
        "bldg_material": None if drop_shell else material,
        # Shell attributes of the specific (possibly mislabeled) structure — dropped
        # for a cluster-detected site, like material/stories.
        "construction": None if drop_shell else construction,
        "foundation": None if drop_shell else foundation,
        "occtype": props.get("occtype"),
        # med_yr_blt is a census-area MEDIAN, not this building's real year — a
        # plausible estimate only (the true yrbuilt is a restricted NSI field).
        "year_built": int(yr) if yr else None,
        "attr_source": attr_source,
        "source": "NSI",
        "detection": detection,
        "units_confidence": units_confidence,
    }


@lru_cache(maxsize=4096)
def _structure_at(lat: float, lon: float, allow_network: bool) -> dict | None:
    """Resolve the building at a rounded coordinate. Caches the small result dict
    (not the feature list), so repeat coordinates are free without holding NSI
    feature collections in memory."""
    if not allow_network:
        return None
    # Try the narrow box, then widen once — including when the narrow query returned
    # features but none had usable centroids (else those incomplete features would
    # short-circuit the wider query that might have valid ones).
    return (_classify_site(_nsi_query(lat, lon, _BOX_DEG), lat, lon)
            or _classify_site(_nsi_query(lat, lon, _BOX_DEG_WIDE), lat, lon))


def _classify_site(props_list: list[dict], lat: float, lon: float) -> dict | None:
    """Classify the site from a box of NSI features, or None if none are usable."""
    if not props_list:
        return None

    selected = _select_structure(props_list, lat, lon)
    if selected is None:                # no usable coordinates → can't identify a structure
        return None
    selected_type = _classify(selected.get("occtype"))

    # A genuine RES3 at the address → reliable multi-family detection.
    if selected_type == "multifamily":
        return _result(selected, "multifamily",
                       _units_for(selected.get("occtype"), selected.get("resunits")),
                       units_confidence="detected", detection="nsi")

    # Otherwise inspect the whole site. NSI often models an apartment complex as a
    # cluster of identical single-family footprints, or the addressed building is a
    # RES3 that the footprint selection didn't land on — either pattern is a
    # multi-unit site the addressed-structure classification alone would miss.
    res = [p for p in props_list if str(p.get("occtype", "")).upper().startswith("RES")]
    res1 = [p for p in res if str(p.get("occtype", "")).upper().startswith("RES1")]
    res3 = [p for p in res if str(p.get("occtype", "")).upper().startswith("RES3")]
    # Count identical footprints among RES1 only — the mislabel signature is NSI
    # modeling an apartment complex as a cluster of single-family (RES1) structures.
    # RES3 density is handled as the separate district signal below, so it is not
    # folded into the footprint count (which would broaden it into false positives).
    footprints = Counter(round(v) for v in (_num(p.get("sqft")) for p in res1)
                         if v and math.isfinite(v) and v > 0)
    cluster = footprints.most_common(1)[0][1] if footprints else 0
    if cluster >= _CLUSTER_MIN or len(res3) >= _RES3_DISTRICT_MIN:
        # For a RES1-cluster site (an apartment complex modeled as identical
        # single-family footprints), base the kept sqft/year on one representative
        # dwelling, not the possibly large/commercial structure the point
        # footprint-selected — else a single unit reads as the whole complex. Only
        # when the RES1 cluster is the actual signal, though: a pure RES3-district
        # keeps the selected structure so a stray nearby house can't overwrite it.
        # Unit count: from the repeated-footprint count for a RES1 cluster (the
        # templated units), else the RES3 bins for a district.
        if cluster >= _CLUSTER_MIN:
            unit = _cluster_unit(res1, footprints) or selected
            num_units = _estimate_cluster_units(footprints)
        else:
            unit = selected
            num_units = _estimate_units(res3)
        return _result(unit, "multifamily", num_units,
                       units_confidence="estimated", detection="nsi-cluster",
                       drop_shell=True)

    # Single-family / manufactured / other — classify from the addressed structure.
    return _result(selected, selected_type,
                   _units_for(selected.get("occtype"), selected.get("resunits")),
                   units_confidence="detected", detection="nsi")


def structure_for_point(lat: float, lon: float,
                        allow_network: bool = True) -> dict | None:
    """Return the building at (lat, lon) from NSI, or None if unavailable.

    Beyond the addressed structure's Hazus occupancy class (chosen by footprint
    containment, see ``_select_structure``), this recognizes a multi-unit *site*
    that per-structure classification alone would miss: an identical-footprint
    cluster (NSI's signature for a templated apartment complex it modeled as
    single-family structures) or a dense RES3 district. In those
    cases ``units_confidence`` is ``"estimated"`` and ``detection`` is
    ``"nsi-cluster"``, and the shell material/height are left unset (the selected
    structure is a mislabeled house).

    Result keys: ``structure_type`` (single_family | manufactured | multifamily |
    other_residential | non_residential), ``num_units``, ``stories``, ``sqft``,
    ``bldg_material``, ``construction`` (coarse single-family wall type from the
    Hazus material class), ``foundation`` (from NSI ``found_type``), ``occtype``
    (raw Hazus), ``year_built`` (a census-area median, an estimate), ``attr_source``
    (NSI provenance: ``P`` = parcel/observed, else modeled), ``source`` (``NSI``),
    ``detection`` (``nsi`` | ``nsi-cluster``), ``units_confidence`` (``detected`` |
    ``estimated``).

    Returns None when NSI has no usable structure at the point (or off-network).
    Raises ``NSIUnavailable`` when the NSI API itself could not be reached, so the
    caller can fall back to defaults without caching a degraded result.
    """
    if not allow_network:
        return None
    return _structure_at(round(float(lat), 5), round(float(lon), 5), allow_network)
