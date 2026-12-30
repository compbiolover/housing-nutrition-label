"""Machinery every assessor adapter needs, so no adapter reimplements the risky parts.

Why this module exists
----------------------
The first adapter (Cook County, IL) worked out — over several review rounds and
three distinct bugs in one comparison function — how to decide *which parcel* an
address refers to without ever confidently naming the wrong one. That reasoning is
the dangerous part of an adapter, not the field mapping: a wrong parcel produces a
neighbor's house tagged ``observed`` at high confidence, which is strictly worse
than the area typical it replaces, because the reader has no reason to doubt it.

A second adapter that copied that logic would fork it, and the copy would not
receive the next fix. So the parcel-selection policy, the address comparison and
the request budget live here, and an adapter supplies only what is genuinely local:
its endpoints, its field names, and its own vocabulary translation.

What stays with the adapter
---------------------------
Anything that is a fact about one jurisdiction — the URLs, the id field, the
mapping tables, and how to reduce that jurisdiction's address strings to a
comparable form (a county whose parcel layer stores "3401 NEWARK ST NW WASHINGTON
DC 20016" in one field needs a different trim from one that keeps the city in a
separate column).
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from housing_label import utils
from housing_label.enrich.assessor.base import AssessorRecord

log = logging.getLogger(__name__)

# The budget for a WHOLE lookup, not per hop. An off-parcel address costs three
# requests (containment, buffer, characteristics), and giving each the full timeout
# would let a slow portal hold the label for three times the advertised budget on a
# host whose own HTTP allowance is 12 s for every upstream combined.
TIMEOUT = 4.0

# How far to look when the point lands off-parcel. Wide enough to cross a road and
# a front yard; the address, not the distance, is what actually decides.
SEARCH_RADIUS_M = 80

HEADERS = {"User-Agent": "housing-nutrition-label (assessor adapter)"}

# The longest a single socket read may block, and so the most the whole lookup can
# overshoot its deadline. See get_json for why this is not simply `remaining`.
#
# This is a DEFAULT, not a law, because it is a fact about an upstream rather than
# about this code: it says how long a portal may go quiet before the silence is
# read as a stall. One second is right for a portal that answers a single parcel in
# well under that, which Cook's and the District's both do. A statewide service
# searching ten million parcels does not, and measuring rather than assuming is the
# point — see ``fl.READ_SLICE_S``, where a one-second slice was silently discarding
# most of a state.
_READ_SLICE_S = 1.0
_CHUNK_BYTES = 8192
_MAX_BYTES = 4 * 1024 * 1024

# County records refresh on their own schedule and assessment rolls advance, so a
# process-lifetime cache would let a long-lived worker serve an observed value —
# and its now-wrong roll date — for as long as it stayed up. Adapters key their
# cache on this bucket so entries age out without an eviction thread.
CACHE_TTL_S = 6 * 3600


def cache_bucket() -> int:
    return int(time.time() // CACHE_TTL_S)


def deadline_from(given: float | None, timeout: float = TIMEOUT) -> float:
    """A budget's end instant. A caller that did not pass one gets a fresh full
    budget, which is right for a single direct call and is why the argument is
    optional rather than required.

    ``timeout`` is the same kind of per-upstream number as ``get_json``'s
    ``read_slice``, and is a parameter for the same reason: an adapter whose
    service is slower than the shared budget assumes needs its own value, and
    copying this function into that adapter would fork it. Florida passes
    ``fl.LOOKUP_TIMEOUT``; Cook and the District take the default."""
    return given if given is not None else time.monotonic() + timeout


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def get_json(url: str, params: dict, deadline: float,
             read_slice: float = _READ_SLICE_S):
    """One request against the shared budget. Raises if the budget is spent.

    A raise here is, by this module's own rules, transient: a timeout, a 5xx, an
    ArcGIS error in a 200 body, an empty body. The adapter swallows it and the
    label falls back to its modeled values, which is right for the reader in
    front of it — and wrong to *keep*. The API caches a scored label on its
    coordinate for hours, and a label built while a county portal was having a
    bad minute would pin that minute's fallback onto the address. So the failing
    host is recorded as a dataset this request went without
    (``utils.note_dropped``): the label is then not cached, and the payload names
    the county source among its slow datasets. A lookup that *answers* "no record
    here" does not raise and is not recorded; that is an answer, and cacheable.
    """
    try:
        body = _fetch_json(url, params, deadline, read_slice)
    except Exception:
        utils.note_dropped(utils.host_of(url))
        raise
    # A layer caps how many features one response may carry (1,000 or 2,000 on
    # these services) and says so with ``exceededTransferLimit`` rather than by
    # failing. A truncated page is not "these are the parcels here": the rows it
    # dropped can include a second parcel at the same address, so a match that
    # looks unique on the page may not be. Refused HERE, in the one function every
    # adapter's requests pass through, rather than in each caller — three adapters
    # had already written their own request and two of them had missed it.
    # Raised outside the block above on purpose: this is the service answering
    # "too many to list", not an outage, so it is not recorded as a dropped
    # dataset. It stays uncached all the same, because the lookup fails open.
    if isinstance(body, dict) and body.get("exceededTransferLimit"):
        raise TruncatedResponse(f"{urlsplit(url).hostname}: response truncated at the "
                                f"service's transfer limit")
    return body


class TruncatedResponse(RuntimeError):
    """The service returned only part of what matched the query."""


def _fetch_json(url: str, params: dict, deadline: float, read_slice: float):
    """The request itself; see :func:`get_json`, which is the only caller.

    ``requests``' timeout bounds the connect and the gap BETWEEN reads, not the
    total time spent reading — a portal dribbling one byte inside every window
    keeps the call alive indefinitely and blows the budget this function exists to
    enforce. So the body is streamed and the deadline checked as it arrives.

    Streaming alone does not make the budget wall-clock, because the check can only
    run once a chunk has ARRIVED: a gap shorter than the read timeout but longer
    than what is left would still be waited out in full, overshooting by nearly the
    whole budget. So the read timeout is also capped to a slice, which bounds any
    single stall — and therefore the overshoot — to ``read_slice`` rather than to
    the budget. The connect timeout keeps the full remainder: a slow handshake is
    the one wait that cannot be broken into slices.

    The slice is a deliberate trade, and it is the caller's to make because only the
    caller knows its upstream. Too small and an ordinarily slow portal is cut off
    before it has answered — which does not look like a timeout to anyone reading
    the label, it looks like a county with no record. Too large and a genuinely
    hung connection holds the label for that long. One second is right for a portal
    that returns a single row in well under it; a service that takes seconds to
    think before it says anything needs its own number, sized from a measurement.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("assessor lookup budget exhausted")
    r = utils.http_session().get(url, params=params, headers=HEADERS, stream=True,
                                 timeout=(remaining, min(remaining, read_slice)))
    try:
        r.raise_for_status()
        chunks, size = [], 0
        for chunk in r.iter_content(_CHUNK_BYTES):
            if time.monotonic() >= deadline:
                raise TimeoutError("assessor lookup budget exhausted while reading")
            size += len(chunk)
            # These responses are a single row or a handful of parcels. A body
            # orders of magnitude larger is a misrouted query or a portal error
            # page, and reading it to the end would spend the budget on something
            # that cannot be an answer.
            if size > _MAX_BYTES:
                raise RuntimeError(f"assessor response exceeded {_MAX_BYTES} bytes")
            chunks.append(chunk)
        raw = b"".join(chunks).strip()
        # An empty 200 is a portal glitch, not an answer. Parsing it as `null`
        # would flow on as "no parcels here" and be CACHED as absence for the
        # bucket's lifetime — the same failure the ArcGIS-error check below
        # exists to stop, arriving by a quieter route. Raising keeps it in the
        # fail-open path, where it is not cached and stays diagnosable.
        if not raw:
            raise RuntimeError("empty response body from assessor upstream")
        body = json.loads(raw)
    finally:
        r.close()
    # ArcGIS reports failures in a 200 body rather than by status. Left unraised it
    # reads as "no parcels here", and because lookups are cached that turns a
    # transient portal error into a cached None for this point until eviction.
    if isinstance(body, dict) and body.get("error"):
        raise RuntimeError(f"upstream error: {body['error']}")
    return body


