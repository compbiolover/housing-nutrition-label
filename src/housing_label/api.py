#!/usr/bin/env python3
"""HTTP API exposing the housing nutrition label for any US address.

A thin wrapper around the CLI simulator so a static site (e.g. the examples page
on housinglabel.dev) can fetch a real, all-dimension label for a typed address.
It reuses the exact same scoring path as `housing-simulate` (no model drift).

Install + run::

    pip install -e ".[api]"
    # All 9 dimensions score with no API keys — health, socioeconomic, and
    # walkability are bundled national references.
    # optional: better address autocomplete (else keyless Photon is used).
    # Priority: Google Places → Geoapify → Photon.
    export GOOGLE_PLACES_API_KEY=...   # best US business/landmark coverage
    export GEOAPIFY_API_KEY=...        # sharper US ranking, no billing
    housing-api                      # uvicorn on :8000 (PORT overrides)
    # or: uvicorn housing_label.api:app --host 0.0.0.0 --port 8000

Endpoints::

    GET /healthz                     liveness probe
    GET /suggest?q=<text>            US address / place-name typeahead
    GET /place?place_id=<id>         resolve a Google place_id → {label, lat, lon, residential}
    GET /label?address=<addr>        full label JSON for the address
    GET /label?lat=<y>&lon=<x>       …or by coordinates
        optional: preset, construction, year_built, foundation, condition,
                  value, units, sqft, lot_acres, flood_zone,
                  water_source (public|well), sewer (public|septic) — a parcel
                  served on site isn't charged that public cost, and a private
                  well leaves Water Quality unscored (SDWIS covers community
                  water systems only)
                  allow_non_residential (score a detected non-residential building)
        → 422 when the address is a positively-detected non-residential building
          (workplace/store/…): the label rates homes only. Bypass with a preset,
          units>1, or allow_non_residential=true.
    GET /density?address=<addr>      compare 1–4 dwelling units on the same parcel
        optional: units=1,2,4 (counts), per_unit_value, + all /label house params
    GET /preset-profiles             the construction-profile roster (names, slugs,
                                     descriptions) — a constant, scores nothing
    GET /badge?address=<addr>        the label as an embeddable SVG (image/svg+xml)
        optional: style=full|compact, theme=auto|light|dark, preset, label_text
    GET /label.svg?address=<addr>    the whole label as a one-page printable SVG
        optional: theme=light|dark|auto (default light — it is made for paper),
                  download=1 (Content-Disposition: attachment), scored=<date>,
                  + all /label house params, so the sheet matches the label
    GET /usage                       the calling key's own plan and day's usage

CORS is restricted to https://housinglabel.dev by default; set the
ALLOWED_ORIGINS env var (comma-separated) to allow other origins or local dev.

API keys are optional and additive. Send one as an ``X-API-Key`` header to be
identified as yourself: a keyed caller gets a rate-limit bucket of its own rather
than sharing one with everybody behind the same address, and its plan's daily
scoring allowance. With no keys configured — the default, and every self-hosted
instance — every caller is anonymous and the service behaves exactly as it did
before keys existed. See ``housing_label.entitlements``.

``?key=`` is accepted as a fallback and is **not** equivalent: a query string is
part of the request line, so it lands in uvicorn's access log, in any reverse
proxy's log, in browser history, and in the ``Referer`` sent to third parties.
Nothing in this process writes a key anywhere, but it cannot unwrite the URL it
was handed. Use the header wherever you can set one, and treat a key sent as a
query parameter as one you may need to rotate. It exists for the callers that
genuinely cannot send a header — an ``<img>`` or iframe badge embed, and a quick
curl — and responses to those requests are marked ``no-store`` (see
``_cache_headers``) so the key-bearing URL at least stays out of the disk cache.

Operational env vars::

    RATE_LIMIT         per-caller limit on every endpoint except /healthz
                       (default "30/minute"; "" or "0" disables it)
    HOUSING_LABEL_KEYS "plan:key" entries, comma-separated, issuing API keys
                       (unset by default: everyone is anonymous)
    ANON_DAILY_SCORES  daily scoring passes allowed without a key
                       (default 0 = unmetered, which is the historical behavior)
    LABEL_CACHE_SIZE   max cached label results (default 512; 0 disables)
    LABEL_CACHE_TTL    cache entry lifetime in seconds (default 21600 = 6 h)
    HTTP_TIMEOUT       seconds per upstream call (default 60; render.yaml sets 12)
    HTTP_RETRIES       attempts per upstream call (default 3; render.yaml sets 2)
    UPSTREAM_HOST_BUDGET
                       seconds any ONE dataset may spend on a score (default 12;
                       "0" disables). Spent, its next call is refused, its module
                       reports the same "unavailable" it reports for an outage,
                       and its rows come back N/A — with the dataset named in the
                       payload as ``slow_upstreams`` — rather than the reader
                       losing the whole label to one slow service.
    UPSTREAM_BUDGET    seconds of wall clock a whole score may spend before it
                       must answer with what it has (default 30; "0" disables)
    WARMUP             decode the bundled datasets at boot rather than in the first
                       request (default on; "0"/"off" disables)
    LOG_LEVEL          log level for the `housing-api` entry point (default INFO)
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import logging
import os
import re
import threading
import time
import urllib.parse
from collections import OrderedDict

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import Response as RawResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from housing_label import badge as badge_svg
from housing_label import config
from housing_label import entitlements
from housing_label import label_svg as sheet_svg
from housing_label import utils
from housing_label.config import (
    HEADERS, PHOTON_URL, GEOAPIFY_URL, GEOAPIFY_API_KEY,
    GOOGLE_PLACES_AUTOCOMPLETE_URL, GOOGLE_PLACES_DETAILS_URL, GOOGLE_PLACES_API_KEY,
)
from housing_label.enrich.durability import EARLIEST_PLAUSIBLE_YEAR, REFERENCE_YEAR
from housing_label.legal import DISCLAIMER
from housing_label.simulate.house import (
    build_label_parts, label_payload, density_comparison, timeline_comparison,
    TIMELINE_MAX_POINTS, cost_flows, NonResidentialProperty,
    _NON_RESIDENTIAL_MESSAGE, DENSITY_UNIT_COUNTS, default_timeline_years,
    PRESETS, CONSTRUCTION_FACTOR, FOUNDATION_FACTOR, CONDITION_FACTOR,
    BONUS_FLAGS, ELEVATION_FLAGS, WATER_SOURCES, SEWER_TYPES, LOT_CONTEXTS,
)

log = logging.getLogger("housing_label.api")

# Allowed query-param vocabularies (mirror the CLI's argparse choices).
_CHOICES = {
    "preset": set(PRESETS),
    "construction": set(CONSTRUCTION_FACTOR),
    "foundation": set(FOUNDATION_FACTOR),
    "condition": set(CONDITION_FACTOR),
    "flood_zone": {"X", "X500", "AE"},
    "water_source": set(WATER_SOURCES),
    "sewer": set(SEWER_TYPES),
    "lot_context": set(LOT_CONTEXTS),
}


def _validate(name: str, value: str | None) -> None:
    allowed = _CHOICES[name]
    if value is not None and value not in allowed:
        raise HTTPException(
            400, f"invalid {name}={value!r}; choose one of: {', '.join(sorted(allowed))}")


def _validate_request(*, address, lat, lon, preset, construction, foundation,
                      condition, flood_zone, bldg_material, stories, upgrades,
                      water_source=None, sewer=None, lot_context=None, year_built=None):
    """Shared input validation for /label and /density (identical rules).

    Returns ``(bldg_material, upgrade_list)`` — the normalized material and the
    deduped+sorted upgrade flags — or raises HTTPException(400) on any bad field.
    """
    if not address and (lat is None or lon is None):
        raise HTTPException(400, "Provide ?address= or both ?lat= and ?lon=")
    for name, val in (("preset", preset), ("construction", construction),
                      ("foundation", foundation), ("condition", condition),
                      ("flood_zone", flood_zone), ("water_source", water_source),
                      ("sewer", sewer), ("lot_context", lot_context)):
        _validate(name, val)
    if bldg_material is not None:
        bldg_material = bldg_material.strip().lower()   # normalize once, then validate + forward
        if bldg_material not in ("wood", "masonry", "concrete", "steel"):
            raise HTTPException(400, "bldg_material must be one of: wood, masonry, concrete, steel")
    if stories is not None and stories < 1:
        raise HTTPException(400, "stories must be a positive integer")
    # Out of range, durability would drop the year and score on condition alone:
    # year 3000 turned an F into an A.
    if year_built is not None and not EARLIEST_PLAUSIBLE_YEAR <= year_built <= REFERENCE_YEAR:
        raise HTTPException(
            400, f"year_built must be from {EARLIEST_PLAUSIBLE_YEAR} to {REFERENCE_YEAR}")

    # Deduplicate + sort once: a repeated flag (e.g. upgrades=solar,solar) must not
    # double-count in the elevation check below, nor split the cache into distinct
    # keys for semantically identical requests.
    upgrade_list = sorted({u.strip() for u in upgrades.split(",") if u.strip()}) if upgrades else []
    bad = [u for u in upgrade_list if u not in BONUS_FLAGS]
    if bad:
        raise HTTPException(400, f"unknown upgrade(s): {', '.join(bad)}; "
                                 f"choose from: {', '.join(BONUS_FLAGS)}")
    if sum(u in ELEVATION_FLAGS for u in upgrade_list) > 1:
        raise HTTPException(400, "at most one flood elevation tier may be selected")
    return bldg_material, upgrade_list


# CORS: lock to the production site by default. Override with ALLOWED_ORIGINS
# (comma-separated) for local dev or extra origins, e.g.
#   ALLOWED_ORIGINS="https://housinglabel.dev,http://localhost:8000"
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "https://housinglabel.dev").split(",")
    if o.strip()
]

# ── Startup warm-up ──────────────────────────────────────────────────────────────
# The bundled tract crosswalks are loaded lazily, behind `lru_cache(maxsize=1)`
# loaders that decode ~10 MB of gzipped CSV (~85k rows each, with a Python-level
# intern pass) the first time anything asks for them. Nothing asks until a request
# does — so the first visitor after every deploy pays the whole decode inside their
# own request, on top of the upstream fan-out for a location nobody has scored yet.
# That was the bulk of a 13 s first response.
#
# Warm by scoring, not by listing tables: one offline pass through the real code
# path touches every crosswalk the scorer actually uses, and can't drift as tables
# are added or moved. `allow_network=False` keeps it strictly local, so a slow or
# unreachable upstream can never delay or fail a deploy.
#
# The geography has to be supplied, and that is the whole trick. Offline,
# `resolve_location` skips the Census geocode, so the Location comes back with no
# county and no tract — and every tract-keyed loader (health, socio, walkability,
# wildfire, tornado, air quality, noise, climate projections: the eight biggest
# tables here) short-circuits before touching its file. A warm-up without this
# logs "complete" having decoded none of the tables the first real request needs.
# Handing it a real Census geography is the same door the golden tests use
# (tests/test_golden_label.py) to score offline against real tracts. Which tract
# does not matter — the scored result is thrown away — only that there IS one, so
# the tract path is walked and the tables land in their caches.
_WARMUP_GEOGRAPHY = {
    "county_fips": "47157", "county_name": "Shelby County", "state_fips": "47",
    "tract": "47157003100", "place_label": "Memphis city", "place_geoid": "4748000",
    "incorporated": True, "in_urban_area": True,
}


def _warmup() -> None:
    started = time.monotonic()
    try:
        from housing_label.simulate.location import resolve_location
        loc = resolve_location(lat=_PRESETS_DEFAULT_LAT, lon=_PRESETS_DEFAULT_LON,
                               allow_network=False, geography=_WARMUP_GEOGRAPHY)
        build_label_parts(location=loc, allow_network=False)
    except Exception:  # noqa: BLE001 — a warm-up must never take the API down
        log.exception("warm-up failed (serving anyway; the first request will "
                      "load the datasets instead)")
        return
    log.info("warm-up complete in %.1fs", time.monotonic() - started)


@contextlib.asynccontextmanager
async def _lifespan(_app):
    # On a daemon thread, not inline: uvicorn binds the port only once startup
    # finishes, so warming here directly would delay readiness and could push the
    # boot past Render's health-check timeout. Off-thread, the port opens
    # immediately, and a request that arrives mid-warm-up simply waits on the same
    # lru_cache it would have populated itself.
    # Time every outbound call, so a slow score names its own culprit in the log
    # rather than leaving the next person to guess which of a dozen federal
    # services is dragging. Installed here, by the application, so the CLI and
    # batch jobs are unaffected (housing_label.utils.install_timing).
    utils.install_timing()
    if os.environ.get("WARMUP", "1").strip().lower() not in ("0", "off", "false", "no"):
        threading.Thread(target=_warmup, name="warmup", daemon=True).start()
    yield


# The disclaimer is the API's description as well as a field on every scored
# payload: /docs is where an integrator decides what these numbers are, and that
# decision is made before they ever read a response body.
app = FastAPI(title="Housing Nutrition Label API", version="0.1.0",
              description=DISCLAIMER, lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET"],
    allow_headers=["*"],
)
# Scored payloads are JSON in the tens of kilobytes (/presets is five whole labels
# in one body) and compress ~5-10×. The edge in front of production compresses
# too, but that only helps the last hop — this shrinks the origin's own response,
# and covers anyone calling the API directly.
app.add_middleware(GZipMiddleware, minimum_size=500)

# ── Response cache headers ───────────────────────────────────────────────────────
# Every one of these endpoints is a pure function of its query string, and the
# server already holds the answer for six hours (see _TTLCache below) — but with
# no Cache-Control the browser re-asks on every page load, every back-navigation,
# and every repeat of a view the reader has already seen.
#
# `private`, deliberately: a scored URL carries the address someone typed, which
# is very often their own home. The scores themselves are public record, but
# where a visitor lives is not something to hand to every proxy on the path —
# and the site's own disclosure promises the address goes to this API, not into
# an intermediary's cache keyed by it. The win being bought here is the reader's
# own browser not re-asking for a view it already has, and `private` delivers
# that in full. The roster is the one exception: a constant with nothing
# personal in the URL, so it can be shared and kept for a day.
_SCORE_CACHE_CONTROL = "private, max-age=600"
_CACHE_CONTROL_BY_PATH = {
    "/label": _SCORE_CACHE_CONTROL,
    "/presets": _SCORE_CACHE_CONTROL,
    "/density": _SCORE_CACHE_CONTROL,
    "/preset-profiles": "public, max-age=86400",
    # The one scoring path that is *public*-cacheable, and the exception proves
    # the rule above: a badge URL carries an address its embedder has already
    # published on a page anyone can read. There is no visitor privacy left to
    # protect by keeping it out of shared caches, and an embed is exactly the
    # traffic shape that wants one. An hour, because the underlying score barely
    # moves and a third-party page should not re-score on every reader.
    "/badge": "public, max-age=3600",
    # Same content as /label and the same address in the URL, so it keeps
    # /label's private policy rather than the badge's public one — the sheet is
    # what somebody prints for their own house, not what they embed on a page.
    "/label.svg": _SCORE_CACHE_CONTROL,
    # A live counter. Left unlisted it would carry no Cache-Control at all, and a
    # client is free to cache a bare 200 heuristically — which for this endpoint
    # means showing a caller yesterday's remaining balance.
    "/usage": "no-store",
}


@app.middleware("http")
async def _cache_headers(request, call_next):
    """Stamp Cache-Control on successful GETs of the deterministic endpoints.

    Only 200s: an error or a 422 residential refusal must stay re-askable, and a
    cached 429 would outlive the rate-limit window that produced it.

    A request carrying ``?key=`` is never cached, whatever its path. The URL holds
    a credential, and `private, max-age=600` would write it into the visitor's
    disk cache to be found later. That does not undo the leak into access logs
    and history (see the module docstring — the header is the safe way to send a
    key), but it is the one part of the blast radius this process controls.
    """
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200:
        cc = _CACHE_CONTROL_BY_PATH.get(request.url.path)
        if cc and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store" if "key" in request.query_params else cc
    return response

# ── Rate limiting ────────────────────────────────────────────────────────────────
# Every scoring request fans out to several live upstreams — the optional keyed
# geocoder (Geoapify) and several free government APIs that throttle. Without
# a limit, one caller can drive cost and get the free endpoints blocked for
# everyone. A per-caller token bucket (default 30/min, override with the
# RATE_LIMIT env var; set it to "" / "0" to disable) fronts every endpoint via
# SlowAPIMiddleware; /healthz is exempted so probes are never throttled. "Caller"
# is the remote address, or the API key when one is recognized — see _bucket.
RATE_LIMIT = os.environ.get("RATE_LIMIT", "30/minute").strip()
_RATE_LIMIT_OFF = not RATE_LIMIT or RATE_LIMIT.lower() in ("0", "off", "none")


def _bucket(request: Request) -> str:
    """Who is being rate-limited: a recognized API key, else the remote address.

    Two callers behind one office NAT share an IP and therefore share one bucket,
    which is the right default for anonymous traffic and the wrong one for a
    caller who has identified themselves. Keying on the digest moves a keyed
    caller into a bucket of their own.

    The *rate* is still RATE_LIMIT for everyone: slowapi resolves default limits
    without a request in hand, so the per-minute ceiling cannot be varied per
    caller without replacing the limiter (see housing_label.entitlements). What a
    key changes here is who you share the bucket with, not how big it is.

    An unrecognized key falls back to the address on purpose: it must not mint a
    fresh bucket per guess, and the request is about to be refused by ``_caller``
    anyway. Must never raise — the middleware calls this before any endpoint
    runs, so an exception here would be a 500 on every request.

    The address half of this only works if the deployment lets uvicorn read
    ``X-Forwarded-For``: it trusts that header only from a peer listed in
    ``forwarded_allow_ips`` (default ``127.0.0.1``). Behind a proxy that is not on
    loopback — Render's router, for one — every caller otherwise arrives as the
    proxy, and the whole internet shares one bucket. ``render.yaml`` sets
    ``FORWARDED_ALLOW_IPS``; the Dockerfile explains why it must not be a default.
    """
    try:
        raw = request.headers.get("X-API-Key") or request.query_params.get("key")
        if raw:
            ident = entitlements.key_id(raw)
            if ident in entitlements.registry():
                return ident
    except Exception:  # noqa: BLE001 — degrade to per-IP, never fail the request
        log.exception("rate-limit bucket resolution failed; using the remote address")
    return get_remote_address(request)


_default_limits = [] if _RATE_LIMIT_OFF else [RATE_LIMIT]
limiter = Limiter(key_func=_bucket, default_limits=_default_limits)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)


# ── Callers, plans and the daily allowance ───────────────────────────────────────
# The rate limit above is a burst control; this is the day's ceiling. Both are
# no-ops on a deployment with no keys configured, where every caller resolves to
# the unmetered anonymous plan (see housing_label.entitlements).
class Caller:
    """The resolved identity of one request: a plan, and the ledger row to bill."""

    __slots__ = ("plan", "ident")

    def __init__(self, plan: entitlements.Plan, ident: str):
        self.plan, self.ident = plan, ident

    @property
    def anonymous(self) -> bool:
        return self.plan.name == entitlements.ANONYMOUS_NAME


def _anon_ident(request: Request) -> str:
    """A ledger row for a caller with no key: the embedding site, else the address.

    Anonymous callers used to share the single empty identity, which made
    ANON_DAILY_SCORES a *global* pool — one busy visitor exhausted the day for
    everybody, which is not what an operator setting that number means. They get
    a row each now.

    For a badge the row that matters is the site doing the embedding, not the
    reader whose browser fetched the image: a thousand visitors to one blog are
    one embedder, and "free below N views a day" is a sentence about the embedder.
    So the Referer's host wins when there is one.

    That is attribution, not authentication — a Referer is trivially forged and
    nothing here pretends otherwise. It is the same basis Walk Score prices its
    badge tier on, and the honest description is that it counts cooperative
    callers correctly and does not stop an uncooperative one.

    ``hostname``, not ``netloc``: the latter carries userinfo and the port, so
    ``example.com``, ``example.com:443`` and ``user@example.com`` would be three
    ledger rows for one site — which splits an honest embedder's allowance three
    ways for reasons they can't see, and hands a dishonest one a fresh allowance
    per port. Subdomains do stay distinct; collapsing those needs the public
    suffix list, and guessing at registrable domains would merge sites that
    genuinely aren't one.
    """
    referrer = request.headers.get("Referer") or request.headers.get("Origin") or ""
    host = ""
    with contextlib.suppress(ValueError):
        host = (urllib.parse.urlsplit(referrer).hostname or "")[:120]
    return f"site:{host}" if host else f"ip:{get_remote_address(request)}"


def _caller(request: Request) -> Caller:
    """Resolve the request's API key, or 401 if it was supplied and is unknown.

    Anonymity is the default and stays free. What is refused is a key that looks
    like a key and isn't one: silently treating it as anonymous would let a
    customer whose key was mistyped or rotated read their own downgrade as the
    service being slow.
    """
    raw = request.headers.get("X-API-Key") or request.query_params.get("key")
    plan = entitlements.plan_for(raw)
    if plan is None:
        raise HTTPException(401, "unknown API key")
    ident = entitlements.key_id(raw) or _anon_ident(request)
    return Caller(plan, ident)


def _meter(caller: Caller, response: Response, cost: int) -> None:
    """Charge ``cost`` scoring passes to the caller's day and stamp the headers.

    Charged per *scoring pass requested*, not per pass computed: /presets is five
    labels and a six-year /timeline is six, so metering whole requests would
    price a dropdown the same as a portfolio row. A cache hit still charges,
    because whether the answer was already in this process's memory is an
    accident of who asked first and not something a caller can see or plan
    around.
    """
    allowed, used, remaining = entitlements.ledger.charge(
        caller.ident, cost, caller.plan.daily_scores, anonymous=caller.anonymous)
    headers = {"X-Plan": caller.plan.name}
    if caller.plan.metered:
        headers["X-Quota-Limit"] = str(caller.plan.daily_scores)
        headers["X-Quota-Remaining"] = str(max(remaining or 0, 0))
        headers["X-Quota-Used"] = str(used)
    if not allowed:
        # Headers go on the exception: raising discards the injected Response, and
        # the one reply that most needs to say how much is left is this one.
        raise HTTPException(
            429,
            f"daily allowance of {caller.plan.daily_scores} scoring passes is "
            f"exhausted ({used} used, this request needed {cost}). It resets at "
            "00:00 UTC.",
            headers=headers)
    response.headers.update(headers)


# ── Result cache ─────────────────────────────────────────────────────────────────
# A scored label is stable for a location over a day (health/socio/walk/climate
# don't move intra-day), yet each request re-geocodes and re-scores end to end —
# and /label scores a second (baseline) pass on top. A bounded TTL+LRU cache of
# the finished payloads, keyed by the normalized request params, collapses repeat
# lookups (a shared address, a page reload, the same preset grid) to one fan-out.
# Bounded so it can't grow unbounded on the 512 MB host (see render.yaml).
def _env_num(name: str, default, cast):
    """Read a numeric operational knob from the environment, falling back to the
    default (with a warning) on a malformed value — a bad env var must never
    crash API startup."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return cast(raw)
    except (TypeError, ValueError):
        log.warning("Invalid %s=%r; using default %r.", name, raw, default)
        return default


