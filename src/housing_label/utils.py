"""utils.py — shared helpers for the Housing Nutrition Label pipeline.

Canonical home for small utilities reused across pipeline stages:

* ``http_get`` / ``http_post`` — resilient JSON requests against the ArcGIS /
  FEMA REST endpoints (retries, timeout, browser User-Agent, error checking).
* ``haversine_miles`` — great-circle distance between two lat/lon points.
* ``webmercator_to_wgs84`` — EPSG:3857 → WGS84 lon/lat conversion.

The enrich/simulate modules that need great-circle distance import
``haversine_miles`` from here rather than re-implementing it. (The HTTP
helpers remain available for callers that want the shared retry/error
handling; some pipeline scripts still keep their own inline copies.)
"""

from __future__ import annotations

import contextlib
import logging
import math
import re
import threading
import time
import urllib.parse
from http import cookiejar

try:  # requests is only needed for the HTTP helpers
    import requests
except ImportError:  # pragma: no cover - geometry helpers still work without it
    requests = None  # type: ignore[assignment]

from . import config

log = logging.getLogger(__name__)


def isna(v) -> bool:
    """True for a missing scalar: ``None`` or a NaN float.

    The scalar half of ``pandas.isna``, which the parcel-row models used to reach
    for. The rows they read are plain dicts of Python/numpy scalars built by
    ``simulate.dimensions.build_parcel_row`` (or supplied by a caller), so the
    container half was never needed — and importing pandas for it cost more than
    the whole rest of a scoring pass. ``pd.NaT`` / ``pd.NA`` are NOT handled: no
    datetime or masked-integer value reaches these paths.
    """
    return v is None or v != v


# ── Which upstream was slow ──────────────────────────────────────────────────────
# A label is a dozen live fetches against federal services, and when one of them
# starts answering in minutes the only visible symptom is a spinner: the request
# is slow, and nothing anywhere says which of the twelve is to blame. Guessing
# from the outside is not possible — the upstreams are reachable from everywhere
# except, apparently, the box that matters.
#
# So each call records what it cost, on a thread-local because the API serves
# requests on a threadpool and two visitors' timings must not braid together.
# ``drain()`` hands the list to whoever finishes the request (see the API's
# scoring endpoints), which logs one line naming the worst offender. Nothing here
# fails a request: a timing that cannot be recorded is not worth an exception.
# Recording is OPT-IN, per request, and that is not a detail. The seam below is
# installed process-wide, so it sees the geocoder calls behind /suggest as well
# as the dataset calls behind a label — and nothing drains a /suggest. Recording
# unconditionally would grow a list on every reused worker thread for as long as
# the process lived, which on this deployment is the slow RSS climb into an OOM
# that render.yaml already has a paragraph about. A thread records only between
# begin() and drain(); the rest of the time the seam costs a getattr.
_timings = threading.local()

# Belt to those braces: a scoring request makes twenty-odd calls, so a list past
# this is a bug somewhere else, and must not be allowed to become a leak here.
_MAX_RECORDED = 200


@contextlib.contextmanager
def timed(name: str):
    """Record how long one upstream call took, under ``name`` (its service).

    Outside a ``begin()``/``drain()`` window this only times: nobody is
    listening, so nothing is kept.
    """
    start = time.monotonic()
    try:
        yield
    finally:
        calls = getattr(_timings, "calls", None)
        if calls is not None and len(calls) < _MAX_RECORDED:
            calls.append((name, time.monotonic() - start))


def begin(budget: float | None = None, per_host: float | None = None) -> None:
    """Start recording on this thread, discarding anything a request that raised
    before it could report may have left behind.

    ``budget`` (seconds from now) and ``per_host`` (seconds any one service may
    spend) turn the window into a spending limit as well as a record — see the
    section below. Both default to off, which is what the CLI and batch jobs
    want: there, a slow upstream is worth waiting out.
    """
    _timings.calls = []
    _timings.inflight = {}
    _timings.busy = {}
    _timings.deadline = None if not budget else time.monotonic() + float(budget)
    _timings.host_budget = float(per_host) if per_host else None
    _timings.starved = []
    _timings.failed = set()
    _timings.last = None
    _timings.depth = 0


# ── What one slow dataset is allowed to cost ────────────────────────────────────
# Recording which upstream was slow told the operator what happened. It did not
# help the reader, who still watched a spinner until the page's own deadline gave
# up and threw the whole label away — including the eight dimensions that had
# already answered — because one dataset was having a bad afternoon.
#
# So the window doubles as a spending limit. Two limits, because they answer
# different questions:
#
#   per_host  what ONE service may spend on this label. This is the one that does
#             the work: it is aimed squarely at the dataset that is slow, and it
#             leaves every other dataset its full speed. Once a host has spent it,
#             the next call to that host is refused where it stands, its module
#             raises its own "unavailable" the way it would for an outage, and its
#             dimension comes back N/A with a note instead of pinning the request.
#   budget    what the whole request may spend before it must have an answer. The
#             backstop for the case per_host cannot see: not one dataset in
#             trouble but six, each individually inside its share.
#
# A refusal is a ``requests`` timeout, because that is what it is — this dataset
# did not answer in the time it had — and because every fetcher in the tree
# already handles one. Nothing new has to be taught to degrade gracefully; the
# paths that turn an outage into a note were all written years before this.
_MIN_CALL = 1.0     # a call given less than this cannot succeed; refuse it instead