# --- addresses ----------------------------------------------------------------
#
# Street-type suffixes, mapped to a canonical form. They are NOT dropped: "213 MAIN
# ST" and "213 MAIN AVE" are different streets that can both exist within one
# buffer, and collapsing both to "MAIN" would let the wrong parcel pass the
# confirmation step and be reported as a confident "observed" answer — exactly what
# that step exists to prevent. They are canonicalized rather than compared raw
# because sources abbreviate differently ("STREET" vs "ST") for the same street.
#
# Directionals are neither dropped nor canonicalized: "213 W Main" and "213 E Main"
# are different houses, and in a quadrant city ("NEWARK ST NW" vs "NEWARK ST NE")
# they are different streets outright. They stay ordinary name tokens, which
# preserves them wherever they appear — leading, as Chicago writes them, or
# trailing, as Washington does.
#
# "av" is here for the same reason "street" is: it is a spelling of a type this
# table already knows, and a source that uses it cannot otherwise be joined to one
# that does not. Bridgeport, New Haven and several other Connecticut towns write
# "350 GROVERS AV" where the Census matcher returns "350 GROVERS AVE" — 17,766 of
# the state's residential parcels — and without the entry those two parse as
# different streets and the parcel is refused. It stays a canonicalization rather
# than a deletion: "213 MAIN AV" now matches "213 MAIN AVE" and still does not
# match "213 MAIN ST".
SUFFIXES = {
    "st": "st", "street": "st", "ave": "ave", "av": "ave", "avenue": "ave", "rd": "rd",
    "road": "rd", "dr": "dr", "drive": "dr", "ln": "ln", "lane": "ln",
    "ct": "ct", "court": "ct", "blvd": "blvd", "boulevard": "blvd",
    "pl": "pl", "place": "pl", "way": "way", "ter": "ter", "terrace": "ter",
    "pkwy": "pkwy", "parkway": "pkwy", "cir": "cir", "circle": "cir",
    "hwy": "hwy", "highway": "hwy", "trl": "trl", "trail": "trl",
    "wy": "way",
    # USPS Publication 28 abbreviations that the 2026-10 adapters each taught
    # themselves: rolls spell these out (or write the roll's own short form, TERR),
    # the Census matcher abbreviates. Only spellings with one meaning are here —
    # TR (terrace or trail), CR (circle or creek), PK (park or pike) and LA (lane,
    # or the article in "VIA LA ...") stay with the adapter that knows its roll.
    "terr": "ter", "sq": "sq", "square": "sq", "cv": "cv", "cove": "cv",
    "trce": "trce", "trace": "trce", "aly": "aly", "alley": "aly",
    "plz": "plz", "plaza": "plz", "cres": "cres", "crescent": "cres",
    "expy": "expy", "expwy": "expy", "expressway": "expy",
    "tpke": "tpke", "turnpike": "tpke",
}