_CACHE_MAXSIZE = _env_num("LABEL_CACHE_SIZE", 512, int)
_CACHE_TTL = _env_num("LABEL_CACHE_TTL", 21600.0, float)   # seconds (6 h)


class _TTLCache:
    """A small thread-safe bounded LRU cache with per-entry TTL. Disabled (always
    a miss) when maxsize or ttl is non-positive, so caching can be turned off with
    LABEL_CACHE_SIZE=0 or LABEL_CACHE_TTL=0."""

    def __init__(self, maxsize: int, ttl: float):
        self._maxsize = maxsize
        self._ttl = ttl
        self._store: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self._maxsize > 0 and self._ttl > 0

    def get(self, key):
        if not self.enabled:
            return None
        now = time.monotonic()
        with self._lock:
            hit = self._store.get(key)
            if hit is None:
                return None
            expires, value = hit
            if now > expires:
                del self._store[key]
                return None
            self._store.move_to_end(key)
            return value

    def put(self, key, value, ttl: float | None = None) -> None:
        if not self.enabled:
            return
        with self._lock:
            self._store[key] = (time.monotonic() + min(self._ttl, ttl or self._ttl), value)
            self._store.move_to_end(key)
            while len(self._store) > self._maxsize:
                self._store.popitem(last=False)   # evict least-recently-used

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_result_cache = _TTLCache(_CACHE_MAXSIZE, _CACHE_TTL)