# Refusals are raised as a requests timeout so existing handlers catch them
# unchanged; TimeoutError only for a source tree without requests, where nothing
# can be refused anyway because nothing can be sent.
_TimeoutBase = requests.exceptions.Timeout if requests is not None else TimeoutError


class UpstreamTooSlow(_TimeoutBase):  # type: ignore[misc,valid-type]
    """This upstream has used the time this request could give it."""


def remaining(host: str) -> tuple[float | None, float | None]:
    """Seconds left in (the request's budget, this host's share). None = unlimited."""
    calls = getattr(_timings, "calls", None)
    if calls is None:
        return (None, None)
    deadline = getattr(_timings, "deadline", None)
    share = getattr(_timings, "host_budget", None)
    total_left = None if deadline is None else deadline - time.monotonic()
    host_left = None
    if share is not None:
        host_left = share - _busy_span(host)
    return (total_left, host_left)


# Calls to a host that are still running, by start time — shared through the
# window like ``calls``, because a label now asks one host from several threads at
# once (a county assessor's layers). A host is charged the wall clock it kept us
# waiting, counting overlapping calls once: a call joining ten seconds into a
# sibling's twelve gets only what is left, and three calls that hang together for
# three seconds cost three, not nine, which would leave nothing for their retries.
_inflight_lock = threading.Lock()


def _busy_span(host: str) -> float:
    """Seconds this request has had at least one call to ``host`` running."""
    with _inflight_lock:
        starts = (getattr(_timings, "inflight", None) or {}).get(host)
        done = (getattr(_timings, "busy", None) or {}).get(host, 0.0)
        return done + (time.monotonic() - min(starts) if starts else 0.0)


@contextlib.contextmanager
def _running(host: str):
    """Mark a call to ``host`` as in flight for the life of the block."""
    inflight, busy = getattr(_timings, "inflight", None), getattr(_timings, "busy", None)
    if inflight is None:
        yield
        return
    start = time.monotonic()
    with _inflight_lock:
        inflight.setdefault(host, []).append(start)
    try:
        yield
    finally:
        with _inflight_lock:
            starts = inflight[host]
            starts.remove(start)
            # Bill only up to the earliest sibling still running; it bills the rest.
            until = min(starts, default=time.monotonic())
            busy[host] = busy.get(host, 0.0) + max(0.0, until - start)


def allowance(host: str) -> float | None:
    """How long the next call to ``host`` may take; None when unbudgeted.

    Zero or less means: do not make the call at all.
    """
    left = [x for x in remaining(host) if x is not None]
    return min(left) if left else None


def _capped(timeout, allow: float):
    """``timeout`` (a number, a (connect, read) pair, or None) held under ``allow``."""
    if timeout is None:
        return allow
    if isinstance(timeout, (tuple, list)):
        return tuple(allow if t is None else min(float(t), allow) for t in timeout)
    try:
        return min(float(timeout), allow)
    except (TypeError, ValueError):   # something exotic; the budget still applies
        return allow


# The dropped-host list is shared by every thread working for one label (see
# fan_out), and "not already listed, then append" is two steps: three
# workers refused at once could each find the host absent and each add it, naming
# one dataset three times in the payload. The lock makes the check and the append
# one step.
_starved_lock = threading.Lock()


def _note_starved(host: str) -> None:
    """Note that ``host`` was refused, for the caller that reports the label."""
    seen = getattr(_timings, "starved", None)
    if seen is None:
        return
    with _starved_lock:
        if host not in seen and len(seen) < _MAX_RECORDED:
            seen.append(host)


def note_dropped(host: str) -> None:
    """Record ``host`` as a dataset this request went without, for a reason of its
    own rather than this module's budget: a caller that enforces its own deadline
    (the county assessor adapters do) and fails open. Same consequences as a
    refusal here — named in the payload, and the label is not cached. A no-op
    outside a request window, so the CLI and batch jobs are unaffected."""
    _note_starved(host)


def starved() -> list[str]:
    """Hosts this request refused to wait for, in the order they ran out.

    Read *inside* the window (``drain()`` closes it): the API asks after scoring,
    so the payload can say which dataset is missing and why, and so a label
    degraded by a slow upstream is not cached onto the coordinate.
    """
    return list(getattr(_timings, "starved", None) or ())