# Words inside a street's NAME that two sources spell differently for the same
# street. Folded on both sides of every comparison by address_key, so two spellings
# of one street compare equal and nothing else changes. Seven adapters had grown
# their own copy of some subset of this table — Massachusetts folded ordinals to
# Tenth, New York State to Twentieth, the substitution guard to Twelfth — so
# whether "Fifteenth St" matched "15TH ST" depended on the state. One table now.
#
# Ordinals fold to the bare number, digit forms included ("5TH" → "5", "FIFTH" →
# "5"): New York City's PLUTO writes "5 AVENUE" where the matcher writes "5TH
# AVE", and a number is a number whichever way it is suffixed.
_ORDINAL_WORDS = {
    "first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5",
    "sixth": "6", "seventh": "7", "eighth": "8", "ninth": "9", "tenth": "10",
    "eleventh": "11", "twelfth": "12", "thirteenth": "13", "fourteenth": "14",
    "fifteenth": "15", "sixteenth": "16", "seventeenth": "17", "eighteenth": "18",
    "nineteenth": "19", "twentieth": "20",
}
_ORDINAL_DIGITS_RE = re.compile(r"^(\d+)(?:st|nd|rd|th)$")
_NAME_WORDS = {"saint": "st", "mount": "mt", "fort": "ft", "general": "gen",
               **_ORDINAL_WORDS}

# A spelled-out directional folds to its letter — but only where some other word
# of the name survives, because a directional can BE the name. "100 NORTH ST" is
# North Street and "100 N ST" is N Street (Washington has both kinds), so a name
# made only of directionals is left exactly as written. "NORTH MAIN" folds to "N
# MAIN", "BOSTON POST RD EAST" to "... E", "300 NORTH" (a Utah grid street) to
# "300 N".
SPELLED_DIRECTIONS = {
    "north": "n", "south": "s", "east": "e", "west": "w", "northeast": "ne",
    "northwest": "nw", "southeast": "se", "southwest": "sw",
}
DIRECTIONS = frozenset(SPELLED_DIRECTIONS.values())