# Cache keys are built from raw query params, so "123 Main St", "123 main st" and
# "123  Main  St " used to be three entries and three full fan-outs for one house.
# Normalize the two inputs that carry incidental variation before they reach a key:
# case and whitespace mean nothing to the geocoder, and coordinates past ~0.1 m are
# noise from a device or a link. Shared and bookmarked URLs land on one entry.
def _key_addr(address: str | None) -> str | None:
    if address is None:
        return None
    return " ".join(str(address).split()).casefold() or None


def _key_coord(v: float | None) -> float | None:
    return None if v is None else round(float(v), 6)


# ── One scoring pass per question in flight ─────────────────────────────────────
# The result cache answers a question asked AGAIN; it cannot answer one asked
# twice at once, because the first asker has not finished yet. That is not rare:
# the label page starts a score when a suggestion is picked, a double-click sends
# two, and a badge embedded on a busy page is requested by every visitor who
# arrives before the first render has been cached. Each of those used to be a full
# fan-out to the same federal services for the same answer.
#
# So the first request for a key computes, and an identical one arriving while it
# runs waits for that result. A waiter whose leader failed computes for itself
# rather than inheriting the failure — the leader's exception may be its own bad
# minute. The wait is bounded by the same budget the leader works under.
_inflight: dict = {}
_inflight_lock = threading.Lock()


def _waiter_timeout() -> float | None:
    return config.UPSTREAM_BUDGET + 5 if config.UPSTREAM_BUDGET else None


def _single_flight(key, compute):
    from concurrent.futures import Future
    with _inflight_lock:
        pending = _inflight.get(key)
        leader = pending is None
        if leader:
            pending = _inflight[key] = Future()
    if not leader:
        # The leader works under the request budget; past it (plus the payload
        # build) it has failed in all but name. A disabled budget (0) means no
        # deadline anywhere, so the wait is unbounded too — a timeout here would
        # turn every slow-but-healthy pass into a stampede of duplicates.
        try:
            return pending.result(timeout=_waiter_timeout())
        except Exception:  # noqa: BLE001 — the leader failed or overran; try ourselves
            return compute()
    try:
        result = compute()
    except BaseException as exc:
        pending.set_exception(exc)
        raise
    else:
        pending.set_result(result)
        return result
    finally:
        with _inflight_lock:
            if _inflight.get(key) is pending:
                del _inflight[key]


@app.get("/healthz")
@limiter.exempt
def healthz() -> dict:
    return {"ok": True}


# ── Address autocomplete (Geoapify when keyed, else Photon) ──────────────────────

_SUGGEST_MIN_CHARS = 3
_SUGGEST_MAX_CHARS = 200
_SUGGEST_LIMIT = 5
_SUGGEST_TIMEOUT = 4          # seconds — interactive typeahead: fail fast, no retries