# ── A service that is down, rather than slow ────────────────────────────────────
# A budget bounds what a struggling service costs ONE label. It does nothing about
# the next one: when PVGIS closed for two weeks over a holiday and NSI answered 404
# to everything, every label re-learned both facts for itself, retries, pauses and
# all, several times over (warm-up, scoring pass, baseline pass). Most of a 20 s
# score was spent asking two services that had already said no.
#
# So a fetcher that runs out of attempts says so (``gave_up``), and:
#   * the rest of THIS label does not ask that service again;
#   * after two give-ups with no good answer between them, no label does for
#     _DOWN_FOR seconds. Two, because one can be about a single odd coordinate.
# After that one call is let through, briefly, to see if it is back. A refusal is
# the timeout every fetcher already survives, so the dimension falls back exactly
# as it does for any outage. Only inside a request window: the CLI and batch jobs
# keep asking.
_DOWN_AFTER = 2
_DOWN_FOR = 60.0
_PROBE_TIMEOUT = 3.0
_down: dict[str, list] = {}      # host -> [give-ups in a row, refuse until (monotonic)]
_down_lock = threading.Lock()


class UpstreamDown(UpstreamTooSlow):
    """This upstream has just failed; it is not being asked again yet."""


def gave_up(url: str, exc: BaseException | None = None) -> None:
    """A fetcher spent its last attempt on ``url``'s host. No-op outside a window."""
    failed = getattr(_timings, "failed", None)
    if failed is None:
        return
    host = host_of(url)
    failed.add(host)
    if isinstance(exc, UpstreamTooSlow):
        return                   # we refused the call; that says nothing new about it
    with _down_lock:
        state = _down.setdefault(host, [0, 0.0])
        state[0] += 1
        if state[0] >= _DOWN_AFTER:
            state[1] = time.monotonic() + _DOWN_FOR


def went_without() -> bool:
    """Whether any service failed this request outright (read inside the window)."""
    return bool(getattr(_timings, "failed", None))


def _refuse_if_down(host: str) -> bool:
    """Raise if ``host`` is known to be down; True if this call is the probe."""
    if host in (getattr(_timings, "failed", None) or ()):
        raise UpstreamDown(f"{host} already failed for this label")
    with _down_lock:
        state = _down.get(host)
        if state is None or state[0] < _DOWN_AFTER:
            return False
        now = time.monotonic()
        if now < state[1]:
            raise UpstreamDown(f"{host} is down; not asking it again yet")
        state[1] = now + _DOWN_FOR       # one caller looks; the rest keep going without
        return True


def _check_answer(host: str, response) -> None:
    """Clear ``host`` on a good answer; fail one that is a web page from elsewhere.

    PVGIS announces downtime by redirecting its API to a "temporarily unavailable"
    page that answers 200, which a retry cannot improve on.
    """
    if getattr(response, "status_code", 500) >= 400:
        return
    kind = str((getattr(response, "headers", None) or {}).get("content-type", ""))
    if "text/html" in kind and host_of(getattr(response, "url", "") or "") != host:
        # Counted here, not by the fetcher: its retry is refused, so the last error
        # it reports is our own refusal, which gave_up rightly does not count.
        gave_up(f"https://{host}/")
        raise requests.exceptions.ConnectionError(
            f"{host} redirected to a web page instead of answering")
    with _down_lock:
        _down.pop(host, None)


# A pause between attempts is for the service's sake, and two seconds of it is most
# of a label. With a reader waiting, a blip gets one quick second try.
_READER_WAIT = 0.3


def retry_wait(attempt: int, backoff: float | None = None) -> None:
    """Sleep before retrying an upstream — never past what this request has left.

    The fetchers all back off exponentially between attempts, which is right when
    the upstream is merely flaky and wrong when its budget is already spent: the
    retry will be refused the moment it is made, so the sleep buys nothing and
    spends seconds the *other* datasets still need. Outside a budgeted window
    (the CLI, batch jobs) this is exactly the sleep it replaced.
    """
    wait = float(config.BACKOFF if backoff is None else backoff) ** attempt
    last = getattr(_timings, "last", None) or ""
    if last in (getattr(_timings, "failed", None) or ()):
        return              # the next attempt will be refused where it stands
    allow = allowance(last)
    if allow is not None:
        wait = min(wait, _READER_WAIT)
        if allow <= _MIN_CALL:
            return          # the next attempt is already doomed; don't pay to reach it
        wait = min(wait, max(0.0, allow - _MIN_CALL))
    if wait > 0:
        time.sleep(wait)