def fold_name(tokens) -> list[str]:
    """Street-name tokens with equivalent spellings made alike; see above."""
    out = []
    for t in tokens:
        m = _ORDINAL_DIGITS_RE.match(t)
        out.append(m.group(1) if m else _NAME_WORDS.get(t, t))
    if any(SPELLED_DIRECTIONS.get(t, t) not in DIRECTIONS for t in out):
        out = [SPELLED_DIRECTIONS.get(t, t) for t in out]
    return out

# Street types that also LEAD a street's name: "AVENUE L8" in Lancaster, "AVENUE J"
# in Brooklyn, "HIGHWAY 66". In that position — first in the name, or after only a
# directional — a digit-bearing token that follows is the street's own name, not a
# unit, so the unmarked-unit rule in address_key must not strip it: doing so made
# "45 E AVENUE L8" and "45 E AVENUE L10" the same street. In the ordinary trailing
# position ("234 W STATION AVE B12") the type ends the name and the token after it
# is still a unit, exactly as after ST.
LEADING_TYPES = frozenset({"ave", "av", "avenue", "hwy", "highway"})
# Only the ABBREVIATED directionals, and at most one. A spelled-out "NORTH" before
# AVE is the street's name, not a directional — "1600 W NORTH AVE B12" is North
# Avenue, whose type ends the name and whose B12 is still a unit.
_DIRECTIONALS = frozenset({"n", "s", "e", "w", "ne", "nw", "se", "sw"})


def _leads_the_name(rest: list[str]) -> bool:
    """Whether ``rest[-2]`` is a leading street type: AVENUE/HIGHWAY first in the
    name, or after a single abbreviated directional."""
    if rest[-2] not in LEADING_TYPES:
        return False
    before = rest[:-2]
    return not before or (len(before) == 1 and before[0] in _DIRECTIONALS)

# A road numbered by the county or state that owns it: "COUNTY ROAD 33", "CO RD
# 10", "STATE ROAD 7", "COUNTY HIGHWAY 5". The number is the road's name. Only
# where the owner word starts the name (after at most one directional, the
# leading-type rule): "9 OLD COUNTY HWY 4B" is unit 4B of Old County Highway.
_PUBLIC_ROAD_OWNERS = {"county": "co", "co": "co", "cty": "co", "state": "state"}
_ROAD_NUMBER_RE = re.compile(r"^\d{1,4}[a-z]?$")


def _is_numbered_public_road(rest: list[str]) -> bool:
    if not (len(rest) >= 3 and rest[-3] in _PUBLIC_ROAD_OWNERS
            and SUFFIXES.get(rest[-2]) in ("rd", "hwy")
            and _ROAD_NUMBER_RE.match(rest[-1])):
        return False
    before = rest[:-3]
    return not before or (len(before) == 1 and before[0] in _DIRECTIONALS)


# Everything from a unit marker onwards is dropped: a parcel layer writes
# "234 W STATION ST B12" for one condo, and a unit number must not decide whether
# two records describe the same building.
UNIT_MARKERS = frozenset({"apt", "unit", "ste", "suite", "#", "fl", "floor", "rm"})

#: The unit as a person writes it — "#305", "Apt 3-B", "Unit 12", "Suite 4". Only
#: the marked form, because that is the only form that is unambiguous in an
#: arbitrary jurisdiction: a bare trailing token is a unit in one city's records
#: and part of the street's name in another's, so reading it here would guess.
#:
#: A marker WORD must be followed by a separator (a space, or the period of
#: "Apt." / "Ste."); only "#" may run straight into the unit. Without that, any
#: comma part that merely begins with the letters of a marker read as one: the
#: geocoder's "147 LANTERN LN, STEWARTSTOWN, PA" gave unit "WARTSTOWN" (found by
#: the Pennsylvania adapter's verification run), and so would Steelton, Sterling,
#: Unity and Aptos. A phantom unit refuses every condominium in those places.
_TYPED_UNIT_RE = re.compile(
    r"(?:^|\s)(?:#\s*|(?:apt|unit|ste|suite)\.?\s+|(?:apt|ste)\.)([A-Za-z0-9\-]+)\s*$",
    re.I)


def unit_of(address: str | None) -> str | None:
    """The unit designator a person wrote into this address, or None.

    Each comma-separated part is examined, not just the end of the string. A
    reader writes "2123 California St NW #D7, Washington, DC" far more often than
    they leave the unit last, and matching only at the end found the unit in the
    second form and missed it in the first — which is the form the label's own
    address box produces.
    """
    for part in str(address or "").split(","):
        m = _TYPED_UNIT_RE.search(" ".join(part.split()))
        if m:
            return m.group(1)
    return None