def _suggest_get(url: str, params: dict) -> dict | None:
    """Single short-timeout GET for the typeahead (no retries) → JSON or None.

    Unlike the pipeline's _get, this never retries — a slow/4xx upstream (e.g. a
    bad API key) must fail fast so the page falls back quickly, not after minutes.
    """
    try:
        r = utils.http_session().get(url, params=params, headers=HEADERS, timeout=_SUGGEST_TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception:  # noqa: BLE001 — any failure → quietly fall back / empty
        return None


def _coord(v) -> float | None:
    """Parse a coordinate to float, or None if it isn't numeric."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ── Residential vs non-residential POI classification ────────────────────────────
# The geocoder knows what a place *is* (a stadium, an office tower, a store) via
# OSM tags — a signal the NSI-at-coordinate screen can't recover, because a
# non-residential address in a dense downtown sits amid residential towers and the
# neighborhood scan reads "residential". So we classify the suggestion here and
# carry the verdict to /label, which refuses to score a positively non-residential
# place. Returns True (a dwelling), False (positively non-residential), or None
# (unknown — a plain street address / untagged result, left for the NSI screen).
_RESIDENTIAL_BUILDING_VALUES = frozenset({
    "residential", "apartments", "house", "detached", "semidetached_house",
    "terrace", "dormitory", "bungalow", "cabin", "static_caravan", "houseboat",
    "duplex", "manufactured", "hut", "farm",
})
_NONRES_OSM_KEYS = frozenset({
    "shop", "office", "amenity", "leisure", "tourism", "aeroway", "railway",
    "industrial", "military", "man_made", "healthcare", "historic", "craft",
    "club", "emergency", "power", "aerialway", "public_transport", "sport",
})
_NONRES_BUILDING_VALUES = frozenset({
    "commercial", "office", "retail", "industrial", "warehouse", "stadium",
    "hospital", "school", "university", "college", "church", "cathedral",
    "chapel", "mosque", "temple", "synagogue", "hotel", "motel", "supermarket",
    "civic", "government", "public", "train_station", "transportation",
    "kindergarten", "sports_centre", "sports_hall", "grandstand", "hangar",
    "parking", "garage", "garages", "fire_station",
})


def _residential_hint(osm_key, osm_value) -> bool | None:
    """Coarse residential verdict from a Photon feature's OSM tags."""
    k = (osm_key or "").strip().lower()
    v = (osm_value or "").strip().lower()
    if k == "building":
        if v in _RESIDENTIAL_BUILDING_VALUES:
            return True
        if v in _NONRES_BUILDING_VALUES:
            return False
        return None                       # building=yes / other → defer to NSI screen
    if k in _NONRES_OSM_KEYS:
        return False
    return None                           # place / highway / boundary → unknown


def _photon_label(props: dict) -> str:
    """Build a one-line US label from a Photon feature's properties.

    A plain address renders as "<house> <street>, city, state, postcode".
    A *named* feature — a business, campus, or landmark, where Photon puts the
    name in `name` — leads with the name and then appends its street address, so
    searching by place or company name shows the address it resolves to (e.g.
    "Acme Corp, 500 Oak Ave, Memphis, TN"). Named features with no street data
    still fall back to just the name + city/state.
    """
    def _clean(v):
        return v.strip() if isinstance(v, str) else v

    # Strip upstream fields before comparing/composing so trivial formatting
    # differences (e.g. a trailing space in `street`) don't defeat the name-vs-
    # street de-dup and produce a doubled "Main St, Main St, …" label.
    house = _clean(props.get("housenumber"))
    street = _clean(props.get("street"))
    name = _clean(props.get("name"))
    if house and street:
        addr_line = f"{house} {street}"
    elif street:
        addr_line = street
    else:
        addr_line = ""
    # Lead with the POI name (when it isn't just the street name repeated), then
    # its street address — otherwise the label is the plain street address.
    if name and name != street:
        line1 = f"{name}, {addr_line}" if addr_line else name
    else:
        line1 = addr_line or name or ""
    parts = [_clean(p) for p in (line1, props.get("city"), props.get("state"), props.get("postcode"))]
    return ", ".join(p for p in parts if p)


def _photon_features_to_suggestions(features: list, limit: int) -> list[dict]:
    """Slim US-only [{label, lat, lon}] from a Photon GeoJSON feature list."""
    out: list[dict] = []
    for f in features or []:
        props = f.get("properties") or {}
        cc = props.get("countrycode") or ""           # US-only (the scorer is US-only)
        if cc.upper() != "US":                         # case-insensitive: Photon uses "US",
            continue                                   # but self-hosted instances may differ
        coords = (f.get("geometry") or {}).get("coordinates") or []
        if len(coords) != 2:                          # Photon coords are [lon, lat]
            continue
        lat, lon = _coord(coords[1]), _coord(coords[0])
        if lat is None or lon is None:
            continue
        label = _photon_label(props)
        if not label:
            continue
        out.append({"label": label, "lat": lat, "lon": lon,
                    "residential": _residential_hint(props.get("osm_key"), props.get("osm_value"))})
        if len(out) >= limit:
            break
    return out


def _geoapify_label(r: dict) -> str:
    """One-line US address label from a Geoapify autocomplete result."""
    region = " ".join(x for x in (r.get("state_code") or r.get("state"), r.get("postcode")) if x)
    parts = [p for p in (r.get("address_line1") or r.get("name"), r.get("city"), region) if p]
    if parts:
        return ", ".join(parts)
    # fallback: Geoapify's pre-formatted string, minus the country suffix
    f = r.get("formatted") or ""
    for suffix in (", United States of America", ", United States"):
        if f.endswith(suffix):
            return f[: -len(suffix)]
    return f


def _geoapify_residential(r: dict) -> bool | None:
    """Coarse residential verdict from a Geoapify result's category/result_type."""
    cat = (r.get("category") or "").strip().lower()
    if cat.startswith("building.residential") or cat.startswith("accommodation.apartment"):
        return True
    nonres_prefixes = ("commercial", "catering", "office", "leisure", "tourism",
                       "building.commercial", "building.office", "building.retail",
                       "building.industrial", "education", "healthcare", "industrial",
                       "service", "entertainment", "sport", "religion")
    if any(cat.startswith(p) for p in nonres_prefixes):
        return False
    return None


def _geoapify_results_to_suggestions(results: list, limit: int) -> list[dict]:
    """Slim US-only [{label, lat, lon, residential}] from Geoapify autocomplete results."""
    out: list[dict] = []
    for r in results or []:
        if (r.get("country_code") or "").lower() != "us":   # US-only (the scorer is US-only)
            continue
        lat, lon = _coord(r.get("lat")), _coord(r.get("lon"))
        if lat is None or lon is None:
            continue
        label = _geoapify_label(r)
        if not label:
            continue
        out.append({"label": label, "lat": lat, "lon": lon,
                    "residential": _geoapify_residential(r)})
        if len(out) >= limit:
            break
    return out


# ── Google Places Autocomplete (New) — best US business/landmark coverage ────────
# Photon/Geoapify miss many US company HQs (e.g. "Unum" resolves to a village in
# Yemen on Photon). Google Autocomplete finds them and, being the typeahead-native
# API, ranks canonical entities well. Predictions carry the place `types` (drive
# the same residential screen) and a place_id resolved to coords via /place. The
# key is server-side only. Highest priority when configured.
_GOOGLE_NONRES_TYPES = frozenset({
    "stadium", "arena", "bank", "atm", "store", "shopping_mall", "supermarket",
    "department_store", "clothing_store", "school", "university", "primary_school",
    "secondary_school", "hospital", "doctor", "pharmacy", "airport", "train_station",
    "transit_station", "bus_station", "subway_station", "light_rail_station",
    "church", "mosque", "synagogue", "hindu_temple", "place_of_worship", "restaurant",
    "cafe", "bar", "gym", "museum", "library", "city_hall",
    "local_government_office", "courthouse", "police", "fire_station", "post_office",
    "warehouse", "storage", "car_dealer", "car_repair", "gas_station", "parking",
    "corporate_office", "insurance_agency", "accounting", "lawyer", "real_estate_agency",
    "finance", "tourist_attraction", "amusement_park", "zoo", "movie_theater",
    "night_club", "lodging", "hotel", "motel", "convenience_store", "electronics_store",
    "hardware_store", "furniture_store", "shopping_center", "factory",
})
_GOOGLE_RES_TYPES = frozenset({
    "street_address", "premise", "subpremise", "route", "geocode", "postal_code",
    "neighborhood", "sublocality", "locality", "intersection",
})


def _google_residential(types) -> bool | None:
    """Coarse residential verdict from a Google place's `types`."""
    t = {str(x).lower() for x in (types or [])}
    if t & _GOOGLE_NONRES_TYPES:
        return False
    # A named establishment / point of interest that isn't an address-like type is a
    # business, not a home → non-residential (a home is never an "establishment").
    if ("establishment" in t or "point_of_interest" in t) \
            and not (t & {"premise", "subpremise", "street_address"}):
        return False
    return None                          # plain address / unknown → defer to NSI screen


def _google_label(place: dict) -> str:
    """One-line US label: lead with the business/place name, then its address."""
    disp = ((place.get("displayName") or {}).get("text") or "").strip()
    addr = (place.get("formattedAddress") or "").strip()
    for suffix in (", USA", ", United States"):
        if addr.endswith(suffix):
            addr = addr[: -len(suffix)].strip()
    if disp and addr and not addr.startswith(disp):
        return f"{disp}, {addr}"
    return addr or disp


def _google_prediction_label(pred: dict) -> str:
    """One-line label from an Autocomplete prediction, minus the country suffix."""
    txt = ((pred.get("text") or {}).get("text") or "").strip()
    if not txt:
        sf = pred.get("structuredFormat") or {}
        main = ((sf.get("mainText") or {}).get("text") or "").strip()
        sec = ((sf.get("secondaryText") or {}).get("text") or "").strip()
        txt = ", ".join(p for p in (main, sec) if p)
    for suffix in (", USA", ", United States"):
        if txt.endswith(suffix):
            txt = txt[: -len(suffix)].strip()
    return txt


def _google_predictions_to_suggestions(suggestions: list, limit: int) -> list[dict]:
    """Slim [{label, place_id, residential}] from Autocomplete predictions. These
    carry a place_id but NO coordinates — the frontend resolves the picked one's
    lat/lon via /place (Place Details) so the pair is one billed session."""
    out: list[dict] = []
    for s in suggestions or []:
        pred = s.get("placePrediction") or {}
        pid = pred.get("placeId")
        if not pid:
            continue                          # query predictions (no place) → skip
        label = _google_prediction_label(pred)
        if not label:
            continue
        out.append({"label": label, "place_id": pid,
                    "residential": _google_residential(pred.get("types"))})
        if len(out) >= limit:
            break
    return out


def _google_detail_to_result(place: dict) -> dict | None:
    """{label, lat, lon, residential} from a Place Details response, or None."""
    loc = place.get("location") or {}
    lat, lon = _coord(loc.get("latitude")), _coord(loc.get("longitude"))
    if lat is None or lon is None:
        return None
    label = _google_label(place)
    if not label:
        return None
    return {"label": label, "lat": lat, "lon": lon,
            "residential": _google_residential(place.get("types"))}


_GOOGLE_AC_FIELD_MASK = ("suggestions.placePrediction.placeId,suggestions.placePrediction.text,"
                         "suggestions.placePrediction.structuredFormat,"
                         "suggestions.placePrediction.types")
_GOOGLE_DETAILS_FIELD_MASK = "location,formattedAddress,displayName,types"


def _google_autocomplete_request(text: str, session: str | None):
    """POST the Autocomplete query; returns the requests.Response (may raise)."""
    body = {"input": text, "includedRegionCodes": ["us"], "languageCode": "en"}
    if session:
        body["sessionToken"] = session
    return utils.http_session().post(
        GOOGLE_PLACES_AUTOCOMPLETE_URL, json=body,
        headers={
            **HEADERS, "Content-Type": "application/json",
            "X-Goog-Api-Key": GOOGLE_PLACES_API_KEY,
            "X-Goog-FieldMask": _GOOGLE_AC_FIELD_MASK,
        },
        timeout=_SUGGEST_TIMEOUT,
    )


def _google_details_request(place_id: str, session: str | None):
    """GET Place Details for a place_id; returns the requests.Response (may raise)."""
    params = {"sessionToken": session} if session else None
    return utils.http_session().get(
        GOOGLE_PLACES_DETAILS_URL.rstrip("/") + "/"
        + urllib.parse.quote(place_id, safe=""), params=params,
        headers={
            **HEADERS,
            "X-Goog-Api-Key": GOOGLE_PLACES_API_KEY,
            "X-Goog-FieldMask": _GOOGLE_DETAILS_FIELD_MASK,
        },
        timeout=_SUGGEST_TIMEOUT,
    )


def _google_json(r, what: str) -> dict | None:
    """Response → JSON, or None with a WARNING (so a misconfigured key surfaces in
    the server logs). The error body names the exact cause; never the key."""
    if not r.ok:
        log.warning("Google Places %s HTTP %s: %s", what, r.status_code, (r.text or "")[:300])
        return None
    try:
        return r.json()
    except Exception as exc:  # noqa: BLE001
        log.warning("Google Places %s returned non-JSON: %s", what, exc)
        return None


def _google_suggest(text: str, session: str | None) -> dict | None:
    """Autocomplete → JSON or None (quiet fallback to the next provider)."""
    try:
        r = _google_autocomplete_request(text, session)
    except Exception as exc:  # noqa: BLE001 — network/timeout
        log.warning("Google Places autocomplete failed (network): %s", exc)
        return None
    return _google_json(r, "autocomplete")


def _google_probe(text: str, session: str | None = None) -> dict:
    """Diagnose the Google Autocomplete path for /suggest?debug=1 — the HTTP status
    and Google's own error message (never the key)."""
    try:
        r = _google_autocomplete_request(text, session)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"request failed: {exc}"}
    try:
        body = r.json()
    except Exception:  # noqa: BLE001
        body = {"raw": (r.text or "")[:300]}
    if r.ok:
        return {"ok": True, "http_status": r.status_code,
                "results": len(body.get("suggestions") or [])}
    err = (body or {}).get("error") or {}
    return {"ok": False, "http_status": r.status_code,
            "google_status": err.get("status"),
            "message": err.get("message") or body}


_SESSION_MAX_CHARS = 128            # a client UUID session token; bound the input