def install_timing() -> None:
    """Time every outbound HTTP call, once, at one seam.

    The alternative was a ``with timed(...)`` around fourteen ``requests.get``
    calls in eleven modules — every one of which would have to be found again by
    the next person who adds a dataset, and silently missed if they didn't. All
    fourteen already funnel through ``Session.send``, so that is where the clock
    goes: complete by construction, and future call sites are covered the day
    they are written.

    Wrapping a library seam is what an APM agent does to a process, and it is
    only defensible when it is loud about it — hence a named wrapper, an
    idempotence flag, and an installer the *application* calls rather than an
    import side effect. The library, the CLI, and batch jobs are untouched unless
    they ask for this.
    """
    if requests is None or getattr(requests.sessions.Session.send, "_hnl_timed", False):
        return
    original = requests.sessions.Session.send

    def send_timed(self, request, **kwargs):
        # Nobody recording: one getattr and out. Every non-scoring request in the
        # process comes through here — /suggest, /place, the geocoder proxies —
        # and none of them has anyone to report to, so none of them should pay
        # for a URL parse and a context manager. (The claim above that the seam
        # "costs a getattr" is only true because of this line.)
        if getattr(_timings, "calls", None) is None:
            return original(self, request, **kwargs)
        # A redirect is resolved by calling Session.send again from inside the send
        # we are already timing. That hop is not a second call — it is the rest of
        # one question asked of one service — so it is neither timed again (a
        # single 10.8s USGS request used to read as "earthquake.usgs.gov 10.8s,
        # earthquake.usgs.gov 10.1s" in the log, two slow calls where there was
        # one) nor charged again, which would have a redirecting host spend its
        # share at twice the speed of the clock for no reason but redirecting. The
        # hop is still bounded: requests passes the outer call's timeout down, and
        # that one has already been capped to what the budget allows.
        if getattr(_timings, "depth", 0):
            return original(self, request, **kwargs)
        host = host_of(getattr(request, "url", "") or "")
        _timings.last = host        # which host retry_wait is about to wait for
        probing = _refuse_if_down(host)
        allow = allowance(host)
        if probing:
            allow = _PROBE_TIMEOUT if allow is None else min(allow, _PROBE_TIMEOUT)
        if allow is not None:
            if allow < _MIN_CALL:
                # Refused, not attempted: the caller sees a timeout it already
                # knows how to survive, and pays nothing for it.
                _note_starved(host)
                total_left, host_left = remaining(host)
                if host_left is not None and (total_left is None or host_left <= total_left):
                    raise UpstreamTooSlow(
                        f"{host} is too slow to fit in this label: it has used the "
                        f"{_timings.host_budget:.0f}s it gets")
                raise UpstreamTooSlow(
                    f"no time left for {host}: this label's upstream budget is spent")
            # One call can't outlive the budget either — a 12s read timeout with
            # 4s left in the window would blow through it on its own. Nor may it
            # take more than half the host's share, or a first attempt that hangs
            # leaves no time for the retry.
            share = getattr(_timings, "host_budget", None)
            if share is not None:
                allow = min(allow, max(share / 2, _MIN_CALL))
            kwargs["timeout"] = _capped(kwargs.get("timeout"), allow)
        _timings.depth = 1
        try:
            with _running(host), timed(host):
                response = original(self, request, **kwargs)
            _check_answer(host, response)
            return response
        finally:
            _timings.depth = 0

    send_timed._hnl_timed = True
    requests.sessions.Session.send = send_timed


def host_of(url: str) -> str:
    """The host out of a URL, for naming a timing. Never raises on an odd URL.

    ``urlsplit().hostname`` rather than splitting on slashes, because the
    authority may carry userinfo — a ``name:secret@`` prefix — and this string is
    written to a log. None of our URLs do today; a log that would print a
    credential if one ever did is not a thing to leave lying around. (Spelled out
    in prose rather than as a URL literal: the literal form trips credential
    scanners, and gets masked in code review, which hides the very point.)
    """
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
        if host and _SHARED_HOST_RE.match(host):
            # ArcGIS Online serves every subscriber's layers from a handful of
            # shared hosts, so the host alone does not name a dataset: one shard
            # carries Esri's USA Structures footprints and three counties' parcel
            # layers. The first path segment is the publishing organization's id,
            # and host plus organization is one publisher's data — the unit a
            # reader is told is missing and the unit that gets its own time budget.
            org = parts.path.strip("/").split("/", 1)[0]
            return f"{host}/{org}" if org else host
        if host == "github.com" and "/releases/download/" in parts.path:
            # Our packed files: each release is its own dataset.
            return f"{host}/{parts.path.split('/releases/download/')[1].split('/')[0]}"
        return host or url or "unknown"
    except Exception:  # noqa: BLE001
        return url or "unknown"


_SHARED_HOST_RE = re.compile(r"^services\d*\.arcgis\.com$")