def without_unnumbered_siblings(candidates: list[dict], neighborhood: list[dict],
                                unit_of_row, address_of_row) -> list[dict]:
    """``candidates`` less every parcel that names no unit at an address where a
    nearby parcel does. For a reader who typed a unit only.

    Keeping a unit-less parcel for a typed unit is right where the building is
    one parcel — the stack answered at the building level. It is wrong where the
    roll files each unit as its own parcel and one of them lost its unit text:
    Washington County, UT files "2031 E COLORADO DR UNIT 405", "... UNIT 501" and
    unit 404 as plain "2031 E COLORADO DR". A reader who typed #403, whose own
    polygon lay outside the search, was answered with 404's record — the
    neighbor's home, named confidently. Numbered siblings at the same address are
    the evidence that a unit-less parcel there is one unit among them (or the
    common area), so it cannot stand in for the one typed.
    """
    numbered = {address_key(address_of_row(p)) for p in neighborhood
                if unit_of_row(p)} - {None}
    return [p for p in candidates
            if unit_of_row(p) or address_key(address_of_row(p)) not in numbered]


def strip_unit(address: str | None) -> str:
    """``address`` with the marked unit removed, and nothing else changed."""
    parts, out = str(address or "").split(","), []
    for part in parts:
        cleaned = _TYPED_UNIT_RE.sub("", " ".join(part.split()))
        # A part that was ONLY the unit ("..., #D7, Washington") disappears
        # entirely rather than leaving an empty segment behind.
        if cleaned.strip():
            out.append(cleaned.strip())
    return ", ".join(out)


def with_unit(canonical: str | None, typed: str | None) -> str | None:
    """``canonical``, carrying the unit that only ``typed`` knows about.

    The geocoder's matched address is preferred everywhere else in this layer: it
    is the canonical spelling of the street, which is what confirms a parcel. But
    it is an address of a POINT, and a unit is not a point — the Census matcher
    drops "#D7" on the way through. So the one component the canonical form cannot
    carry is taken from what the reader actually typed.

    Without this the condominium path is unreachable from the product: every DC
    condo address arrives at the adapter with its unit already discarded, which
    looks exactly like a reader who never gave one, and the lookup correctly
    refuses. Nothing errors, nothing is logged, and a third of the city silently
    reads as "no assessor record".

    Nothing is invented. If the reader gave no unit, or the canonical form already
    carries one, it is returned untouched.
    """
    if not canonical:
        return canonical
    unit = unit_of(typed)
    if not unit or unit_of(canonical):
        return canonical
    # Beside the street, not after the ZIP. Consumers split this on the comma and
    # read the first part as the street; a unit tacked onto the end would sit in
    # the locality tail where the street parser never looks.
    head, sep, tail = canonical.partition(",")
    return f"{head.strip()} #{unit}{sep}{tail}"

# A trailing directional, which sits AFTER the street type in DC, Denver and every
# other quadrant-addressed city. It is part of the street's identity — 1234 Main St
# NW and 1234 Main St SE are different buildings — so it is never dropped, only
# stepped over when deciding which token is the street type.
QUADRANTS = frozenset({"nw", "ne", "sw", "se"})

# A trailing postal code marks the start of a locality tail whatever the source's
# formatting. Safe to key on because the house number has already been consumed by
# the time this is tested — a street-name token is not a bare five-digit number.
_ZIP_RE = re.compile(r"^\d{5}(-\d{4})?$")