# A Google place_id goes into a URL *path segment*, so it decides which endpoint
# the server's own API key is spent on. `requests` resolves ".." the way any URL
# client does, which turns a place_id of "../../../v1/places:searchText" into a
# request to a different Places endpoint carrying X-Goog-Api-Key. The host is
# fixed, so this is not open SSRF — it is the caller choosing what the operator's
# billed credential is used for, which is enough. Google's ids are URL-safe
# base64-ish, so an allowlist is both exact and cheap; anything else is a 400
# rather than a quietly rewritten upstream call.
_PLACE_ID_RE = re.compile(r"\A[A-Za-z0-9_-]{1,512}\Z")


@app.get("/suggest")
def suggest(q: str | None = None, session: str | None = None, debug: bool = False):
    """US address / place-name typeahead. Resolves business, campus, and landmark
    names as well as street addresses, so typing a company or place name surfaces
    the address it sits at, plus a `residential` verdict per result (used by the
    residential screen). Back-end priority: Google Places (best US business/landmark
    coverage) when `GOOGLE_PLACES_API_KEY` is set, else Geoapify when
    `GEOAPIFY_API_KEY` is set (sharper US ranking), else keyless Photon — each
    falling back to the next if unreachable. Degrades to [] — never breaks the page.

    Google Autocomplete results carry a `place_id` (no coordinates); the caller
    resolves the picked one's lat/lon via GET /place. Geoapify/Photon results carry
    `lat`/`lon` directly. `session` is a client-generated token that bundles a
    typeahead's autocomplete calls + its one /place lookup into a single billed
    Google session (ignored by Geoapify/Photon).

    `?debug=1` returns which providers are configured and, when a Google key is
    set, a live probe of the Google call (HTTP status + Google's error message,
    never the key) so a misconfigured key can be diagnosed without server logs."""
    text = (q or "").strip()
    session = (session or "").strip()[:_SESSION_MAX_CHARS] or None
    if debug:
        info = {"query": text, "configured": {
            "google": bool(GOOGLE_PLACES_API_KEY),
            "geoapify": bool(GEOAPIFY_API_KEY),
            "photon": True,
        }}
        if GOOGLE_PLACES_API_KEY and len(text) >= _SUGGEST_MIN_CHARS:
            info["google_probe"] = _google_probe(text[:_SUGGEST_MAX_CHARS], session)
        return info
    if len(text) < _SUGGEST_MIN_CHARS:
        return []                                     # too short — empty, not an error
    text = text[:_SUGGEST_MAX_CHARS]

    if GOOGLE_PLACES_API_KEY:
        data = _google_suggest(text, session)
        if data is not None:                          # only fall through if unreachable
            return _google_predictions_to_suggestions(data.get("suggestions") or [], _SUGGEST_LIMIT)

    if GEOAPIFY_API_KEY:
        data = _suggest_get(GEOAPIFY_URL, {
            "text": text, "apiKey": GEOAPIFY_API_KEY,
            "filter": "countrycode:us", "limit": _SUGGEST_LIMIT,
            "format": "json", "lang": "en",
        })
        if data is not None:                          # only fall back to Photon if unreachable
            return _geoapify_results_to_suggestions(data.get("results") or [], _SUGGEST_LIMIT)

    data = _suggest_get(PHOTON_URL, {
        "q": text,
        "limit": _SUGGEST_LIMIT * 3,                  # over-fetch so the US filter isn't starved
        "lang": "en",
    })
    if not data:                                      # upstream down/timeout → quietly empty
        return []
    return _photon_features_to_suggestions(data.get("features") or [], _SUGGEST_LIMIT)


@app.get("/place")
def place(place_id: str | None = None, session: str | None = None) -> dict:
    """Resolve a Google Autocomplete `place_id` to `{label, lat, lon, residential}`
    via Place Details, closing the `session` started by /suggest (so the pair bills
    as one Google session). Only meaningful with a Google key; returns 404 when the
    place can't be resolved and 503 when Places isn't configured/unreachable. The
    key is proxied server-side and never returned."""
    pid = (place_id or "").strip()
    if not pid:
        raise HTTPException(400, "place_id is required")
    if not _PLACE_ID_RE.match(pid):
        raise HTTPException(400, "malformed place_id")
    if not GOOGLE_PLACES_API_KEY:
        raise HTTPException(503, "Place lookup is unavailable (no Google Places key configured).")
    session = (session or "").strip()[:_SESSION_MAX_CHARS] or None
    try:
        r = _google_details_request(pid, session)
    except Exception as exc:  # noqa: BLE001 — network/timeout
        log.warning("Google Places details failed (network): %s", exc)
        raise HTTPException(503, "Place lookup is temporarily unavailable.")
    data = _google_json(r, "details")
    result = _google_detail_to_result(data) if data else None
    if result is None:
        raise HTTPException(404, "Could not resolve that place.")
    return result


@contextlib.contextmanager
def _upstream_timing(context: str):
    """Record this request's upstream timings and report them, always.

    A scoring request is a dozen live federal fetches; the window is what turns
    "the page was slow" into "earthquake.usgs.gov took 23s of it". Closing it in
    a ``finally`` is not tidiness: recording is per-thread and these threads are
    reused, so a window left open by a request that raised is one the next
    request starts filling. And the timings of a request that failed are the ones
    most worth having — a 502 after three minutes of upstream is exactly the line
    somebody will go looking for.

    The window is also this request's spending limit — ``config.UPSTREAM_BUDGET``
    for the score, ``config.UPSTREAM_HOST_BUDGET`` for any one dataset in it — so
    a service having a bad afternoon costs its own dimension an N/A instead of
    costing the reader the label. The limits live on the window rather than in the
    fetchers for the same reason the timings do: there is one seam, and a dataset
    added next year is inside it the day it is written.
    """
    utils.begin(budget=config.UPSTREAM_BUDGET, per_host=config.UPSTREAM_HOST_BUDGET)
    started = time.monotonic()
    try:
        yield
    finally:
        utils.log_upstreams(context, time.monotonic() - started)


def _dropped_datasets() -> list[dict]:
    """The datasets this score gave up waiting for, named for a reader.

    Rides on the payload because the alternative is a row that says N/A and
    nothing else, which reads as "we don't know anything about your address" when
    the truth is "one public service was slow for ninety seconds". The host
    travels with the name so an operator reading a saved payload can tell which
    service it was without matching prose against a roster.
    """
    return [{"host": h, "dataset": utils.dataset_name(h)} for h in utils.starved()]


# How long an incomplete label is remembered. Long enough that reloading, going back
# or switching views is instant while a service is down; short enough that the
# missing piece turns up soon after it recovers.
_INCOMPLETE_TTL = 60.0


def _remember(key, value, structure_unavailable: bool) -> None:
    """Cache a scored result: for the full TTL if complete, else for a minute."""
    _result_cache.put(key, value,
                      None if _may_cache(structure_unavailable) else _INCOMPLETE_TTL)


def _may_cache(structure_unavailable: bool) -> bool:
    """Whether a scored result is complete enough to pin to its coordinate.

    Two ways it isn't. NSI was unreachable, so the building rests on generic
    defaults. Or a dataset was dropped for being too slow, so a dimension is N/A
    this minute and fine the next. Caching either pins a degraded answer to the
    URL for the whole TTL — and these URLs get bookmarked and shared.
    """
    return not (structure_unavailable or utils.starved() or utils.went_without())


def _timing_context(name: str, address, lat, lon) -> str:
    """Name a request in the timing log without writing down where somebody lives.

    The line exists to say which upstream was slow, not for whom. An address is
    reduced to a short digest: enough to tell two concurrent requests apart and
    to group retries of one, and no way back to the street. This module already
    argues (see the Cache-Control block) that where a visitor lives is not to be
    handed around casually; a log line at INFO on every successful score is
    exactly the casual place. Before this, an address reached the log only when
    scoring raised.

    Coordinates are kept as they are — they are the handle an operator needs to
    reproduce a slow score — and only when both halves are present, because
    "None,None" is not a location, it is a /presets call with no address.
    """
    key = _key_addr(address)
    if key:
        return f"{name} addr#{hashlib.sha256(key.encode('utf-8')).hexdigest()[:8]}"
    if lat is not None and lon is not None:
        return f"{name} {lat},{lon}"
    return name


def _times_upstreams(name: str):
    """Give an endpoint the timing window, without reshaping its body.

    A decorator rather than a ``with`` inside each one: these bodies run 70 to
    115 lines and wrapping them by hand is five reindentations for no behavior,
    which is how a mechanical edit becomes a bug on a production fix. FastAPI
    reads the signature through ``functools.wraps``, so the endpoint it sees is
    the one that was written.

    It goes on every endpoint that scores, because the one that hangs is never
    the one you instrumented.
    """
    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            with _upstream_timing(_timing_context(
                    name, kwargs.get("address"), kwargs.get("lat"), kwargs.get("lon"))):
                return fn(*args, **kwargs)
        return wrapper
    return decorate