# The public datasets behind a label, by the host that serves each one. A host is
# the right key because each of these services is one dataset here (our own packed files
# on github.com are told apart by release, see ``host_of``): asking chronicdata.cdc.gov a
# second one would be a second dataset with its own row. The names are what a
# reader is told when one of them is missing from their label, so they are the
# publisher's name for the data, not ours — "CDC PLACES", not "health".
DATASET_NAMES = {
    "github.com/nsi-2026": "the USACE National Structure Inventory (2026 release)",
    "github.com/flood-2027-01": "the FEMA National Flood Hazard Layer (January 2027 copy)",
    "earthquake.usgs.gov": "the USGS seismic hazard service",
    "chronicdata.cdc.gov": "CDC PLACES",
    "geocoding.geo.census.gov": "the Census geocoder",
    "api.census.gov": "the Census ACS API",
    "re.jrc.ec.europa.eu": "the PVGIS solar-yield service",
    # ArcGIS Online's shared hosts are keyed by host AND publishing organization
    # (see ``host_of``): one shard serves several unrelated publishers.
    "services2.arcgis.com/FiaPA4ga0iQKduv3": "the USA Structures building footprints",
    # County assessor adapters (enrich/assessor), keyed on what each one queries.
    "gis.cookcountyil.gov": "the Cook County Assessor records",
    "datacatalog.cookcountyil.gov": "the Cook County Assessor records",
    "maps2.dcgis.dc.gov": "the DC Office of Tax and Revenue records",
    "services9.arcgis.com/Gh9awoU677aKree0": "the Florida statewide parcel records",
    "services3.arcgis.com/3FL1kr7L4LvwA2Kb": "the Connecticut statewide parcel records",
    "public.gis.lacounty.gov": "the Los Angeles County Assessor records",
    "services5.arcgis.com/GfwWNkhOj9bNBqoJ": "the NYC City Planning MapPLUTO tax lots",
    "phl.carto.com": "the Philadelphia Office of Property Assessment records",
    "services.nconemap.gov": "the NC OneMap statewide parcel records",
    "mdgeodata.md.gov": "the Maryland SDAT assessment records",
    "nysgeohub.ny.gov": "the New York State tax parcel records",
    "services1.arcgis.com/hGdibHYSPO59RG1h": "the Massachusetts statewide parcel records",
    "services1.arcgis.com/99lidPhWCzftIe9K": "the Utah county parcel records (UGRC)",
    # The top-ten-states adapters (2026-10).
    "services1.arcgis.com/AQDHTHDrZzfsFsB5": "the Fulton County, GA tax parcel records",
    "gis.claytoncountyga.gov": "the Clayton County, GA tax assessor records",
    "pub.sagis.org": "the Chatham County, GA (SAGIS) parcel records",
    "services2.arcgis.com/StQaZGYzUARPnrpL": "the Forsyth County, GA parcel records",
    "gismap.augustaga.gov": "the Augusta-Richmond County, GA parcel records",
    "gis.semcog.org": "the SEMCOG building inventory (Southeast Michigan)",
    "gis.franklincountyohio.gov": "the Franklin County, OH Auditor parcel records",
    "gis.cuyahogacounty.gov": "the Cuyahoga County, OH Fiscal Office parcel records",
    "services3.arcgis.com/3Ukh5HzAdI6WZ3KP": "the Summit County, OH Fiscal Office parcel records",
    "gis.mcohio.org": "the Montgomery County, OH Auditor parcel records",
    "services2.arcgis.com/ziXVKVy3BiopMCCU": "the Delaware County, OH Auditor parcel records",
    "maps.butlercountyauditor.org": "the Butler County, OH Auditor parcel records",
    "services1.arcgis.com/vGBb7WYV10mOJRNM": "the Lorain County, OH Auditor parcel records",
    "maps.columbus.gov": "the City of Columbus parcel records (Fairfield and Licking counties, OH)",
    "gisdata.alleghenycounty.us": "the Allegheny County, PA parcel map",
    "data.wprdc.org": "the Allegheny County, PA assessment records (WPRDC)",
    "services1.arcgis.com/kOChldNuKsox8qZD": "the Montgomery County, PA parcel records",
    "arcweb1.ycpc.org": "the York County, PA parcel records",
    "gis.northamptoncounty.org": "the Northampton County, PA assessment records",
    "services1.arcgis.com/1Cfo0re3un0w6a30": "the Cumberland County, PA parcel records",
    "gis.cccounty.us": "the Contra Costa County, CA Assessor parcels",
    "services2.arcgis.com/GQhSReJEO6f7tsvy": "the San Joaquin County, CA Assessor parcels",
    "services2.arcgis.com/tcv2cMrq63AgvbHF": "the Santa Clara County, CA parcel records",
    "services2.arcgis.com/SCn6czzcqKAFwdGU": "the Solano County, CA Assessor parcels",
    "services.arcgis.com/KkJhFbLnXVqahKz2": "the Santa Barbara County, CA Assessor parcels",
    "map11.incog.org": "the Tulsa County, OK Assessor parcels",
    "maps.lakecountyil.gov": "the Lake County, IL tax parcels",
    "services7.arcgis.com/JMIoqakAkedEx0oU": "the Doña Ana County, NM Assessor parcels",
    "gis.countyofriverside.us": "the Riverside County, CA Assessor records",
    "data.sf.gov": "the San Francisco Assessor-Recorder secured roll (DataSF)",
    "services2.arcgis.com/XVOqAjTOJ5P6ngMu": "the NJOGIS Parcels and MOD-IV Composite of New Jersey",
    "jcgis.jacksongov.org": "the Jackson County, MO Assessment Department parcel records",
    "arcgis.metc.state.mn.us": "the Metropolitan Council (MetroGIS) regional parcel service",
    "services2.arcgis.com/McQ0OlIABe29rJJy": "the Oregon Metro RLIS taxlot records (Portland metro)",
    "services1.arcgis.com/zdB7qR0BtYrg0Xpl": "the City and County of Denver assessment parcels",
    "gisportal.jeffco.us": "the Jefferson County, CO Assessor parcel records",
    "services3.arcgis.com/4PNQOtAivErR7nbT": "the Adams County, CO Assessor parcel records",
    "services.arcgis.com/seTexOicoRXDvRsJ": "the Douglas County, CO Assessor parcel records",
    "maps.bouldercounty.org": "the Boulder County, CO Assessor parcel records",
    "services3.arcgis.com/TsynfzBSE6sXfoLq": "the Chesterfield County, VA real estate assessment records",
    "services1.arcgis.com/k3vhq11XkBNeeOfM": "the City of Richmond, VA Assessor of Real Estate records",
    "maps.evansvillegis.com": "the Vanderburgh County, IN Assessor parcel data",
    # Held for coverage (city-only sources); named so enabling them is one line.
    "milwaukeemaps.milwaukee.gov": "the City of Milwaukee Assessor's Master Property file",
    "maps.cityofmadison.com": "the City of Madison Assessor's parcel records",
    "geohwp.houstontx.gov": "the City of Houston copy of the Harris and Montgomery "
                            "County, TX appraisal rolls",
    "gisweb.fbcad.org": "the Fort Bend Central Appraisal District roll",
    "maps.dcad.org": "the Dallas Central Appraisal District roll",
    "tad.newedgeservices.com": "the Tarrant Appraisal District roll",
    "maps.bexar.org": "the Bexar County, TX appraisal roll",
    "taxmaps.traviscountytx.gov": "the Travis County, TX appraisal roll",
    "gismaps.cityofallen.org": "the City of Allen copy of the Collin County, TX appraisal roll",
    "gis.dentoncounty.gov": "the Denton County, TX appraisal roll",
    "gis.elpasotexas.gov": "the City of El Paso copy of the El Paso County, TX appraisal roll",
    "data.wcad.org": "the Williamson Central Appraisal District open data",
    "cobgis.brownsvilletx.gov": "the City of Brownsville copy of the Cameron County, TX appraisal roll",
}