def address_key(raw: str | None, locality: frozenset[str] = frozenset()):
    """``(house number, street-name tokens, canonical suffix)``, or None if unusable.

    Deliberately strict: the number is what separates 213 W Main from the 205 and
    209 that can sit closer to an interpolated geocode, and the street type is what
    separates 213 Main St from 213 Main Ave when a corner puts both inside one
    buffer. Only the unit and the locality are treated as noise.

    ``locality`` names tokens that begin a city/state tail for sources that run the
    whole mailing address into one field with no comma to split on — Washington's
    parcel layer stores "3401 NEWARK ST NW WASHINGTON DC 20016", where every token
    after the quadrant belongs to the city, not the street. It is per adapter
    because only the adapter knows which words those are for its jurisdiction.

    The suffix is returned separately from the name tokens so a record that omits it
    ("213 W MAIN") can still match one that has it, without letting two different
    street types match each other.
    """
    if not raw:
        return None
    head = str(raw).split(",")[0].strip().lower()
    tokens = [t.strip(".") for t in head.replace("#", " # ").split() if t.strip(".")]
    if not tokens or not tokens[0].isdigit():
        return None                       # no house number → nothing to anchor on
    number, rest = tokens[0], tokens[1:]
    # The city/state/ZIP tail is stripped FROM THE RIGHT, taking only the trailing
    # run of such tokens. Cutting at the first one anywhere in the string was wrong
    # for every street named after its own city: "401 WASHINGTON AVE SW WASHINGTON
    # DC 20024" truncated at token zero, leaving nothing, so address_key returned
    # None and no DC address on a Washington-named street could ever confirm a
    # parcel. The comment above always said "every token AFTER the quadrant" — the
    # code did not implement it. Real addresses: Washington Ave SW, Washington Cir
    # NW. The same shape waits in any jurisdiction whose name is also a street name,
    # which is most of them.
    end = len(rest)
    while end and (rest[end - 1] in locality or _ZIP_RE.match(rest[end - 1])):
        end -= 1
    rest = rest[:end]
    for i, t in enumerate(rest):          # a unit marker is noise wherever it sits
        if t in UNIT_MARKERS:
            rest = rest[:i]
            break
    # A source also writes the unit with no marker at all — "234 W STATION ST B12".
    # Only a trailing token that carries a digit AND sits directly after a street
    # type is taken as one: specific enough to catch "ST B12" while leaving "100
    # ROUTE 66" alone, where the digit-bearing token is the street's own name.
    #
    # BEFORE the suffix rule below, not after: with the unit still trailing, the
    # street type is no longer terminal and would never be recognized, so
    # "234 W STATION ST B12" and "234 W STATION ST" would parse differently and
    # fail to match. Inverting these two is a silent coverage loss, so the order
    # is pinned by a test.
    if _is_numbered_public_road(rest):
        # "COUNTY ROAD 33" is a road's name, not unit 33 of "County Road": read
        # as a unit, "15525 CO RD 33" and "15525 CO RD 10" — two houses at one
        # corner — parsed to the same address (found by the Minnesota adapter's
        # verification run). Spelled one way, so CO RD and COUNTY ROAD agree.
        rest = rest[:-3] + [_PUBLIC_ROAD_OWNERS[rest[-3]], SUFFIXES[rest[-2]], rest[-1]]
    elif len(rest) >= 2 and _leads_the_name(rest):
        # A leading type is part of the name, so it is spelled one way for
        # comparison: the roll writes "AVENUE L8", the geocoder "AVE L8".
        rest = rest[:-2] + [SUFFIXES[rest[-2]], rest[-1]]
    elif (len(rest) >= 2 and rest[-2] in SUFFIXES
            and any(c.isdigit() for c in rest[-1])):
        rest = rest[:-1]
    # Only a TERMINAL street type is a street type. Consuming the token wherever it
    # appeared collapsed "213 ST JOHN ST" onto "213 JOHN ST" and "100 PARK PLACE DR"
    # onto "100 PARK DR" — both real naming patterns, and both exactly the
    # confident-but-wrong "observed" match this comparison exists to reject.
    suffix = None
    if rest and rest[-1] in SUFFIXES:
        suffix = SUFFIXES[rest[-1]]
        rest = rest[:-1]
    elif len(rest) >= 2 and rest[-1] in QUADRANTS and rest[-2] in SUFFIXES:
        # ...or terminal except for a quadrant, which is what every address in a
        # quadrant-addressed city looks like. "2123 CALIFORNIA STREET NW" left
        # `street` sitting in the name tokens, so it never matched "2123
        # CALIFORNIA ST NW" — and DC's unit table spells the type out while its
        # parcel layer abbreviates, so the two could not be joined at all.
        #
        # The quadrant STAYS in the name tokens. It is not decoration: 1234 Main
        # St NW and 1234 Main St SE are different buildings, and folding the
        # quadrant away would make them equal.
        suffix = SUFFIXES[rest[-2]]
        rest = rest[:-2] + [rest[-1]]
    # Last, once the type and the unit are settled: equivalent spellings of the
    # name's own words (North/N, Fifth/5th/5, Saint/St).
    rest = fold_name(rest)
    return (number, tuple(rest), suffix) if rest else None