@app.get("/label")
def label(
    response: Response,
    caller: Caller = Depends(_caller),
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    preset: str | None = None,
    construction: str | None = None,
    year_built: int | None = None,
    foundation: str | None = None,
    condition: str | None = None,
    value: float | None = None,
    units: int | None = None,
    sqft: float | None = None,
    lot_acres: float | None = None,
    flood_zone: str | None = None,
    bldg_material: str | None = None,
    stories: int | None = None,
    owner_occupied: bool | None = None,
    upgrades: str | None = None,
    water_source: str | None = None,
    sewer: str | None = None,
    lot_context: str | None = None,
    allow_non_residential: bool = False,
    nonresidential: bool = False,
) -> dict:
    """Return the full nutrition-label payload for an address or lat/lon.

    `upgrades` is a comma-separated list of resilience-upgrade flags (see
    BONUS_FLAGS), e.g. ``upgrades=solar,fortified_roof,hurricane_straps``.
    `bldg_material` (wood|masonry|concrete|steel) and `stories` describe a
    multi-unit building's shell for Resilience/Durability when NSI didn't detect it.

    A real address (no `preset`) is refused with **422** — the label rates
    residential dwellings only — when it is positively non-residential: NSI or the
    USA Structures footprint occupancy class identifies it as such, OR the caller
    passes `nonresidential=true` (set by the frontend when the picked geocoder
    suggestion was a non-residential POI, e.g. a stadium or office tower — a signal
    the coordinate alone can't recover downtown). Pass `allow_non_residential=true`
    to score it anyway.
    """
    bldg_material, upgrade_list = _validate_request(
        address=address, lat=lat, lon=lon, preset=preset, construction=construction,
        foundation=foundation, condition=condition, flood_zone=flood_zone,
        bldg_material=bldg_material, stories=stories, upgrades=upgrades,
        water_source=water_source, sewer=sewer, lot_context=lot_context,
        year_built=year_built)

    # Geocoder-sourced non-residential screen: the picked suggestion was a
    # positively non-residential POI (stadium, office, store — classified from OSM
    # tags in /suggest). Refuse it up front, since the NSI-at-coordinate screen
    # can't see it in a residential-dense downtown. A hypothetical `preset` isn't a
    # real address, and `allow_non_residential` is the explicit override.
    if nonresidential and not allow_non_residential and preset is None:
        raise HTTPException(422, _NON_RESIDENTIAL_MESSAGE)

    _meter(caller, response, 1)

    cache_key = ("label", _key_addr(address), _key_coord(lat), _key_coord(lon),
                 preset, construction, year_built,
                 foundation, condition, value, units, sqft, lot_acres, flood_zone,
                 bldg_material, stories, owner_occupied,
                 tuple(upgrade_list),   # already sorted + unique
                 water_source, sewer, lot_context, allow_non_residential)
    cached = _result_cache.get(cache_key)
    if cached is not None:
        return cached

    # Two identical requests in flight share one scoring pass: the second waits
    # for the first instead of fanning out to the same dozen datasets again. See
    # _single_flight for when that happens and what it costs.
    def compute() -> dict:
        # One window per scoring request, opened and — whatever happens — closed.
        # A request that raises must not leave one open on a threadpool thread for
        # the next request to start filling, and its timings are the ones most worth
        # having: a 502 after three minutes of upstream is the log line you want.
        with _upstream_timing(_timing_context("label", address, lat, lon)):
            try:
                cfg, r, lbl = build_label_parts(
                    address=address, lat=lat, lon=lon, preset=preset, flood_zone=flood_zone,
                    upgrades=upgrade_list,
                    allow_network=True, allow_non_residential=allow_non_residential,
                    year_built=year_built, construction=construction, foundation=foundation,
                    condition=condition, value=value, units=units, sqft=sqft, lot_acres=lot_acres,
                    bldg_material=bldg_material, stories=stories,
                    owner_occupied=owner_occupied,
                    water_source=water_source, sewer=sewer, lot_context=lot_context,
                )
            except NonResidentialProperty as exc:
                # Not bad input — a deliberate residential-only screen. 422 (Unprocessable
                # Content) lets the frontend distinguish "we won't score this" from a 400
                # validation error or a 502 upstream failure, and show the guidance verbatim.
                raise HTTPException(422, str(exc))
            except ValueError as exc:
                raise HTTPException(400, str(exc))
            except Exception:  # noqa: BLE001 — don't leak internals; log server-side
                log.exception("scoring failed (address=%r lat=%r lon=%r)", address, lat, lon)
                raise HTTPException(502, "scoring failed")
            payload = label_payload(cfg, r, lbl)
            # When the scored home IS its own baseline comparable, the delta is 0 by
            # definition — reuse the already-computed house cost instead of a redundant
            # (network-hitting) second scoring pass. See _is_self_baseline.
            is_self_baseline = _is_self_baseline(
                preset, year_built=year_built, construction=construction,
                foundation=foundation, condition=condition, bldg_material=bldg_material,
                upgrade_list=upgrade_list,
            )
            _attach_baseline_cost(payload, lbl, cfg, self_baseline=is_self_baseline)
            _attach_detached_cost(payload, r, cfg)   # multi-unit → density-dividend line
            # Which datasets this score stopped waiting for, if any. What comes back
            # is the rest of the label — that is the whole point of the budget — but a
            # reader looking at an N/A row is owed the reason: "one public dataset was
            # slow just now, try again in a minute" is a very different thing to be
            # told than "we have nothing for your address".
            dropped = _dropped_datasets()
            if dropped:
                payload["slow_upstreams"] = dropped
            # Don't pin a degraded label. When NSI structure detection was unavailable
            # (a transient upstream outage), the building falls back to generic defaults —
            # caching that would pin a wrong "single-family / defaults" label onto this
            # exact coordinate for the whole TTL, poisoning a bookmarked or shared URL.
            # So it is kept for a minute only (_INCOMPLETE_TTL), then re-detected. A
            # dataset dropped for slowness, or found to be down, is the same bargain.
            missing = bool(getattr(lbl.get("location"), "structure_unavailable", False))
            _remember(cache_key, payload, missing)
            if not _may_cache(missing):      # the browser should not keep it longer than we do
                response.headers["Cache-Control"] = f"private, max-age={_INCOMPLETE_TTL:.0f}"
            return payload

    return _single_flight(cache_key, compute)


_BASELINE_LABEL = "a same-size 2000-era frame home"

# Subject attributes the baseline comparable inherits so the cost delta isolates
# construction QUALITY, not size or exposure. Energy scales with sqft and expected
# loss scales with value/units and flood exposure, so a baseline fixed at 2,000 sqft
# / $160k / zone X would make any large, valuable, or flood-exposed home look
# expensive regardless of build. We copy only these size/exposure fields; the
# baseline keeps the preset's typical-2000-frame construction (year built, material,
# condition, foundation). flood_zone is handled separately (explicit kwarg below)
# because the preset hard-codes it to "X" and would otherwise never match the
# subject's real, location-derived zone.
_BASELINE_SIZE_FIELDS = ("sqft", "value", "units", "stories", "lot_acres")


def _is_self_baseline(preset, *, year_built, construction, foundation, condition,
                      bldg_material, upgrade_list) -> bool:
    """True when a scored home already IS its own baseline comparable, so the cost
    delta is 0 and the second scoring pass can be skipped.

    Only ``preset="baseline"`` homes qualify. The comparable inherits the subject's
    size / value / flood exposure (see ``_attach_baseline_cost``), so those never
    matter here. A construction arg counts as a real difference only when it
    *differs from the baseline preset's own default* — passing the default value
    (e.g. ``year_built=2000`` or ``construction=frame``) is a no-op that still
    describes the baseline build. Comparisons are explicit (``== default`` / ``is
    None``), not truthiness, so a falsy-but-real value like ``year_built=0`` (not
    range-validated upstream) is correctly treated as a difference.
    """
    if preset != "baseline":
        return False
    b = PRESETS["baseline"]
    return (
        (year_built is None or year_built == b["year_built"])
        and (construction is None or construction == b["construction"])
        and (foundation is None or foundation == b["foundation"])
        and (condition is None or condition == b["condition"])
        and bldg_material is None            # baseline is single-family (no material)
        and not upgrade_list
    )


def _attach_baseline_cost(payload: dict, lbl: dict, cfg: dict,
                          self_baseline: bool = False) -> None:
    """Score a same-size 2000-era frame comparable at the SAME resolved location
    and attach its cost flows, so the frontend can present the lifetime cost as a
    delta vs. an equivalent typical home (research/lifetime-cost-research.md).

    The comparable matches the subject home's size/value/exposure and differs only
    in construction, so the delta reflects build quality rather than square footage.

    Best-effort: the cost strip is optional and must never break the label. The
    already-fetched location dimensions are reused as overrides so the baseline
    pass does not re-hit the health/socio/walk APIs — it only needs the
    construction-driven energy + expected-loss flows.

    When the scored home already *is* the baseline (``self_baseline``), skip the
    second scoring pass and reuse the house's own cost flows (delta 0).
    """
    # Self-baseline delta is 0 and reuses the already-computed house cost, so it
    # needs no location — attach it before the location guard so a failed geocode
    # doesn't drop the strip in this case.
    if self_baseline:
        flows = dict(payload.get("cost") or {})
        flows["label"] = _BASELINE_LABEL
        payload["baseline_cost"] = flows
        return
    loc = lbl.get("location")
    if loc is None:
        return
    main = {d["key"]: d.get("score") for d in lbl.get("dimensions", [])}
    overrides = {k: main.get(k) for k in ("health", "socioeconomic", "walkability")}
    size_fields = {k: cfg.get(k) for k in _BASELINE_SIZE_FIELDS if cfg.get(k) is not None}
    # Match the subject's resolved flood zone (build_label_parts always sets it,
    # auto-derived from the location when not supplied). Passed as the explicit
    # kwarg so it overrides the baseline preset's hard-coded "X".
    flood_zone = cfg.get("flood_zone")
    try:
        _bcfg, _br, _blbl = build_label_parts(
            preset="baseline", location=loc, allow_network=True, overrides=overrides,
            flood_zone=flood_zone, **size_fields,
        )
    except Exception:  # noqa: BLE001 — never fail the label over the cost strip
        log.exception("baseline cost scoring failed")
        return
    flows = cost_flows(_br, _blbl)
    flows["label"] = _BASELINE_LABEL
    payload["baseline_cost"] = flows


_DETACHED_LABEL = "the same home standing alone"


def _attach_detached_cost(payload: dict, r: dict, cfg: dict) -> None:
    """For a MULTI-UNIT building, attach the run-and-insure cost of *the same home
    standing alone* — same size, value, and build quality, detached instead of
    stacked — so the frontend can show the density dividend in dollars.

    This isolates DENSITY, holding everything else fixed: the only two things a
    party wall changes are (1) heating/cooling energy — the same home is scored off
    a different ResStock building-type EUI benchmark when detached, so the ratio of
    the two benchmarks (``energy_detached_ratio``, surfaced by the energy model)
    reprices its energy — and (2) flood exposure — only a building's lowest floors
    flood (``flood_floor``). Reversing exactly those two factors off the unit's own
    already-scored flows gives the detached comparable without a second scoring pass,
    and without letting any material/BRM/size difference leak in (that would be
    quality, not density — the same-size headline's job). The shared-*infrastructure*
    side of density shows separately in Infrastructure Burden.

    Best-effort and only for units > 1; single-family homes skip it entirely.
    """
    # Use the *effective* unit count the energy model actually scored — the
    # detected-or-entered ``structure.num_units``, NOT ``cfg["units"]``. An
    # NSI-detected building leaves cfg["units"] at its default of 1, so gating on it
    # would skip the line for exactly the towers this is meant to serve.
    struct = payload.get("structure") or {}
    try:
        units = int(struct.get("num_units") or cfg.get("units") or 1)
    except (TypeError, ValueError):   # best-effort: a malformed count must not break the label
        return
    if units <= 1:
        return
    house = payload.get("cost")
    if not house:
        return
    detached = dict(house)
    # (1) Reprice energy at the detached benchmark. energy_detached_ratio =
    #     detached-base-EUI / this-building-type-base-EUI (the within-cell and
    #     feature factors cancel). >1 → detached costs more (density helped);
    #     <1 → detached costs less (small MF is less efficient per sqft).
    ratio = (payload.get("metrics") or {}).get("energy_detached_ratio")
    if house.get("annualEnergyCost") is not None and ratio is not None:
        try:
            ratio = float(ratio)
        except (TypeError, ValueError):   # best-effort: never break label rendering
            ratio = 0.0
        if ratio > 0:
            detached["annualEnergyCost"] = round(house["annualEnergyCost"] * ratio)
    # (2) Undo the floor-aware flood reduction → full ground-floor exposure. Only
    #     the flood peril moves; the other perils' losses are unchanged.
    flood_floor = r.get("flood_floor") or 1.0
    if house.get("expectedAnnualLoss") is not None and 0 < flood_floor < 1:
        extra_flood = (r.get("flood_loss") or 0.0) * (1.0 / flood_floor - 1.0)
        base_loss = r.get("total_loss")   # explicit None check: a real 0.0 loss must survive
        if base_loss is None:
            base_loss = house["expectedAnnualLoss"]
        detached["expectedAnnualLoss"] = round(base_loss + extra_flood)
    detached["label"] = _DETACHED_LABEL
    payload["detached_cost"] = detached