def dataset_name(host: str) -> str:
    """The publisher's name for the dataset ``host`` serves, else the host.

    Falling back to the host is deliberate: a new upstream that nobody added here
    still gets named in the label rather than described as "a dataset", and the
    bare hostname is a good enough name to search for.
    """
    return DATASET_NAMES.get(host, host)


def drain() -> list[tuple[str, float]]:
    """Take this thread's recorded timings, slowest first, and stop recording.

    Closing the window also lifts the spending limits, so the next thing this
    (reused) thread does is not charged against a request that has already
    finished — and cannot be refused by a deadline that has already passed.
    """
    calls = getattr(_timings, "calls", None) or []
    _timings.calls = None
    _timings.deadline = None
    _timings.host_budget = None
    _timings.starved = None
    _timings.failed = None
    _timings.inflight = None
    _timings.busy = None
    _timings.last = None
    _timings.depth = 0
    return sorted(calls, key=lambda c: -c[1])


# ── Asking the independent upstreams at the same time ───────────────────────────
# A label used to ask its datasets one after another: geocode, then the assessor,
# then NSI, then the footprint, then the flood zone, USGS
# and PVGIS. Each answers in a fraction of a second to a couple of seconds, and
# none of them needs another's answer — once the point is known, every one of them
# is a question about that point. Asked in a row they cost the SUM, five to nine
# seconds cold, and a single slow one (USGS at 11.6 s, measured) pushed the whole
# label past twenty. Asked side by side they cost the slowest one.
#
# The catch is that the recording and the spending limits above are per THREAD,
# deliberately (two visitors' timings must not braid). A worker thread asked to
# fetch on a request's behalf would otherwise run outside that request's window:
# unbudgeted, untimed, and invisible in the slow-upstream line. So a fanned-out
# task ADOPTS the window of the request that submitted it — the same list of calls,
# the same deadline, the same per-host share, the same list of dropped hosts — and
# lets go of it when it finishes. Sharing the lists rather than copying them is the
# point: a host's spend is metered across every thread working for one label, and
# a host dropped in a worker is still named in the payload and still keeps the
# degraded label out of the cache. (``list.append`` is atomic under the GIL, which
# is all the sharing needs.)
#
# One process-wide pool rather than one per request: its threads are long-lived,
# so each keeps its own warm ``http_session`` (see below) from one label to the
# next, and the number of threads does not grow with traffic. A task never submits
# to the pool itself, which is what keeps a busy pool from deadlocking on its own
# queue.
_FANOUT_WORKERS = 32
_fanout_pool = None
_fanout_lock = threading.Lock()