def same_address(a: str | None, b: str | None,
                 locality: frozenset[str] = frozenset()) -> bool:
    """Whether two address strings name the same building.

    Every part must agree. An earlier revision accepted one street-name token set
    *containing* the other, which reads as tolerant and is not: it matches "MAIN" to
    "MAIN STATION", two different streets. The name tokens must be equal.

    The one asymmetry allowed is a missing street type on one side, since sources do
    not always both carry it. Two *different* types never match.
    """
    ka, kb = address_key(a, locality), address_key(b, locality)
    if ka is None or kb is None:
        return False
    if ka[0] != kb[0] or ka[1] != kb[1]:
        return False
    return ka[2] is None or kb[2] is None or ka[2] == kb[2]


# --- picking the parcel -------------------------------------------------------


def arcgis_parcels(url: str, lat: float, lon: float, out_fields: str,
                   distance_m: float = 0, *, deadline: float,
                   read_slice: float = _READ_SLICE_S,
                   where: str | None = None) -> list[dict]:
    """Parcel attributes at (or within ``distance_m`` of) a point.

    ``where`` is an optional attribute predicate, for a layer that mixes rows the
    adapter must never read (Maryland's owner-mailing-address rows) with the ones
    it can.

    ``out_fields`` is always an explicit list and never ``*``. Some parcel layers
    carry owner names, mailing addresses and tax balances alongside the geometry;
    this label has no use for any of that and must not fetch it.
    """
    # ``outSR`` is sent even though no geometry is returned, because for at least
    # one service it is not optional: Connecticut's statewide layer rejects a
    # BUFFERED query without it — "24204: The spatial reference identifier (SRID)
    # is not valid" — while answering the containment query in 4326 quite happily.
    # That would have looked like a state whose off-parcel geocodes never resolve,
    # since every adapter fails open. It is inert for the other three, verified
    # live against Cook, the District and Florida: identical results with and
    # without it.
    params = {
        "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint",
        "inSR": "4326", "outSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": out_fields, "returnGeometry": "false", "f": "json",
    }
    if distance_m:
        params["distance"] = str(distance_m)
        params["units"] = "esriSRUnit_Meter"
    if where:
        params["where"] = where
    # A truncated page raises inside get_json; see TruncatedResponse there.
    body = get_json(url, params, deadline, read_slice)
    return [(f or {}).get("attributes") or {}
            for f in ((body or {}).get("features") or [])]


def select_parcel(fetch, address: str | None, address_of, locality=frozenset()):
    """The parcel a point belongs to, or None. THE safety-critical decision.

    ``fetch(distance_m)`` returns candidate attribute dicts; ``address_of(attrs)``
    reads that source's address field.

    ``fetch`` must return only rows that could be an answer. Some parcel layers
    ship placeholder geometry — rights-of-way, water, unmapped remainders — with no
    identifier and no values, and a placeholder overlapping a real parcel would be
    counted here as a second candidate and make the real one ambiguous. Dropping
    non-records inside ``fetch`` is the sanctioned fix, and the safe one: it can
    only turn "ambiguous" into "one real parcel", and leaves the address
    confirmation below untouched. Loosening the more-than-one rule instead would
    give up the protection this function exists to provide.

    Point-in-polygon first: it is the only unambiguous answer and is used wherever
    it exists. It frequently does not. The Census geocoder interpolates a large
    share of addresses onto the street centerline, landing the point in the roadway
    between parcels — 38 m out in Barrington, 20 m in Washington, both with no
    polygon underneath. Widening to the NEAREST parcel is the obvious repair and it
    is wrong: at a 10 m buffer around 213 W Main the two nearest parcels are 205 and
    209, neither of them the one asked for.

    So the buffer is used only with the geocoder's own matched address in hand, and
    a parcel is accepted only when its address agrees, uniquely.

    Containment is confirmed against the address too. The same interpolation error
    that lands a point in the roadway can land it inside the *neighbor's* polygon —
    city lots are far narrower than the error — so a sole containing parcel is not
    by itself evidence. When it disagrees the search widens rather than giving up,
    since the buffer is anchored on the address and can still find the right parcel.
    """
    exact = fetch(0)
    if len(exact) == 1 and not address:
        # Nothing to confirm against. Containment alone is all there is, and it is
        # the answer wherever the geocode landed on real parcel geometry.
        return exact[0]
    if len(exact) == 1 and same_address(address, address_of(exact[0]), locality):
        return exact[0]
    if len(exact) > 1 or not address:
        # Overlapping parcels are ambiguous, and without an address there is
        # nothing to disambiguate a buffer with.
        return None
    hits = [a for a in fetch(SEARCH_RADIUS_M)
            if same_address(address, address_of(a), locality)]
    return hits[0] if len(hits) == 1 else None