# The construction profiles shown on the Label page, scored side by side at one
# location. (name, preset, description) — mirrors the old sample-data generator.
_WEBSITE_PRESETS = [
    ("Worst Case",     "worst-case",     "1945 wood frame, AE flood zone, poor condition"),
    ("Baseline",       "baseline",       "2000 wood frame, X flood zone, average condition"),
    ("Premium",        "premium",        "2026 brick, X flood zone, excellent condition"),
    ("FORTIFIED Gold", "fortified-gold", "2026 frame with FORTIFIED Gold roof system"),
    ("ICF Passive",    "icf-passive",    "2026 ICF, solar, passive-house envelope, all resilience upgrades"),
]
# The Label page anchors on the walkable Cooper-Young neighborhood in Memphis.
_PRESETS_DEFAULT_LAT, _PRESETS_DEFAULT_LON = 35.13, -89.99


@app.get("/badge")
@_times_upstreams("badge")
def badge(
    response: Response,
    caller: Caller = Depends(_caller),
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    preset: str | None = None,
    style: str = "full",
    theme: str = "auto",
    label_text: str | None = None,
):
    """The label as a standalone SVG, for embedding on somebody else's page.

    ``GET /badge?address=<addr>`` → ``image/svg+xml``. Renders inside a plain
    ``<img>``: no script, no CORS, no build step on the host page. See
    ``housing_label.badge`` for what it draws and why it draws two grades rather
    than one.

    Parameters beyond the location are ``style`` (full | compact), ``theme``
    (auto | light | dark, where auto follows the reader's own setting), and
    ``label_text`` to override the caption — a caller who has already formatted
    the address for their own page should not have it re-derived here.

    Scored through the same path as /label, so a badge and the label page can
    never disagree about a house.
    """
    _validate("preset", preset)
    if not address and (lat is None or lon is None):
        raise HTTPException(400, "Provide ?address= or both ?lat= and ?lon=")

    _meter(caller, response, 1)

    cache_key = ("badge", _key_addr(address), _key_coord(lat), _key_coord(lon), preset)
    payload = _result_cache.get(cache_key)
    if payload is None:
        try:
            cfg, r, lbl = build_label_parts(
                address=address, lat=lat, lon=lon, preset=preset, allow_network=True)
        except NonResidentialProperty as exc:
            raise HTTPException(422, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except Exception:  # noqa: BLE001 — don't leak internals; log server-side
            log.exception("badge scoring failed (address=%r lat=%r lon=%r)", address, lat, lon)
            raise HTTPException(502, "scoring failed")
        payload = label_payload(cfg, r, lbl, include_building=False)
        # Same rule as every other scoring path: a label built while NSI was
        # unreachable rests on generic defaults (or a dataset was dropped for being
        # too slow), and a badge is the worst place to pin that for six hours — it
        # is the copy a third party leaves up.
        _remember(cache_key, payload, bool(getattr(lbl.get("location"), "structure_unavailable", False)))

    try:
        svg = badge_svg.render_badge(payload, style=style, theme=theme,
                                     address=label_text or address)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    return RawResponse(
        content=svg,
        media_type="image/svg+xml",
        headers={
            # An SVG is a document a browser will run scripts in if it is opened
            # directly rather than through <img>. Nothing here emits caller input
            # unescaped (housing_label.badge._esc), and nosniff keeps a proxy from
            # re-deciding the type on top of that.
            "X-Content-Type-Options": "nosniff",
            **{k: v for k, v in response.headers.items()},
        })


@app.get("/label.svg")
def label_sheet(
    response: Response,
    caller: Caller = Depends(_caller),
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    preset: str | None = None,
    construction: str | None = None,
    year_built: int | None = None,
    foundation: str | None = None,
    condition: str | None = None,
    value: float | None = None,
    units: int | None = None,
    sqft: float | None = None,
    lot_acres: float | None = None,
    flood_zone: str | None = None,
    bldg_material: str | None = None,
    stories: int | None = None,
    owner_occupied: bool | None = None,
    upgrades: str | None = None,
    water_source: str | None = None,
    sewer: str | None = None,
    lot_context: str | None = None,
    allow_non_residential: bool = False,
    nonresidential: bool = False,
    theme: str = "light",
    download: bool = False,
    label_text: str | None = None,
    scored: str | None = None,
):
    """The whole label as a one-page printable SVG (``image/svg+xml``).

    Where ``/badge`` is the label small enough for somebody else's sidebar, this
    is the label big enough to print: every dimension, both headline grades, the
    running-cost line, and the disclaimer in full, laid out on a US Letter page.
    See ``housing_label.label_svg`` for what it draws and why it is drawn
    separately from the web card rather than screenshotted from it.

    It takes the **same house parameters as /label** and is scored through the
    same function, so a sheet cannot disagree with the label it was printed from
    — including the refinements a reader entered (a corrected year built, an
    upgrade, a unit count). Beyond those: ``theme`` (light | dark | auto,
    defaulting to light because paper has no dark mode), ``download=1`` to send
    it as an attachment rather than rendering it in the tab, ``label_text`` to
    caption it with an address the caller has already formatted, and ``scored``
    to stamp a date in the footer.
    """
    # Before the scoring pass, not after: /label.svg is metered like /label, and
    # a typo in a cosmetic parameter must not spend a caller's allowance to earn
    # its 400 (the API's own rule — an invalid request is never charged).
    try:
        sheet_svg.validate_theme(theme)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    payload = label(
        response=response, caller=caller, address=address, lat=lat, lon=lon,
        preset=preset, construction=construction, year_built=year_built,
        foundation=foundation, condition=condition, value=value, units=units,
        sqft=sqft, lot_acres=lot_acres, flood_zone=flood_zone,
        bldg_material=bldg_material, stories=stories, owner_occupied=owner_occupied,
        upgrades=upgrades, water_source=water_source, sewer=sewer,
        lot_context=lot_context, allow_non_residential=allow_non_residential,
        nonresidential=nonresidential,
    )
    # Both free-text parameters are caller input landing in a document a browser
    # will parse. The renderer escapes them and truncates what it draws, so the
    # sheet is already bounded whatever arrives — these caps bound the *work*
    # instead, so a caller cannot make the server normalize half a megabyte of
    # "address" to draw two lines of it. 200 is well past what the title can show.
    caption = (label_text or address or "")[:200] or None
    svg = sheet_svg.render_sheet(
        payload, address=caption, theme=theme,
        generated=(scored[:40] if scored else None))

    disposition = "attachment" if download else "inline"
    return RawResponse(
        content=svg,
        media_type="image/svg+xml",
        headers={
            # Same reasoning as /badge: an SVG opened directly is a document, not
            # an image, and nothing here emits caller input unescaped.
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition":
                f'{disposition}; filename="{sheet_svg.filename_for(caption)}"',
            **{k: v for k, v in response.headers.items()},
        })


@app.get("/usage")
def usage(caller: Caller = Depends(_caller)) -> dict:
    """What the calling key's plan allows, and what it has spent today.

    Answers the question a metered caller otherwise has to answer by watching
    response headers and guessing: what am I on, how much is left, when does it
    reset. Reports the *calling* key and only ever that one — there is no key
    parameter to point at somebody else's row, and the identity comes from the
    same dependency the scoring endpoints use.

    Anonymous callers get an honest answer too (the unmetered anonymous plan)
    rather than a 401, so a self-hosted instance can be probed the same way.

    Explicitly ``no-store`` (see _CACHE_CONTROL_BY_PATH): it is the one number
    here that changes on every request.
    """
    used = entitlements.ledger.used(caller.ident, anonymous=caller.anonymous)
    allowance = caller.plan.daily_scores
    return {
        "plan": caller.plan.name,
        "anonymous": caller.anonymous,
        "rate_limit": None if _RATE_LIMIT_OFF else RATE_LIMIT,
        "daily_scores": allowance or None,      # null = unmetered
        "used_today": used,
        "remaining_today": max(allowance - used, 0) if allowance else None,
        "day": entitlements.ledger.day,
        "resets": "00:00 UTC",
    }


@app.get("/preset-profiles")
def preset_profiles() -> dict:
    """The construction-profile roster — names, slugs, descriptions. No scoring.

    /presets answers "how do these five profiles score HERE", which costs five
    full scoring passes. A caller that only needs to *name* the profiles — the
    website's profile picker, which then asks for one of them by slug — was
    paying that price for a dropdown. This is the roster alone: a constant, no
    location, no upstream calls, cacheable for a day.

    Same order as /presets, from the same constant, so an index into one is an
    index into the other.
    """
    return {"profiles": [{"name": n, "preset": p, "description": d}
                         for n, p, d in _WEBSITE_PRESETS]}


@app.get("/presets")
@_times_upstreams("presets")
def presets(
    response: Response,
    caller: Caller = Depends(_caller),
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> dict:
    """Score the standard construction presets at one location in a single
    response — feeds the Label page without one /label call per preset.

    The location is resolved once (first preset) and reused for the rest, and
    the location-driven dimensions (health/socio/walkability) are fetched once
    and passed as overrides, so this is one geocode + one location fetch total
    regardless of preset count. No per-preset baseline is attached: the Baseline
    profile is in the set, so the frontend computes cost deltas client-side.
    """
    if not address:
        if lat is None and lon is None:
            lat, lon = _PRESETS_DEFAULT_LAT, _PRESETS_DEFAULT_LON   # Label-page default
        elif lat is None or lon is None:
            raise HTTPException(400, "Provide both ?lat= and ?lon= (or ?address=, or neither)")

    _meter(caller, response, len(_WEBSITE_PRESETS))

    cache_key = ("presets", _key_addr(address), _key_coord(lat), _key_coord(lon))
    cached = _result_cache.get(cache_key)
    if cached is not None:
        return cached

    out = []
    resolved = None
    loc_overrides = None
    for name, preset, desc in _WEBSITE_PRESETS:
        kwargs = {"preset": preset, "allow_network": True}
        if resolved is not None:
            kwargs["location"] = resolved
            kwargs["overrides"] = loc_overrides
        elif address:
            kwargs["address"] = address
        else:
            kwargs["lat"], kwargs["lon"] = lat, lon
        try:
            cfg, r, lbl = build_label_parts(**kwargs)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except Exception:  # noqa: BLE001 — don't leak internals; log server-side
            log.exception("preset scoring failed (preset=%r)", preset)
            raise HTTPException(502, "scoring failed")
        if resolved is None:                       # capture location + its dims once
            resolved = lbl.get("location")
            main = {d["key"]: d.get("score") for d in lbl.get("dimensions", [])}
            loc_overrides = {k: main.get(k) for k in ("health", "socioeconomic", "walkability")}
        entry = label_payload(cfg, r, lbl, include_building=False)
        entry["name"] = name
        entry["preset"] = preset
        entry["description"] = desc
        out.append(entry)
    result = {"location": out[0].get("location") if out else None, "presets": out}
    # On the wrapper, not on each profile: one request, one location, one set of
    # datasets — five copies of the same sentence would only invite a reader to
    # wonder which profile it was about. Same field name as /label so the page
    # reads it the same way.
    dropped = _dropped_datasets()
    if dropped:
        result["slow_upstreams"] = dropped
    # Same rule as /label: a grid scored while NSI was unreachable is built on
    # generic defaults — as is one missing a dataset that was too slow to wait for
    # — and caching it would pin that degraded answer to this location for the
    # whole TTL.
    _remember(cache_key, result, bool(getattr(resolved, "structure_unavailable", False)))
    return result


# Cap how many density scenarios one request can fan out into (each is a full
# scoring pass): the website only ever asks for 1–4.
_DENSITY_MAX_SCENARIOS = 6


@app.get("/density")
@_times_upstreams("density")
def density(
    response: Response,
    caller: Caller = Depends(_caller),
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    preset: str | None = None,
    construction: str | None = None,
    year_built: int | None = None,
    foundation: str | None = None,
    condition: str | None = None,
    value: float | None = None,
    per_unit_value: float | None = None,
    sqft: float | None = None,
    lot_acres: float | None = None,
    flood_zone: str | None = None,
    units: str | None = None,
    bldg_material: str | None = None,
    stories: int | None = None,
    upgrades: str | None = None,
    water_source: str | None = None,
    sewer: str | None = None,
    lot_context: str | None = None,
) -> dict:
    """Compare this parcel at several densities (fixed lot, vary dwelling units).

    Same inputs as ``/label`` (minus a single ``units``), plus:
      • ``units``          comma-separated unit counts to compare (default 1,2,3,4)
      • ``per_unit_value`` hold this per-unit value constant across scenarios
                           (else an explicit ``value`` is used as the per-unit
                           value, else the county median is auto-filled).
    """
    bldg_material, upgrade_list = _validate_request(
        address=address, lat=lat, lon=lon, preset=preset, construction=construction,
        foundation=foundation, condition=condition, flood_zone=flood_zone,
        bldg_material=bldg_material, stories=stories, upgrades=upgrades,
        water_source=water_source, sewer=sewer, lot_context=lot_context,
        year_built=year_built)

    unit_counts = None
    if units:
        try:
            unit_counts = [int(x) for x in units.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(400, "units must be comma-separated integers, e.g. 1,2,4")
        unit_counts = sorted({n for n in unit_counts if n >= 1})
        if not unit_counts:
            raise HTTPException(400, "units must contain at least one positive integer")
        if len(unit_counts) > _DENSITY_MAX_SCENARIOS:
            raise HTTPException(400, f"at most {_DENSITY_MAX_SCENARIOS} unit counts "
                                     "may be compared at once")

    # One pass per scenario, and the default read from the shared constant so the
    # charge can't drift from what actually gets scored.
    _meter(caller, response, len(unit_counts or DENSITY_UNIT_COUNTS))

    cache_key = ("density", _key_addr(address), _key_coord(lat), _key_coord(lon),
                 preset, construction, year_built,
                 foundation, condition, value, per_unit_value, sqft, lot_acres,
                 flood_zone, bldg_material, stories, tuple(upgrade_list),   # sorted + unique
                 water_source, sewer, lot_context,
                 tuple(unit_counts) if unit_counts is not None else None)
    cached = _result_cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        result = density_comparison(
            address=address, lat=lat, lon=lon, preset=preset, flood_zone=flood_zone,
            upgrades=upgrade_list, allow_network=True, unit_counts=unit_counts,
            per_unit_value=per_unit_value,
            year_built=year_built, construction=construction, foundation=foundation,
            condition=condition, value=value, sqft=sqft, lot_acres=lot_acres,
            bldg_material=bldg_material, stories=stories,
            water_source=water_source, sewer=sewer, lot_context=lot_context,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:  # noqa: BLE001 — don't leak internals; log server-side
        log.exception("density failed (address=%r lat=%r lon=%r)", address, lat, lon)
        raise HTTPException(502, "density comparison failed")
    # Same field as /label and /presets: every view the reader can switch to says
    # for itself which datasets its own scoring pass gave up on.
    dropped = _dropped_datasets()
    if dropped:
        result["slow_upstreams"] = dropped
    # Same rule as /label and /presets: don't pin a sweep built on generic
    # defaults (NSI unreachable, or a dataset dropped for slowness) onto this
    # parcel for the whole TTL.
    _remember(cache_key, result, bool(result.get("structure_unavailable")))
    return result


# Re-exported, not redefined: the cap lives with timeline_comparison() so every
# caller (HTTP, CLI, library) is bound by the same number. The check below is a
# courtesy — it turns the shared helper's ValueError into a 400 before any work
# starts — but the helper enforces it regardless of who calls.
_TIMELINE_MAX_POINTS = TIMELINE_MAX_POINTS


@app.get("/timeline")
@_times_upstreams("timeline")
def timeline(
    response: Response,
    caller: Caller = Depends(_caller),
    address: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    years: str | None = None,
    preset: str | None = None,
    construction: str | None = None,
    year_built: int | None = None,
    foundation: str | None = None,
    condition: str | None = None,
    value: float | None = None,
    sqft: float | None = None,
    lot_acres: float | None = None,
    flood_zone: str | None = None,
    units: int | None = None,
    bldg_material: str | None = None,
    stories: int | None = None,
    upgrades: str | None = None,
    water_source: str | None = None,
    sewer: str | None = None,
    lot_context: str | None = None,
) -> dict:
    """How this address's label moves through time (fixed address, vary time).

    Same inputs as ``/label``, plus:
      • ``years``  comma-separated as-of years for the building-aging sweep
                   (default: a quarter-century back, now, and fifteen years on)

    Returns the per-dimension ``series``, a sentence for every dimension that has
    none (``point_in_time``), and the Building-axis ``as_of`` sweep. Every point is
    scored on today's breakpoints — see ``housing_label.data.vintages``.
    """
    bldg_material, upgrade_list = _validate_request(
        address=address, lat=lat, lon=lon, preset=preset, construction=construction,
        foundation=foundation, condition=condition, flood_zone=flood_zone,
        bldg_material=bldg_material, stories=stories, upgrades=upgrades,
        water_source=water_source, sewer=sewer, lot_context=lot_context,
        year_built=year_built)

    year_list = None
    if years:
        try:
            year_list = [int(x) for x in years.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(400, "years must be comma-separated whole years, "
                                     "e.g. 2000,2026,2040")
        year_list = sorted(set(year_list))
        if not year_list:
            raise HTTPException(400, "years must contain at least one year")
        if len(year_list) > _TIMELINE_MAX_POINTS:
            raise HTTPException(400, f"at most {_TIMELINE_MAX_POINTS} years may be "
                                     "compared at once")

    # One pass per point on the sweep; the default window comes from the same
    # helper timeline_comparison() uses, so it moves with the dataset vintage.
    _meter(caller, response, len(year_list or default_timeline_years()))

    cache_key = ("timeline", _key_addr(address), _key_coord(lat), _key_coord(lon),
                 preset, construction, year_built, foundation, condition, value,
                 sqft, lot_acres, flood_zone, units, bldg_material, stories,
                 tuple(upgrade_list), water_source, sewer, lot_context,
                 tuple(year_list) if year_list is not None else None)
    cached = _result_cache.get(cache_key)
    if cached is not None:
        return cached

    fields = {k: v for k, v in (
        ("year_built", year_built), ("construction", construction),
        ("foundation", foundation), ("condition", condition), ("value", value),
        ("sqft", sqft), ("lot_acres", lot_acres), ("units", units),
        ("bldg_material", bldg_material), ("stories", stories),
        ("water_source", water_source), ("sewer", sewer),
        ("lot_context", lot_context),
    ) if v is not None}

    try:
        result = timeline_comparison(
            address=address, lat=lat, lon=lon, preset=preset, flood_zone=flood_zone,
            upgrades=upgrade_list, allow_network=True, years=year_list, **fields)
    except NonResidentialProperty as exc:
        raise HTTPException(422, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:  # noqa: BLE001 — don't leak internals; log server-side
        log.exception("timeline failed (address=%r lat=%r lon=%r)", address, lat, lon)
        raise HTTPException(502, "timeline failed")
    # Same field as /label and /presets: every view the reader can switch to says
    # for itself which datasets its own scoring pass gave up on.
    dropped = _dropped_datasets()
    if dropped:
        result["slow_upstreams"] = dropped
    # Same rule as /label and /density: don't pin a sweep built on generic defaults
    # (NSI unreachable, or a dataset dropped for slowness) onto this parcel for the
    # whole TTL.
    _remember(cache_key, result, bool(result.get("structure_unavailable")))
    return result


def serve() -> None:
    """Console entry point: run the API with uvicorn (PORT env var, default 8000)."""
    import uvicorn
    # Configure logging HERE and nowhere else: the library modules deliberately
    # never touch the root logger (they're imported by other applications), and
    # uvicorn only configures its own `uvicorn.*` loggers — so without this our
    # own INFO lines, including how long the warm-up took, are dropped on the
    # floor and never reach the deploy log. This function is the application
    # boundary Render actually runs (`startCommand: housing-api`), so it is the
    # right place to decide that.
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(levelname)s:     %(name)s - %(message)s",   # matches uvicorn's shape
    )
    uvicorn.run("housing_label.api:app", host="0.0.0.0",
                port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    serve()