def _pool():
    global _fanout_pool
    if _fanout_pool is None:
        with _fanout_lock:
            if _fanout_pool is None:
                from concurrent.futures import ThreadPoolExecutor
                _fanout_pool = ThreadPoolExecutor(
                    max_workers=_FANOUT_WORKERS, thread_name_prefix="hnl-upstream")
    return _fanout_pool


def _window() -> dict | None:
    """The calling thread's open window, as the parts a worker must share."""
    calls = getattr(_timings, "calls", None)
    if calls is None:
        return None
    return {"calls": calls, "deadline": getattr(_timings, "deadline", None),
            "host_budget": getattr(_timings, "host_budget", None),
            "starved": getattr(_timings, "starved", None),
            "failed": getattr(_timings, "failed", None),
            "inflight": getattr(_timings, "inflight", None),
            "busy": getattr(_timings, "busy", None)}


def _adopt(window: dict | None) -> None:
    window = window or {}
    _timings.calls = window.get("calls")
    _timings.deadline = window.get("deadline")
    _timings.host_budget = window.get("host_budget")
    _timings.starved = window.get("starved")
    _timings.failed = window.get("failed")
    _timings.inflight = window.get("inflight")
    _timings.busy = window.get("busy")
    # Per-thread by nature: which host THIS thread is about to retry, and whether
    # it is inside a redirect. Never inherited.
    _timings.last = None
    _timings.depth = 0


def fan_out(*tasks):
    """Start each zero-argument callable on the shared pool; return their futures.

    Every task runs inside the caller's timing/budget window (see above). The
    caller collects results with :func:`gather`, or ignores them when a task exists
    only to warm a memoized fetcher.
    """
    window = _window()

    def run(task):
        _adopt(window)
        try:
            return task()
        finally:
            _adopt(None)

    pool = _pool()
    return [pool.submit(run, t) for t in tasks]


def gather(futures, timeout: float | None = None) -> None:
    """Wait for ``futures`` to finish, but never past what this request has left.

    Every fetcher already bounds itself — capped timeouts, a per-host share, the
    assessor's own deadline — so in practice this returns when the slowest one
    does. The ceiling is the backstop for a task that somehow does not: the
    request's own remaining budget plus a second, so a worker cannot hold a label
    longer than the label was ever allowed to take. Outside a budgeted window (the
    CLI, batch jobs) it waits as long as the tasks take.
    """
    from concurrent.futures import wait
    if timeout is None:
        deadline = getattr(_timings, "deadline", None)
        if deadline is not None:
            timeout = max(0.0, deadline - time.monotonic()) + _MIN_CALL
    wait(list(futures), timeout=timeout)


def log_upstreams(context: str, total: float, slow_after: float = 5.0) -> None:
    """Log this request's upstream timings, loudly when something dragged.

    ``slow_after`` is per call, not for the total: a label that takes 20 seconds
    because twelve datasets each took under two is healthy, and the line worth
    waking up to is the one where a single service ate the budget.
    """
    refused = starved()      # before drain(), which closes the window
    calls = drain()
    if not calls and not refused:
        return
    dropped = f" [dropped: {', '.join(refused)}]" if refused else ""
    detail = ", ".join(f"{n} {t:.1f}s" for n, t in calls[:8])
    worst, worst_secs = calls[0] if calls else ("", 0.0)
    if refused or worst_secs >= slow_after:
        log.warning("slow upstream: %s took %.1fs of %.1fs scoring %s (%s)%s",
                    worst or "nothing", worst_secs, total, context, detail, dropped)
    else:
        log.info("scored %s in %.1fs (%s)", context, total, detail)


# ── HTTP ─────────────────────────────────────────────────────────────────────────
# One pooled Session per thread, instead of a throwaway one per call.
#
# Every fetcher in the tree called ``requests.get()``, and that helper builds a
# fresh Session for the single call and closes it. So one label — a dozen-plus
# datasets, each its own host — paid a full TCP + TLS handshake per dataset,
# inside a 12 s per-host and 30 s whole-request budget (see render.yaml). A
# Session keeps the connection warm, so a repeat call to the same host skips the
# handshake entirely: the geocoder alone is hit two or three times per scoring
# request, and /presets scores five profiles at one address.
#
# Per THREAD rather than one global, because the API serves its sync endpoints on
# a threadpool and ``requests.Session`` is not documented as thread-safe. A
# scoring request now spreads its calls over the shared upstream pool (see
# ``fan_out``), whose threads are long-lived, so each worker keeps its own warm
# session from one label to the next: the handshake is still paid once per thread
# and host, not once per call.
#
# The timing/budget seam (see ``timed`` above) patches ``Session.send`` at class
# level, so it sees these sessions unchanged.
#
# What it costs: a live thread holds one idle connection per host it has talked
# to, so the ceiling is (threadpool size) x (roster size). Measured against 40
# loopback hosts and anyio's default 40-thread pool, that is ~760 client sockets —
# comfortably inside the fd limit, and only reached if every worker touches every
# dataset, but worth knowing next to render.yaml's paragraph about this instance's
# memory. The upstream pool's ``_FANOUT_WORKERS`` (32) long-lived threads hold
# sessions too, so the process-wide ceiling is now (40 + 32) threads x ~19 hosts,
# about 1,370 client sockets — still well inside the fd limit, and reached only if
# every thread touches every host. A thread that dies releases its session with its thread-local, so the
# figure is bounded by live threads rather than by threads ever created.
_thread_state = threading.local()