#: Census TIGERweb's county polygons, for an adapter called without a county.
TIGER_COUNTY_URL = ("https://tigerweb.geo.census.gov/arcgis/rest/services"
                    "/TIGERweb/State_County/MapServer/1/query")


def county_at(lat: float, lon: float, counties, *, deadline: float,
              url: str = TIGER_COUNTY_URL, field: str = "GEOID") -> str | None:
    """The FIPS of the one county in ``counties`` this point is in, or None.

    Only for a caller that did not say: the registry passes the county it routed
    on to an adapter whose ``lookup`` accepts it, so in the product this request
    is never made.
    """
    body = get_json(url, {
        "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
        "outFields": field, "returnGeometry": "false", "f": "json",
    }, deadline, _READ_SLICE_S) or {}
    found = {str(((f or {}).get("attributes") or {}).get(field) or "").strip()
             for f in (body.get("features") or [])}
    found &= counties
    return found.pop() if len(found) == 1 else None


def norm_unit(unit) -> str:
    """A unit for comparison: letters and digits only, uppercased. Leading zeros
    are kept, because "01" and "1" can be two units in one building."""
    return "".join(ch for ch in str(unit or "").upper() if ch.isalnum())


def same_unit(a, b) -> bool:
    """Whether two unit designators name the same unit. Two blanks do not."""
    return bool(norm_unit(a)) and norm_unit(a) == norm_unit(b)


def bare_unit(unit) -> str:
    """A unit without its "#", casefolded, punctuation kept — for rolls where
    "4-B" and "4B" are not known to be the same unit."""
    return str(unit or "").strip().lstrip("#").strip().casefold()


#: A "1622-1624" address wider than this is a typo or not a range at all.
MAX_RANGE_SPAN = 200


def range_high(low: str, ext: str) -> int | None:
    """The top of a "1622-1624" (or "1622-24") range, or None if malformed."""
    lo = int(low)
    high = int(ext) if len(ext) >= len(low) else int(low[:-len(ext)] + ext)
    if high <= lo or high - lo > MAX_RANGE_SPAN:
        return None
    return high


def iso_date(ms, *, earliest: int = 1990) -> str | None:
    """An ArcGIS epoch-milliseconds date as YYYY-MM-DD, or None if implausible."""
    value = num(ms)
    if not value:
        return None
    try:
        day = datetime.fromtimestamp(value / 1000, tz=timezone.utc).date()
    except (OverflowError, OSError, ValueError):
        return None
    return day.isoformat() if earliest <= day.year <= 2100 else None


def guarded_lookup(name: str, cached, *, takes_county: bool = False):
    """Build an adapter's public ``lookup`` from its ``_lookup_cached``.

    ``address`` is the geocoder's matched address, carrying the reader's unit
    where they typed one (``location.assessor_address``). It confirms the parcel
    and, for a condominium, picks the unit. ``county_fips`` (``takes_county``
    adapters only) is the county the registry routed on.

    Fails open on everything — a timeout, a 500, a truncated page, a renamed
    column, a parcel with no record — so the caller keeps whatever it had.
    """
    def run(lat, lon, *rest) -> AssessorRecord | None:
        try:
            # Round before the cache so two clicks on the same rooftop share an entry.
            # 5 dp is ~1 m — finer than a parcel, coarse enough to be a useful key.
            return cached(round(float(lat), 5), round(float(lon), 5), *rest,
                          cache_bucket())
        except Exception as exc:  # noqa: BLE001
            log.debug("%s assessor lookup failed at %s,%s: %s", name, lat, lon, exc)
            return None

    # Two signatures, because the registry reads this one to decide what to pass.
    if takes_county:
        def lookup(lat: float, lon: float, address: str | None = None,
                   county_fips: str | None = None) -> AssessorRecord | None:
            fips = str(county_fips).strip().zfill(5) if county_fips else None
            return run(lat, lon, address, fips)
    else:
        def lookup(lat: float, lon: float,
                   address: str | None = None) -> AssessorRecord | None:
            return run(lat, lon, address)
    return lookup
