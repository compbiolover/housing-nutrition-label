#!/usr/bin/env python3
"""Search the uncovered counties for a published year built, and keep the list of answers.

OpenAddresses keeps a public list of the map services US counties publish. This asks
each one that serves a county no adapter covers whether it has a year-built column and
how full it is. Where the listed service has none, it also looks at the services beside
it whose names suggest parcels. The result is ``research/source_catalog.csv``, one row
per county:

  covered       an adapter already answers here (not probed)
  candidate     a year on at least 35% as many rows as the county has homes, some recent
  stale         that many, but nothing built in the last three years: an old snapshot
  partial       a year column, but too few rows with one
  no_year       a service answered, and no column looks like a year built
  token         the service now asks for a login
  unreachable   no listed service answered; run it again before believing it
  unlisted      OpenAddresses lists no ArcGIS service for this county

A candidate is a lead, not a source. Before an adapter is written a person has to read
the terms, check that the year is the house's (not a carport's) and the actual one (not
an "effective" year moved by a remodel), and measure that addresses find the right
parcel. ``decision`` and ``note`` hold what they found, and a rerun keeps them. A rerun
also keeps the last known numbers of a county that has stopped answering.

    python scripts/find_sources.py                 # every uncovered county, ~4 minutes
    python scripts/find_sources.py --state NM CA   # only these; other rows are kept
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import pathlib
import re
import ssl
import subprocess
import sys
import tempfile
import time
import zlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

import certifi

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from housing_label.data.states import usps_for_fips  # noqa: E402
from housing_label.enrich.assessor import ADAPTERS  # noqa: E402
from scripts.benchmark_samplers import county_units  # noqa: E402
from scripts.build_coverage import county_names  # noqa: E402

CATALOG = ROOT / "research" / "source_catalog.csv"
OPENADDRESSES = "https://github.com/openaddresses/openaddresses.git"
HEADERS = {"User-Agent": "housing-nutrition-label (source finder)"}
COLUMNS = ["fips", "county", "state", "homes", "status", "filled", "recent", "rows",
           "year_field", "url", "checked", "decision", "note"]
FOUND = ("filled", "recent", "rows", "year_field", "url")

MIN_SHARE = 0.35        # years / homes; below this the layer is one city, or mostly blank
THIS_YEAR = dt.date.today().year
MAX_LAYERS = 6          # year columns counted per service
MAX_SIBLINGS = 10       # unlisted services tried per county
LANE_SECONDS = 60       # the longest one host may hold up each pass
SHARDS = 4              # requests at once to one ArcGIS Online host; any other host gets 1

_SERVICE_RE = re.compile(r"(https?://.+?/rest/services)/(.+?)/(MapServer|FeatureServer)\b", re.I)
_YEAR_RE = re.compile(
    r"ye?a?r_?(blt|built|bld|const)|(blt|built|constr?|construct(ed|ion)?)_?(ye?a?r)(?![a-z])"
    r"|actual_?ye?a?r|(^|_)ayb$", re.I)
_NOT_YEAR_RE = re.compile(r"eff|remod|renov|road|pav|pool|garage|sewer|pipe|comm", re.I)
_SIBLING_RE = re.compile(r"parcel|assess|apprais|cama|tax_?lot|propert|cadast|land_?record", re.I)


# Everything a county's server has been seen to do wrong.
FAILURES = (OSError, HTTPException, RuntimeError, ValueError, KeyError)


class TokenRequired(RuntimeError):
    pass


def year_columns(layer: dict) -> list[tuple[str, bool]]:
    """(name, is text) of the columns that look like an actual year built."""
    return [(f["name"], f.get("type") == "esriFieldTypeString")
            for f in layer.get("fields") or []
            if _YEAR_RE.search(f["name"]) and not _NOT_YEAR_RE.search(f["name"])
            and f.get("type") != "esriFieldTypeDate"]


def classify(homes: int, filled: int, recent: int) -> str:
    if filled < MIN_SHARE * homes or not filled:
        return "partial"
    return "candidate" if recent else "stale"


def listed_services(checkout: pathlib.Path) -> dict[str, set[str]]:
    """county FIPS → the ArcGIS services OpenAddresses lists for it."""
    out = defaultdict(set)
    for path in sorted((checkout / "sources" / "us").rglob("*.json")):
        source = json.loads(path.read_text(encoding="utf-8"))
        fips = str((source.get("coverage", {}).get("US Census") or {}).get("geoid") or "")
        if len(fips) != 5:
            continue            # a town, or a whole state
        for entries in (source.get("layers") or {}).values():
            for entry in entries:
                m = _SERVICE_RE.match(str(entry.get("data") or ""))
                if m:
                    out[fips].add(m[0])
    return out


# One verifying context for every request. Left to itself each connection reloads the
# certificate bundle, and 64 threads doing that at once cost more than the search.
_TLS = ssl.create_default_context(cafile=certifi.where())


def get(url: str, **params):
    query = urlencode({**params, "f": "json"})
    request = Request(f"{quote(url, safe=':/%')}?{query}", headers=HEADERS)
    try:
        with urlopen(request, timeout=20, context=_TLS) as r:
            body = json.load(r)
    except HTTPError as exc:
        raise (TokenRequired if exc.code in (401, 403) else RuntimeError)(
            f"{exc.code} {url}") from None
    if "error" in body:
        code = body["error"].get("code")
        raise (TokenRequired if code in (401, 403, 498, 499) else RuntimeError)(f"{code} {url}")
    return body


def count_years(layer_url: str, field: str, text: bool) -> dict:
    def count(where):
        return int(get(f"{layer_url}/query", where=where, returnCountOnly="true")["count"])
    q = "'" if text else ""
    until = f"{field} <= {q}{THIS_YEAR + 1}{q}"
    return {"filled": count(f"{field} >= {q}1700{q} AND {until}"),
            "recent": count(f"{field} >= {q}{THIS_YEAR - 3}{q} AND {until}"),
            "rows": count("1=1"), "year_field": field, "url": layer_url}


def probe(service: str) -> dict | None:
    """The fullest year-built column in a service, or None if it has none."""
    body = get(f"{service}/layers")
    columns = [(layer["id"], *col) for layer in body.get("layers", []) + body.get("tables", [])
               for col in year_columns(layer)]
    found, error = [], None
    for layer_id, field, text in columns[:MAX_LAYERS]:
        try:
            found.append(count_years(f"{service}/{layer_id}", field, text))
        except FAILURES as exc:
            error = exc         # one uncountable layer must not hide the next one
    if columns and not found:
        raise error
    return max(found, key=lambda f: f["filled"], default=None)


def siblings(service: str) -> list[str]:
    """Services in the same directory whose names suggest parcels."""
    root, name, _ = _SERVICE_RE.match(service).groups()
    folder = name.rpartition("/")[0]
    listing = get(f"{root}/{folder}" if folder else root)
    out = [f"{root}/{s['name']}/{s['type']}" for s in listing.get("services", [])
           if s["type"] in ("MapServer", "FeatureServer")
           and _SIBLING_RE.search(s["name"].rpartition("/")[2])]
    return [s for s in out if s.lower() != service.lower()][:MAX_SIBLINGS]


def names_a_neighbor(service: str, fips: str, names: dict[str, str]) -> bool:
    """Whether a service is named for another county of the state: Yakima, WA's account
    also holds ``Benton_County_Parcels``."""
    def squash(text):
        return re.sub(r"[^a-z]", "", text.lower())
    title = squash(_SERVICE_RE.match(service)[2])
    return squash(names.get(fips, "")) not in title and any(
        f"{squash(name)}county" in title or f"{squash(name)}co" == title[:len(squash(name)) + 2]
        for f, name in names.items() if f[:2] == fips[:2] and f != fips)


def run_by_host(jobs: dict, fn) -> dict:
    """{key: result or exception} of ``fn(url)``, never hammering one server.

    One host's jobs run one after another; hosts run side by side. A host that cannot
    be connected to at all is not asked again, and one that is merely slow is left after
    ``LANE_SECONDS``.
    """
    lanes = defaultdict(list)
    for key, url in jobs.items():
        host = urlsplit(url).netloc.lower()
        shared = host.endswith(".arcgis.com")
        lanes[host, zlib.crc32(url.encode()) % SHARDS if shared else 0].append((key, url))

    def lane(items):
        out, dead, end = {}, None, time.monotonic() + LANE_SECONDS
        for attempt in range(2):
            for key, url in items:
                if attempt and not isinstance(out[key], TimeoutError):
                    continue        # only a server that was slow gets a second go
                if time.monotonic() > end:
                    out.setdefault(key, TimeoutError("host out of time"))
                    continue
                if dead:
                    out[key] = dead
                    continue
                try:
                    out[key] = fn(url)
                except URLError as exc:
                    out[key] = dead = exc
                except FAILURES as exc:
                    out[key] = exc
        return out

    results = {}
    with ThreadPoolExecutor(64) as pool:
        for part in pool.map(lane, lanes.values()):
            results.update(part)
    return results


def search(listed: dict[str, set[str]]) -> dict[str, dict]:
    """county FIPS → {"status": ..., and what was found} for each county given."""
    units, names = county_units(), county_names()
    results = run_by_host({s: s for svcs in listed.values() for s in svcs}, probe)

    def best(services):
        hits = [results[s] for s in services if isinstance(results.get(s), dict)]
        return max(hits, key=lambda h: h["filled"], default=None)

    def good(fips, services):
        hit = best(services)
        return hit and classify(units[fips], hit["filled"], hit["recent"]) == "candidate"

    # The second look: only where the listed service was no use, and only in a directory
    # one county has to itself. A regional server's other parcels are another county's.
    owners = defaultdict(set)
    for fips, svcs in listed.items():
        for s in svcs:
            owners[_SERVICE_RE.match(s)[1].lower()].add(fips)
    ask = {s: s for fips, svcs in listed.items() if not good(fips, svcs) for s in svcs
           if len(owners[_SERVICE_RE.match(s)[1].lower()]) == 1}
    beside = run_by_host(ask, siblings)
    tried = {fips: set(svcs) for fips, svcs in listed.items()}
    for fips, svcs in listed.items():
        for s in svcs:
            if isinstance(beside.get(s), list):
                tried[fips].update(b for b in beside[s]
                                   if not names_a_neighbor(b, fips, names))
    results.update(run_by_host({s: s for svcs in tried.values() for s in svcs
                                if s not in results}, probe))

    out = {}
    for fips, svcs in tried.items():
        hit = best(svcs)
        answers = [results[s] for s in svcs]
        if hit:
            out[fips] = {"status": classify(units[fips], hit["filled"], hit["recent"]), **hit}
        elif any(results[s] is None for s in listed[fips]):
            out[fips] = {"status": "no_year"}
        elif any(isinstance(a, TokenRequired) for a in answers):
            out[fips] = {"status": "token"}
        else:
            out[fips] = {"status": "unreachable"}
    return out


def merge(old: dict, new: dict) -> dict:
    """A county's new row, keeping what a person wrote and what last answered."""
    row = {**new, "decision": old.get("decision", ""), "note": old.get("note", "")}
    if new["status"] in ("unreachable", "token"):
        row.update({k: old.get(k, "") for k in FOUND})
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state", nargs="+", metavar="XX", help="only these states")
    ap.add_argument("--openaddresses", type=pathlib.Path, metavar="DIR",
                    help="an existing checkout (default: download one)")
    args = ap.parse_args(argv)
    states = {s.upper() for s in args.state or ()}

    with tempfile.TemporaryDirectory() as tmp:
        checkout = args.openaddresses
        if checkout is None:
            checkout = pathlib.Path(tmp) / "openaddresses"
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none",
                            "--sparse", OPENADDRESSES, str(checkout)], check=True)
            subprocess.run(["git", "-C", str(checkout), "sparse-checkout", "set",
                            "sources/us"], check=True)
        listed = listed_services(checkout)

    old = {}
    if CATALOG.exists():
        with CATALOG.open(newline="", encoding="utf-8") as fh:
            old = {r["fips"]: r for r in csv.DictReader(fh)}
    names, today = county_names(), dt.date.today().isoformat()
    units = {f: n for f, n in county_units().items() if len(f) == 5 and f != "00000"}
    wanted = {f for f in units if not states or usps_for_fips(f) in states}
    found = search({f: s for f, s in listed.items() if f in wanted and f not in ADAPTERS})

    rows = []
    for fips in sorted(units):
        if fips not in wanted and fips in old:
            rows.append(old[fips])
            continue
        if fips in ADAPTERS:
            new = {"status": "covered"}
        elif fips in found:
            new = {**found[fips], "checked": today}
        elif fips in wanted:
            new = {"status": "unlisted"}
        else:
            continue
        new.update(fips=fips, county=names.get(fips, ""), state=usps_for_fips(fips),
                   homes=units[fips])
        rows.append(merge(old.get(fips, {}), new))
    with CATALOG.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, restval="", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    tally = defaultdict(lambda: [0, 0])
    for r in rows:
        tally[r["status"]][0] += 1
        tally[r["status"]][1] += int(r["homes"])
    total = county_units()["00000"]
    for status, (n, homes) in sorted(tally.items(), key=lambda kv: -kv[1][1]):
        print(f"{status:12} {n:5} counties {homes / 1e6:6.1f}M homes {homes / total:6.1%}")
    print(f"wrote {CATALOG.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