# One pool slot per distinct upstream host (~19 today), so a label walking the
# roster does not evict and re-handshake its way around it. maxsize is per host
# and only bounds CONCURRENT connections: a thread issues one request at a time,
# so two is slack, not a target.
_POOL_CONNECTIONS = 32
_POOL_MAXSIZE = 2


def http_session():
    """The pooled ``requests.Session`` for the calling thread, created on first use.

    Cookies are dropped rather than persisted: a session that outlives one call
    would otherwise carry an upstream's ``Set-Cookie`` into every later request
    this thread makes to it, which is state none of these fetchers asks for and
    the per-call ``requests.get()`` never had.
    """
    if requests is None:  # pragma: no cover
        raise RuntimeError("The 'requests' package is required for http_session().")
    session = getattr(_thread_state, "session", None)
    if session is None:
        session = requests.Session()
        session.cookies.set_policy(
            cookiejar.DefaultCookiePolicy(allowed_domains=[]))   # accept none
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=_POOL_CONNECTIONS, pool_maxsize=_POOL_MAXSIZE)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        _thread_state.session = session
    return session


def read_range(url: str, first: int, last: int) -> bytes:
    """Bytes ``first`` to ``last`` of one of this project's packed data files. Raises the
    last attempt's exception when every retry failed."""
    for attempt in range(1, config.RETRIES + 1):
        try:
            # Streamed so a server that ignores the range is refused before it sends
            # the whole file.
            with http_session().get(
                    url, headers={**config.HEADERS, "Range": f"bytes={first}-{last}"},
                    timeout=config.TIMEOUT, stream=True) as r:
                r.raise_for_status()
                if r.status_code != 206:
                    raise RuntimeError(f"asked for a byte range, got HTTP {r.status_code}")
                return r.content
        except Exception as exc:  # noqa: BLE001
            if attempt == config.RETRIES:
                gave_up(url, exc)
                raise
            retry_wait(attempt, config.BACKOFF)
    raise AssertionError("unreachable: config.RETRIES is at least 1")


def http_get(url: str, params: dict | None = None) -> dict:
    """GET ``url`` as JSON with retries, timeout, and ArcGIS error checking."""
    if requests is None:  # pragma: no cover
        raise RuntimeError("The 'requests' package is required for http_get().")
    last_exc: Exception | None = None
    for attempt in range(1, config.RETRIES + 1):
        try:
            r = http_session().get(
                url,
                params={**(params or {}), "f": "json"},
                timeout=config.TIMEOUT,
                headers=config.HEADERS,
            )
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                raise RuntimeError(f"ArcGIS error: {data['error']}")
            return data
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt == config.RETRIES:
                raise
            retry_wait(attempt)
    raise last_exc  # type: ignore[misc]


def http_post(url: str, data: dict | None = None) -> dict:
    """POST (form-encoded) ``url`` as JSON with retries and error checking.

    Used for queries with long WHERE clauses that exceed GET URL length limits.
    """
    if requests is None:  # pragma: no cover
        raise RuntimeError("The 'requests' package is required for http_post().")
    last_exc: Exception | None = None
    for attempt in range(1, config.RETRIES + 1):
        try:
            r = http_session().post(
                url,
                data={**(data or {}), "f": "json"},
                timeout=config.TIMEOUT,
                headers=config.HEADERS,
            )
            r.raise_for_status()
            result = r.json()
            if "error" in result:
                raise RuntimeError(f"ArcGIS error: {result['error']}")
            return result
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt == config.RETRIES:
                raise
            retry_wait(attempt)
    raise last_exc  # type: ignore[misc]


# Convenience aliases matching the inline helpers used in the scripts.
_get = http_get
_post = http_post


# ── Geometry ───────────────────────────────────────────────────────────────────
def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance in miles between two lat/lon points."""
    lat1, lon1, lat2, lon2 = (math.radians(x) for x in (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * config.EARTH_RADIUS_MI * math.asin(math.sqrt(a))


def webmercator_to_wgs84(x: float, y: float) -> tuple[float, float]:
    """Convert Web Mercator (EPSG:3857) x,y to WGS84 (lon, lat) degrees."""
    R = 20037508.342789244
    lon = x * 180.0 / R
    lat = math.degrees(math.atan(math.exp(y * math.pi / R))) * 2.0 - 90.0
    return lon, lat
