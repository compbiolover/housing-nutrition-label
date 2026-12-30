#!/usr/bin/env python3
"""Build the coverage page (``docs/coverage.html``) from the adapter registry.

Where does the label carry an *observed* building record rather than a modeled
one? The honest answer changes every time an assessor adapter lands, and a page
that says it by hand is a page that goes stale the day after it is written. So
this page is generated, like ``accuracy.html``, from the things that are already
the truth:

* ``enrich.assessor.ADAPTERS`` — which county FIPS each adapter answers for. A
  county is on the map because an adapter is registered for it, not because
  somebody colored it in.
* ``data/year_built_county.csv`` — the ACS housing-unit count per county, the
  same table the label's year-built fallback reads. "Homes covered" is the sum
  over an adapter's counties, and the national row is the denominator.
* ``research/accuracy/results.json`` — the measured accuracy, for the
  jurisdictions that have been measured. The page never states an accuracy
  number for a jurisdiction that has not been.

What is curated here, keyed per adapter module so a new adapter fails loudly
until it is described: its display name, the date it landed, which record fields
it supplies, and its end-to-end verification (sample drawn at random from the
source, geocoded exactly as the product does, then looked up). Those numbers come
from the verification run recorded in each adapter's own module docstring.

The county map is a separate asset, ``docs/coverage-map.svg``: every US county as
a path keyed ``c<FIPS>``, drawn once from the Census Bureau's cartographic
boundaries (via the ``us-atlas`` package, which projects them to Albers USA). It
carries no colors. The page colors covered counties with a generated CSS
block, so the map only needs redrawing if county geometry changes, which is why
``--map`` is the only mode that touches the network.

Usage::

    python scripts/build_coverage.py --write   # regenerate docs/coverage.html
    python scripts/build_coverage.py --check   # exit 1 if the page is stale (CI)
    python scripts/build_coverage.py --map     # redraw docs/coverage-map.svg (network)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parent.parent
for _p in (_ROOT, _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from housing_label.enrich.assessor import ADAPTERS  # noqa: E402
from housing_label.enrich.assessor.base import AssessorRecord  # noqa: E402
from housing_label.data.states import STATE_FIPS_TO_USPS, usps_for_fips  # noqa: E402
from housing_label.legal import DISCLAIMER  # noqa: E402
from scripts._site_nav import nav_html  # noqa: E402

PAGE = _ROOT / "docs" / "coverage.html"
MAP = _ROOT / "docs" / "coverage-map.svg"
UNITS_CSV = _ROOT / "src" / "housing_label" / "data" / "year_built_county.csv"
RESULTS = _ROOT / "research" / "accuracy" / "results.json"

#: The us-atlas release the map is drawn from. Pinned so a redraw is
#: reproducible; ISC-licensed, derived from Census cartographic boundary files.
ATLAS_URL = "https://cdn.jsdelivr.net/npm/us-atlas@3.0.1/counties-albers-10m.json"

FIELDS = ("year_built", "sqft", "stories", "construction", "foundation", "condition")
FIELD_LABELS = {
    "year_built": "Year built", "sqft": "Floor area", "stories": "Stories",
    "construction": "Wall", "foundation": "Foundation", "condition": "Condition",
}

# ── What each adapter is, in words ──────────────────────────────────────────────
# Keyed by module name (``housing_label.enrich.assessor.<key>``). `fields` is what
# the adapter can put on a label, not what every record carries — a condominium
# unit, for instance, never reports a story count. `verified` is the end-to-end
# check from the module's docstring: homes drawn at random from the source,
# geocoded through the Census matcher, then looked up. `accuracy` names the
# jurisdiction in results.json when there is a measured benchmark, and takes the
# place of `verified` (the benchmark is the stronger statement).
CURATED: dict[str, dict] = {
    "cook_il": {
        "name": "Cook County, Illinois", "short": "Cook County, IL",
        "since": "2026-08-24",
        "fields": ("year_built", "sqft", "stories", "construction", "foundation",
                   "condition"),
        "accuracy": "cook",
    },
    "dc": {
        "name": "Washington, DC", "short": "Washington, DC",
        "since": "2026-08-24",
        "fields": ("year_built", "sqft", "stories", "construction", "condition"),
        "accuracy": "dc",
    },
    "fl": {
        "name": "Florida (all 67 counties)", "short": "Florida",
        "since": "2026-08-28",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 26, "resolved": 21, "wrong": 0},
    },
    "ct": {
        "name": "Connecticut (all 169 towns)", "short": "Connecticut",
        "since": "2026-09-01",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 103, "resolved": 64, "wrong": 0},
    },
    # The 2026-10 adapters. Samples are homes drawn at random from each source;
    # "resolved" is over the whole sample, so geocoding failures count against it.
    "la": {
        "name": "Los Angeles County, California", "short": "Los Angeles County",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 430, "resolved": 358, "wrong": 0},
    },
    "nyc": {
        "name": "New York City (five boroughs)", "short": "New York City",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "foundation"),
        "verified": {"sample": 507, "resolved": 452, "wrong": 2,
                     "note": "Neither from the adapter: a Census street substitution "
                             "(now caught before lookup) and a city data swap of "
                             "twin lots with the same year."},
    },
    "phl": {
        "name": "Philadelphia, Pennsylvania", "short": "Philadelphia",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "foundation", "condition"),
        "verified": {"sample": 450, "resolved": 396, "wrong": 0},
    },
    "nc": {
        "name": "North Carolina (46 of 100 counties)", "short": "North Carolina",
        "since": "2026-10-03",
        "fields": ("year_built",),
        "verified": {"sample": 300, "resolved": 210, "wrong": 0},
    },
    "md": {
        "name": "Maryland (all 24 jurisdictions)", "short": "Maryland",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "construction"),
        "verified": {"sample": 150, "resolved": 117, "wrong": 0},
    },
    "nys": {
        "name": "New York State (33 opt-in counties)", "short": "New York State",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 200, "resolved": 104, "wrong": 0},
    },
    "ut": {
        "name": "Utah (28 of 29 counties)", "short": "Utah",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "construction"),
        "verified": {"sample": 277, "resolved": 210, "wrong": 0},
    },
    "ma": {
        "name": "Massachusetts (all 14 counties)", "short": "Massachusetts",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 260, "resolved": 196, "wrong": 1,
                     "note": "A Census street substitution (21 Longwood Ave returned "
                             "as 21 Linwood Ave, 3 km away), now caught before "
                             "lookup."},
    },
    # The top-ten-states adapters (2026-10). Same sampling as above.
    "ga": {
        "name": "Georgia (Fulton, Clayton, Chatham and Forsyth counties)",
        "short": "Georgia (4 counties)",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 210, "resolved": 177, "wrong": 0},
    },
    "mi": {
        "name": "Southeast Michigan (7 counties, SEMCOG)", "short": "Southeast Michigan",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 350, "resolved": 305, "wrong": 0},
    },
    "oh": {
        "name": "Ohio (9 counties)", "short": "Ohio (9 counties)",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "construction", "condition"),
        "verified": {"sample": 394, "resolved": 319, "wrong": 0},
    },
    "allegheny": {
        "name": "Allegheny County, Pennsylvania", "short": "Allegheny County, PA",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "construction", "foundation",
                   "condition"),
        "verified": {"sample": 525, "resolved": 419, "wrong": 0},
    },
    "pa": {
        "name": "Pennsylvania (Montgomery, York, Northampton and Cumberland counties)",
        "short": "Pennsylvania (4 counties)",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories", "construction"),
        "verified": {"sample": 220, "resolved": 164, "wrong": 0},
    },
    "ca": {
        "name": "California (Riverside, Contra Costa and San Joaquin counties)",
        "short": "Riverside, Contra Costa, San Joaquin",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 414, "resolved": 344, "wrong": 0},
    },
    "santa_clara": {
        "name": "Santa Clara County, California (San Jose)", "short": "Santa Clara County, CA",
        "since": "2026-12-30",
        "fields": ("year_built",),
        "verified": {"sample": 400, "resolved": 354, "wrong": 0},
    },
    # Found by scripts/find_sources.py. The sample includes 102 condominiums each,
    # except Doña Ana's.
    "tulsa": {
        "name": "Tulsa County, Oklahoma", "short": "Tulsa County, OK",
        "since": "2026-12-30",
        "fields": ("year_built", "sqft", "stories", "construction", "foundation",
                   "condition"),
        "verified": {"sample": 402, "resolved": 319, "wrong": 0},
    },
    "lake_il": {
        "name": "Lake County, Illinois", "short": "Lake County, IL",
        "since": "2026-12-30",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 402, "resolved": 342, "wrong": 0},
    },
    "solano": {
        "name": "Solano County, California", "short": "Solano County, CA",
        "since": "2026-12-30",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 402, "resolved": 339, "wrong": 0},
    },
    "santa_barbara": {
        "name": "Santa Barbara County, California", "short": "Santa Barbara County, CA",
        "since": "2026-12-30",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 402, "resolved": 326, "wrong": 0},
    },
    "dona_ana": {
        "name": "Doña Ana County, New Mexico (Las Cruces)", "short": "Doña Ana County, NM",
        "since": "2026-12-30",
        "fields": ("year_built",),
        "verified": {"sample": 450, "resolved": 331, "wrong": 1,
                     "note": "A rear house (\"618 E Chestnut 1/2\") given the front "
                             "house's record, which had the same year; now caught before "
                             "lookup."},
    },
    "sf": {
        "name": "San Francisco, California", "short": "San Francisco",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 320, "resolved": 314, "wrong": 0},
    },
    "tx": {
        "name": "Texas (12 counties: Harris, Dallas, Tarrant, Bexar, Travis, Collin, "
                "Denton, Fort Bend, El Paso, Montgomery, Williamson, Cameron)",
        "short": "Texas (12 counties)",
        "since": "2026-10-03",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 540, "resolved": 457, "wrong": 0},
    },
    # Toward 40% national coverage (2026-10).
    "nj": {
        "name": "New Jersey (all 21 counties)", "short": "New Jersey",
        "since": "2026-10-04",
        "fields": ("year_built", "stories"),
        "verified": {"sample": 465, "resolved": 348, "wrong": 0},
    },
    "mo": {
        "name": "Jackson County, Missouri (Kansas City)", "short": "Jackson County, MO",
        "since": "2026-10-04",
        "fields": ("year_built", "sqft", "stories"),
        "verified": {"sample": 160, "resolved": 134, "wrong": 0},
    },
    "mn": {
        "name": "Twin Cities metro, Minnesota (7 counties)", "short": "Twin Cities metro",
        "since": "2026-10-04",
        "fields": ("year_built", "sqft", "stories", "construction"),
        "verified": {"sample": 325, "resolved": 251, "wrong": 0},
    },
    "co": {
        "name": "Denver metro, Colorado (Denver, Jefferson, Adams, Douglas and Boulder "
                "counties)",
        "short": "Denver metro",
        "since": "2026-10-04",
        "fields": ("year_built", "sqft", "construction", "condition"),
        "verified": {"sample": 215, "resolved": 178, "wrong": 0},
    },
    "va": {
        "name": "Virginia (Chesterfield County and the City of Richmond)",
        "short": "Chesterfield and Richmond, VA",
        "since": "2026-10-04",
        "fields": ("year_built", "sqft", "stories", "condition"),
        "verified": {"sample": 180, "resolved": 149, "wrong": 0},
    },
    "ind": {
        "name": "Vanderburgh County, Indiana (Evansville)", "short": "Vanderburgh County, IN",
        "since": "2026-10-04",
        "fields": ("year_built", "sqft", "stories", "condition"),
        "verified": {"sample": 110, "resolved": 98, "wrong": 0},
    },
    "pdx": {
        "name": "Portland metro, Oregon (Multnomah, Washington and Clackamas counties)",
        "short": "Portland metro",
        "since": "2026-10-04",
        "fields": ("year_built", "sqft"),
        "verified": {"sample": 214, "resolved": 181, "wrong": 0,
                     "note": "Two sampled lots were addressed relative to a neighboring "
                             "house (\"5655 S/ SE HARNEY DR\"); the geocoder resolves "
                             "that to the house, whose own record was returned."},
    },
}


# ── inputs ──────────────────────────────────────────────────────────────────────


def county_units() -> tuple[dict[str, int], int]:
    """ACS housing units per county, and the national total (the ``00000`` row)."""
    units, national = {}, 0
    with UNITS_CSV.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            geoid, n = row["geoid"].strip(), int(float(row["units"] or 0))
            if geoid == "00000":
                national = n
            elif len(geoid) == 5:
                units[geoid] = n
    if not national:
        raise SystemExit(f"{UNITS_CSV} has no national (00000) row")
    return units, national


def adapters_by_module() -> dict[str, object]:
    mods = {}
    for mod in ADAPTERS.values():
        mods[mod.__name__.rsplit(".", 1)[-1]] = mod
    return mods


#: Connecticut's planning regions, which the Census Bureau adopted in place of its
#: eight counties. The map predates them, so they have no name there.
CT_REGIONS = {
    "09110": "Capitol Planning Region", "09120": "Greater Bridgeport Planning Region",
    "09130": "Lower Connecticut River Valley Planning Region",
    "09140": "Naugatuck Valley Planning Region",
    "09150": "Northeastern Connecticut Planning Region",
    "09160": "Northwest Hills Planning Region",
    "09170": "South Central Connecticut Planning Region",
    "09180": "Southeastern Connecticut Planning Region",
    "09190": "Western Connecticut Planning Region",
}


def county_names() -> dict[str, str]:
    """County names by FIPS, read from the map asset (``data-n``) so the page's
    county list and the map's tooltips can never name a county differently."""
    import re
    if not MAP.exists():
        return {}
    svg = MAP.read_text(encoding="utf-8")
    return dict(re.findall(r'id="c(\d{5})" data-n="([^"]*)"', svg))


def _benchmark_for(adapter_key: str) -> str | None:
    """The accuracy jurisdiction that measures this adapter, read off the
    benchmark registry rather than restated here — a second list would be the one
    that was not updated when the next benchmark landed."""
    from scripts.jurisdictions import JURISDICTIONS
    for key, cfg in JURISDICTIONS.items():
        if cfg.get("adapter") == adapter_key and not cfg.get("parent"):
            return key
    return None


def accuracy_results() -> dict:
    if not RESULTS.exists():
        return {}
    return (json.loads(RESULTS.read_text(encoding="utf-8")) or {}).get("jurisdictions") or {}


def _validate(mods: dict) -> None:
    """Every registered adapter is described here, and nothing else is."""
    missing = sorted(set(mods) - set(CURATED))
    stale = sorted(set(CURATED) - set(mods))
    if missing or stale:
        raise SystemExit(
            "scripts/build_coverage.py CURATED is out of step with the adapter "
            f"registry: undescribed {missing or '-'}, no longer registered "
            f"{stale or '-'}. Describe each new adapter in CURATED.")
    known = set(FIELDS)
    assert known <= set(AssessorRecord.__dataclass_fields__), "FIELDS drifted from AssessorRecord"
    for key, cfg in CURATED.items():
        bad = set(cfg["fields"]) - known
        if bad or "year_built" not in cfg["fields"]:
            raise SystemExit(f"{key}: fields {sorted(bad)} unknown, or no year_built")
        if not (cfg.get("accuracy") or cfg.get("verified")):
            raise SystemExit(f"{key}: neither a measured benchmark nor a verification run")
        dt.date.fromisoformat(cfg["since"])


def depth(fields) -> int:
    """How much of a building's record an adapter supplies, as a map tier.

    1 — year built only; 2 — year built and floor area; 3 — those plus at least
    one structural fact (stories, wall, foundation or condition).
    """
    f = set(fields)
    if f & {"stories", "construction", "foundation", "condition"}:
        return 3
    return 2 if "sqft" in f else 1


TIER_LABELS = {1: "Year built", 2: "Year built + floor area",
               3: "Year built, floor area + structure"}


def model() -> dict:
    mods = adapters_by_module()
    _validate(mods)
    units, national = county_units()
    acc = accuracy_results()
    rows = []
    for key, mod in mods.items():
        cfg = CURATED[key]
        fips = sorted(mod.COUNTY_FIPS)
        homes = sum(units.get(f, 0) for f in fips)
        row = {
            "key": key, "name": cfg["name"], "short": cfg["short"],
            "source": getattr(mod, "NAME", key),
            "attribution": getattr(mod, "ATTRIBUTION", ""),
            "since": cfg["since"], "fields": list(cfg["fields"]),
            "depth": depth(cfg["fields"]), "counties": fips, "homes": homes,
        }
        juris = cfg.get("accuracy") or _benchmark_for(key)
        if juris and juris in acc:
            a = acc[juris]
            row["measured"] = {
                "jurisdiction": juris,
                "sample": (a.get("benchmark") or {}).get("rows"),
                "resolved_pct": a.get("adapter_resolved_pct"),
                "wrong": a.get("parcel_mismatches"),
                "yb10_base": a["baseline"]["fields"]["year_built"].get("within_10yr_pct"),
                "yb10_adapter": a["adapter"]["fields"]["year_built"].get("within_10yr_pct"),
                "grade_base": a["baseline"]["grade_impact"]["building_axis"]["differs_pct"],
                "grade_adapter": a["adapter"]["grade_impact"]["building_axis"]["differs_pct"],
            }
            # The condominium half of a city is measured as its own jurisdiction
            # (see scripts/jurisdictions.py); carried beside the parent, not
            # averaged into it.
            for child, ca in acc.items():
                if child.startswith(juris + "-"):
                    row.setdefault("measured_children", []).append({
                        "jurisdiction": child,
                        "sample": (ca.get("benchmark") or {}).get("rows"),
                        "resolved_pct": ca.get("adapter_resolved_pct"),
                        "yb10_base": ca["baseline"]["fields"]["year_built"].get("within_10yr_pct"),
                        "yb10_adapter": ca["adapter"]["fields"]["year_built"].get("within_10yr_pct"),
                    })
        else:
            row["verified"] = dict(cfg["verified"])
        rows.append(row)
    rows.sort(key=lambda r: -r["homes"])
    total = sum(r["homes"] for r in rows)
    # Timeline: cumulative homes reachable, by the date each adapter landed.
    timeline, running = [], 0
    for since in sorted({r["since"] for r in rows}):
        landed = [r for r in rows if r["since"] == since]
        running += sum(r["homes"] for r in landed)
        timeline.append({"date": since, "homes": running,
                         "added": [r["short"] for r in landed]})
    covered = {f for r in rows for f in r["counties"]}
    states = {f[:2] for f in covered} - {"11"}     # DC is named separately
    return {
        "national": national, "total": total, "share_pct": 100.0 * total / national,
        "adapters": rows, "timeline": timeline,
        "counties": len({f for f in covered if f in units}),
        "states": len(states), "units": units,
    }


# ── formatting ─────────────────────────────────────────────────────────────────


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def millions(n: int, dp: int = 1) -> str:
    return f"{n / 1e6:.{dp}f}M"


def homes_text(n: int) -> str:
    if n >= 1e6:
        return f"{n / 1e6:.1f} million"
    return f"{round(n, -3):,.0f}"


def pct(v, dp: int = 1) -> str:
    return "—" if v is None else f"{v:.{dp}f}%"


# ── charts (static SVG; styled by the page's CSS variables) ────────────────────


def share_bar(m: dict) -> str:
    """The country's housing as one 100% bar, one segment per adapter."""
    w, h = 1000, 28
    x, parts = 0.0, []
    for r in m["adapters"]:
        seg = w * r["homes"] / m["national"]
        if seg <= 0:
            continue
        parts.append(
            f'<rect class="seg" data-adapter="{esc(r["key"])}" x="{x:.1f}" y="0" '
            f'width="{max(seg - 2, 0.5):.1f}" height="{h}" rx="3">'
            f'<title>{esc(r["short"])}: {homes_text(r["homes"])} homes</title></rect>')
        x += seg
    return (f'<svg class="share" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
            f'role="img" aria-label="{pct(m["share_pct"])} of US homes have an observed '
            f'record source">'
            f'<rect class="track" x="0" y="0" width="{w}" height="{h}" rx="3"/>'
            + "".join(parts) + "</svg>")


def both(chart, *args) -> str:
    """A chart drawn twice, for desktop and for a phone; CSS shows one."""
    return (chart(*args).replace('<svg class="', '<svg class="wide ', 1)
            + chart(*args, narrow=True).replace('<svg class="', '<svg class="narrow ', 1))


def homes_bars(m: dict, narrow: bool = False) -> str:
    """Homes covered per source, ranked. One series, so one color.

    Narrow puts each name above its bar, so the bars keep their full length on a phone.
    """
    rows = m["adapters"]
    row_h, gap, label_w, val_w, plot_w = (42, 6, 0, 88, 270) if narrow else (30, 8, 260, 90, 450)
    width = label_w + plot_w + val_w
    height = len(rows) * (row_h + gap)
    top = max(r["homes"] for r in rows) or 1
    out = []
    for i, r in enumerate(rows):
        y = i * (row_h + gap)
        bw = max(plot_w * r["homes"] / top, 2)
        bar_y, bar_h = (y + 22, 16) if narrow else (y + 5, row_h - 10)
        lx, ly, anchor = (0, y + 11, "start") if narrow else (label_w - 12, y + row_h / 2, "end")
        out.append(
            f'<g class="bar-row" data-adapter="{esc(r["key"])}" tabindex="0">'
            f'<title>{esc(r["name"])}: {r["homes"]:,} homes ({pct(100 * r["homes"] / m["national"], 2)}'
            f' of US housing)</title>'
            f'<rect class="hit" x="0" y="{y}" width="{width}" height="{row_h}"/>'
            f'<text class="lbl" x="{lx}" y="{ly}" dy="0.35em" '
            f'text-anchor="{anchor}">{esc(r["short"])}</text>'
            f'<rect class="bar" x="{label_w}" y="{bar_y}" width="{bw:.1f}" '
            f'height="{bar_h}" rx="4"/>'
            f'<text class="val" x="{label_w + bw + 8:.1f}" y="{bar_y + bar_h / 2}" '
            f'dy="0.35em">{homes_text(r["homes"])}</text></g>')
    return (f'<svg class="bars" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="Homes covered by each source">{"".join(out)}</svg>')


def timeline_chart(m: dict, narrow: bool = False) -> str:
    """Cumulative homes with an observed-record source, by the date each landed."""
    pts = m["timeline"]
    w, h, pad_l, pad_r, pad_t, pad_b = (
        (358, 240, 40, 20, 48, 36) if narrow else (1000, 260, 70, 150, 20, 36))
    d0 = dt.date.fromisoformat(pts[0]["date"]) - dt.timedelta(days=4)
    d1 = dt.date.fromisoformat(pts[-1]["date"]) + dt.timedelta(days=2)
    span = (d1 - d0).days or 1
    top = max(p["homes"] for p in pts)
    # A round axis maximum, in millions.
    step = 10e6 if top > 30e6 else 5e6
    ymax = step * (int(top // step) + 1)

    def X(d):
        return pad_l + (w - pad_l - pad_r) * (dt.date.fromisoformat(d) - d0).days / span

    def Y(v):
        return pad_t + (h - pad_t - pad_b) * (1 - v / ymax)

    grid = []
    v = 0.0
    while v <= ymax + 1:
        grid.append(f'<line class="grid" x1="{pad_l}" x2="{w - pad_r}" y1="{Y(v):.1f}" '
                    f'y2="{Y(v):.1f}"/><text class="axis" x="{pad_l - 10}" y="{Y(v):.1f}" '
                    f'dy="0.35em" text-anchor="end">{v / 1e6:.0f}M</text>')
        v += step
    # Step line: flat until the next adapter lands, then up.
    path = [f"M{X(pts[0]['date']):.1f} {Y(0):.1f}"]
    area = [f"M{X(pts[0]['date']):.1f} {Y(0):.1f}"]
    prev = 0
    for p in pts:
        x = X(p["date"])
        path.append(f"L{x:.1f} {Y(prev):.1f}L{x:.1f} {Y(p['homes']):.1f}")
        area.append(f"L{x:.1f} {Y(prev):.1f}L{x:.1f} {Y(p['homes']):.1f}")
        prev = p["homes"]
    xe = w - pad_r
    path.append(f"L{xe:.1f} {Y(prev):.1f}")
    area.append(f"L{xe:.1f} {Y(prev):.1f}L{xe:.1f} {Y(0):.1f}Z")
    marks = []
    for i, p in enumerate(pts):
        x, y = X(p["date"]), Y(p["homes"])
        added = ", ".join(p["added"])
        marks.append(
            f'<g class="pt"><title>{esc(p["date"])}: +{esc(added)} — '
            f'{homes_text(p["homes"])} homes</title>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5"/>'
            # A date whose neighbor would print over it stays in the tooltip.
            + ("" if i + 1 < len(pts) and X(pts[i + 1]["date"]) - x < 48 else
               f'<text class="axis" x="{x:.1f}" y="{h - 12}" text-anchor="middle">'
               f'{dt.date.fromisoformat(p["date"]):%b %-d}</text>') + '</g>')
    end = pts[-1]
    # Beside the last point where there's room; on a phone, above it.
    ex, ey, anchor = (xe, Y(end["homes"]) - 34, "end") if narrow else (xe + 10, Y(end["homes"]), "start")
    label = (f'<text class="end" x="{ex:.1f}" y="{ey:.1f}" dy="0.35em" text-anchor="{anchor}">'
             f'{homes_text(end["homes"])}</text>'
             f'<text class="axis" x="{ex:.1f}" y="{ey + 18:.1f}" dy="0.35em" text-anchor="{anchor}">'
             f'homes today</text>')
    return (f'<svg class="timeline" viewBox="0 0 {w} {h}" role="img" aria-label="Homes '
            f'with an observed-record source over time, reaching {homes_text(end["homes"])}">'
            + "".join(grid) + f'<path class="area" d="{"".join(area)}"/>'
            f'<path class="line" d="{"".join(path)}"/>' + "".join(marks) + label + "</svg>")


def dumbbells(rows: list[dict], lo_key: str, hi_key: str, unit_note: str,
              better_high: bool, narrow: bool = False) -> str:
    """Baseline → with-assessor, one row per measured jurisdiction."""
    row_h, plot_w, pad_r = 46, 320, 30
    # Sized to the longest label rather than fixed: a fixed 180 px cut "Chesterfield
    # and Richmond, VA" down to "sterfield and Richmond, VA" once every adapter had
    # a measurement. About 7.4 px a character at the 14 px label size, plus the gap.
    longest = max((len(r["label"]) for r in rows), default=0)
    label_w = max(180, int(7.4 * longest) + 16)
    if narrow:   # each name on its own line above its dots
        row_h, label_w, plot_w, pad_r = 70, 18, 318, 22
    w = label_w + plot_w + pad_r
    h = len(rows) * row_h + 38

    def X(v):
        return label_w + plot_w * v / 100.0

    out = []
    for t in (0, 25, 50, 75, 100):
        out.append(f'<line class="grid" x1="{X(t):.1f}" x2="{X(t):.1f}" y1="0" '
                   f'y2="{h - 26}"/><text class="axis" x="{X(t):.1f}" y="{h - 8}" '
                   f'text-anchor="middle">{t}%</text>')
    for i, r in enumerate(rows):
        y = i * row_h + row_h / 2 + (18 if narrow else 8)
        lx, ly, anchor = (0, y - 36, "start") if narrow else (label_w - 12, y, "end")
        a, b = r[lo_key], r[hi_key]
        if a is None or b is None:
            continue
        out.append(
            f'<g><title>{esc(r["label"])}: {a:.1f}% modeled → {b:.1f}% with the '
            f'assessor record ({esc(unit_note)})</title>'
            f'<text class="lbl" x="{lx}" y="{ly:.1f}" dy="0.35em" '
            f'text-anchor="{anchor}">{esc(r["label"])}</text>'
            f'<line class="link" x1="{X(a):.1f}" x2="{X(b):.1f}" y1="{y:.1f}" y2="{y:.1f}"/>'
            f'<circle class="base" cx="{X(a):.1f}" cy="{y:.1f}" r="6"/>'
            f'<circle class="obs" cx="{X(b):.1f}" cy="{y:.1f}" r="7"/>'
            # Both ends labeled above their dots, so a falling value (fewer wrong
            # grades is the good direction) never runs into the row label.
            f'<text class="axis" x="{X(a):.1f}" y="{y - 12:.1f}" '
            f'text-anchor="middle">{a:.0f}%</text>'
            f'<text class="val" x="{X(b):.1f}" y="{y - 12:.1f}" '
            f'text-anchor="middle">{b:.0f}%</text></g>')
    return (f'<svg class="dumbbell" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{esc(unit_note)}, modeled versus with the assessor record">'
            + "".join(out) + "</svg>")


# ── the page ───────────────────────────────────────────────────────────────────


def county_css(m: dict) -> str:
    """One selector list per tier, coloring each covered county on the map."""
    by_tier: dict[int, list[str]] = {1: [], 2: [], 3: []}
    for r in m["adapters"]:
        by_tier[r["depth"]].extend(f"#c{f}" for f in r["counties"])
    # A county too small to see at this scale (the District, Manhattan) carries a
    # dot in the map asset; it is shown, in its tier's color, only when covered.
    dots = {t: [f"#d{sel[2:]}" for sel in sels] for t, sels in by_tier.items()}
    return "\n".join(
        ",".join(f"#covmap {s}" for s in sorted(sels + dots[tier]))
        + f"{{fill:var(--tier-{tier})}}" for tier, sels in by_tier.items() if sels) + \
        "\n" + ",".join(f"#covmap {d}" for t in dots for d in sorted(dots[t])) + \
        "{display:inline}"


# The same fields as they read mid-sentence ("Observed: year built, floor area").
# Spelled out rather than lowercased from FIELD_LABELS, so a label with an acronym
# in it can never come out as "hvac".
FIELD_PHRASES = {
    "year_built": "year built", "sqft": "floor area", "stories": "stories",
    "construction": "wall", "foundation": "foundation", "condition": "condition",
}


def observed_phrase(fields) -> str:
    """"Year built, floor area, stories" — what a source supplies, as one phrase."""
    text = ", ".join(FIELD_PHRASES[f] for f in fields)
    return text[:1].upper() + text[1:]


def tooltip_data(m: dict) -> str:
    """What the map's tooltip needs, keyed small: county → adapter, homes."""
    adapters = {r["key"]: {"n": r["short"], "f": observed_phrase(r["fields"]),
                           "h": r["homes"], "d": r["depth"]}
                for r in m["adapters"]}
    counties = {}
    for r in m["adapters"]:
        for f in r["counties"]:
            counties[f] = [r["key"], m["units"].get(f)]
    # Every state, not just the covered ones: an uncovered county gets a tooltip too,
    # and "Cumberland" alone does not say which of the eight Cumberland Counties.
    return json.dumps({"a": adapters, "c": counties, "s": STATE_FIPS_TO_USPS},
                      separators=(",", ":"), sort_keys=True)


def field_matrix(m: dict) -> str:
    head = "".join(f"<th scope=\"col\">{esc(FIELD_LABELS[f])}</th>" for f in FIELDS)
    body = []
    for r in m["adapters"]:
        cells = "".join(
            '<td class="yes" aria-label="yes"><span class="dot"></span></td>'
            if f in r["fields"] else '<td class="no" aria-label="no">–</td>'
            for f in FIELDS)
        body.append(f'<tr><th scope="row">{esc(r["name"])}</th>{cells}</tr>')
    return (f'<div class="table-scroll"><table class="data-table matrix"><thead><tr>'
            f'<th scope="col">Source</th>{head}</tr></thead><tbody>{"".join(body)}'
            f'</tbody></table></div>')


def verification_table(m: dict) -> str:
    body = []
    for r in m["adapters"]:
        if "measured" in r:
            v = r["measured"]
            n, res, wrong = v["sample"], v["resolved_pct"], v["wrong"]
            how = '<a href="accuracy.html#{0}">measured benchmark</a>'.format(
                esc(v["jurisdiction"]))
        else:
            v = r["verified"]
            n, wrong = v["sample"], v["wrong"]
            res = 100.0 * v["resolved"] / v["sample"] if v["sample"] else None
            how = "random-sample check"
        meter = (f'<span class="meter" aria-hidden="true"><span style="width:{res:.0f}%">'
                 f'</span></span>' if res is not None else "")
        note = (v.get("note") if isinstance(v, dict) else None) or ""
        wrong_cell = "—" if wrong is None else str(wrong)
        if note:
            wrong_cell += f'<span class="fn">{esc(note)}</span>'
        body.append(
            f'<tr><th scope="row">{esc(r["name"])}</th><td>{n}</td>'
            f'<td class="res">{meter}<span>{pct(res, 0)}</span></td>'
            f'<td>{wrong_cell}</td><td>{how}</td></tr>')
    return ('<div class="table-scroll"><table class="data-table verify"><thead><tr>'
            '<th scope="col">Source</th><th scope="col">Homes sampled</th>'
            '<th scope="col">Answered with an observed record</th>'
            '<th scope="col">Wrong parcel</th><th scope="col">How</th></tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def county_lists(m: dict) -> str:
    """Every covered county, by source — the map's county detail in a form a
    keyboard or a screen reader can reach. Making 3,142 map paths tab stops would
    be worse than useless; a list is the accessible equivalent."""
    names = county_names()
    out = []
    for r in m["adapters"]:
        items = []
        for f in r["counties"]:
            # Listed at the grain the housing counts exist at. Connecticut is
            # registered under both its legacy counties and its planning regions;
            # only the regions carry ACS counts, so only they are listed, and the
            # state is not shown twice.
            homes = m["units"].get(f)
            if not homes:
                continue
            name = names.get(f) or CT_REGIONS.get(f) or f
            items.append((f"{name}, {usps_for_fips(f[:2]) or f[:2]}",
                          f" — {homes_text(homes)} homes"))
        items.sort()
        lis = "".join(f"<li>{esc(n)}{esc(t)}</li>" for n, t in items)
        noun = "county" if len(items) == 1 else "counties"
        if r["key"] == "ct":
            noun = "planning regions"
        out.append(f'<details><summary>{esc(r["name"])} &middot; {len(items)} '
                   f'{noun}</summary><ul class="counties">{lis}</ul></details>')
    return "".join(out)


def measured_rows(m: dict) -> list[dict]:
    rows = []
    for r in m["adapters"]:
        if "measured" in r:
            v = r["measured"]
            rows.append({"label": r["short"], **v})
            for c in r.get("measured_children", []):
                rows.append({"label": "DC condominiums" if r["key"] == "dc" else r["short"] + " condos", "grade_base": None,
                             "grade_adapter": None, **c})
    return rows


_STYLE = """
.cov { --tier-0:#cfdcc6; --tier-1:#8ab8d3; --tier-2:#3f7fae; --tier-3:#1d3461;
  --series:#2a6b9c; --series-soft:rgba(42,107,156,.16); --base:#94988c;
  --grid:#b9c7b1; --ink:#1a2440; --ink-2:#525d6e; --surface:#fffdf9; }
@media (prefers-color-scheme: dark) {
  .cov { --tier-0:#2b3b63; --tier-1:#3f7fae; --tier-2:#8ab8d3; --tier-3:#f8d48a;
    --series:#5ea3cf; --series-soft:rgba(94,163,207,.2); --base:#7d88a3;
    --grid:#35456f; --ink:#e9ecf5; --ink-2:#a9b4cc; --surface:#111a35; }
}
.cov .card { background: none; border: 0; padding: 0; margin: 4rem 0 0; }
.cov .card h2 { margin-bottom: .5rem; }
.cov .card .sub { max-width: 68ch; margin-bottom: 1.1rem; }
.cov svg text { fill: var(--ink); font-size: 14px; font-family: inherit; }
.cov svg .axis { fill: var(--ink-2); font-size: 12px; }
.cov svg .grid { stroke: var(--grid); stroke-width: 1; }
.cov .share { width: 100%; height: 28px; display: block; }
.cov .share .track { fill: var(--tier-0); }
.cov .share .seg { fill: var(--series); }
.cov .share-cap { display: flex; justify-content: space-between; color: var(--ink-2);
  font-size: .85rem; margin-top: .35rem; }
.cov .map-wrap { position: relative; }
.cov #covmap svg { width: 100%; height: auto; display: block; }
.cov #covmap .c { fill: var(--tier-0); stroke: var(--surface); stroke-width: .35; }
.cov #covmap .s { fill: none; stroke: var(--surface); stroke-width: 1.2; pointer-events: none; }
.cov #covmap .c:hover, .cov #covmap .c.hl { stroke: var(--ink); stroke-width: 1; }
.cov .legend { display: flex; flex-wrap: wrap; gap: .4rem 1.1rem; font-size: .85rem;
  color: var(--ink-2); margin-top: .6rem; }
.cov .legend span::before { content: ""; display: inline-block; width: .85rem; height: .85rem;
  border: 1px solid var(--ink); margin-right: .4rem; vertical-align: -2px; background: var(--sw); }
.cov .tip { position: absolute; pointer-events: none; background: var(--surface); color: var(--ink);
  border: 2px solid var(--line); padding: .55rem .7rem; font-size: .85rem;
  width: max-content;
  max-width: min(17rem, calc(100% - 16px)); line-height: 1.4; display: none; z-index: 5; }
.cov .tip .t { display: block; font-weight: 700; font-size: .95rem; margin-bottom: .2rem; }
.cov .tip .l { display: block; color: var(--ink-2); }
.cov .tip .l b { color: var(--ink); font-weight: 600; }
.cov .bars { width: 100%; height: auto; }
.cov .bars .bar { fill: var(--series); }
.cov .bars .hit { fill: transparent; }
.cov .bars .bar-row:hover .hit, .cov .bars .bar-row:focus .hit { fill: var(--series-soft); }
.cov .bars .bar-row:focus { outline: none; }
.cov .bars .val { fill: var(--ink-2); font-variant-numeric: tabular-nums; }
.cov .timeline { width: 100%; height: auto; }
.cov .timeline .line { fill: none; stroke: var(--series); stroke-width: 2; }
.cov .timeline .area { fill: var(--series-soft); }
.cov .timeline circle { fill: var(--series); stroke: var(--surface); stroke-width: 2; }
.cov .timeline .end { font-weight: 700; font-size: 16px; }
.cov .dumbbell { width: 100%; height: auto; }
.cov .dumbbell .link { stroke: var(--grid); stroke-width: 4; stroke-linecap: round; }
.cov .dumbbell .base { fill: var(--base); stroke: var(--surface); stroke-width: 2; }
.cov .dumbbell .obs { fill: var(--series); stroke: var(--surface); stroke-width: 2; }
.cov .dumbbell .val { font-weight: 600; font-variant-numeric: tabular-nums; }
.cov .key { display: flex; gap: 1.1rem; font-size: .85rem; color: var(--ink-2); margin: .25rem 0 .5rem; }
.cov .key i { display: inline-block; width: .8rem; height: .8rem; border-radius: 50%;
  margin-right: .35rem; vertical-align: -1px; background: var(--k); }
.cov .two { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
.cov svg.narrow { display: none; }
@media (max-width: 760px) { .cov .two { grid-template-columns: minmax(0, 1fr); } }
/* Shrunk to a phone the wide charts' labels are unreadable, so phones get their own drawing. */
@media (max-width: 600px) { .cov svg.wide { display: none; } .cov svg.narrow { display: block; max-width: 30rem; } }
.cov .matrix td, .cov .matrix th { text-align: center; }
.cov .matrix th[scope=row], .cov .verify th[scope=row] { text-align: left; font-weight: 600; }
.cov .matrix .dot { display: inline-block; width: .7rem; height: .7rem; border-radius: 50%;
  background: var(--series); }
.cov .matrix .no { color: var(--ink-2); }
.cov .verify td { font-variant-numeric: tabular-nums; }
.cov .verify .res { white-space: nowrap; }
.cov .verify .fn { display: block; color: var(--ink-2); font-size: .8rem; line-height: 1.35;
  margin-top: .2rem; max-width: 22rem; }
.cov .meter { display: inline-block; width: 5rem; height: .5rem; border-radius: 3px;
  background: var(--tier-0); margin-right: .5rem; vertical-align: middle; overflow: hidden; }
.cov .meter span { display: block; height: 100%; background: var(--series); border-radius: 3px; }
.cov .bars .bar-row.dim .bar { opacity: .35; }
.cov .data-table tbody th { text-transform: none; letter-spacing: normal; background: none;
  color: var(--ink); font-size: .95rem; border-bottom: 1px solid var(--border); }
.cov #covmap .dot { display: none; stroke: var(--surface); stroke-width: 1.2; }
.cov details { border-top: 1px solid var(--border); padding: .45rem 0; }
.cov details summary { cursor: pointer; font-weight: 600; }
.cov .counties { columns: 3 13rem; margin: .5rem 0 .25rem 1.1rem; font-size: .9rem;
  color: var(--ink-2); }
.cov .notes li { margin: .4rem 0 .4rem 1.1rem; }
.cov .fine { opacity: .85; font-size: .85rem; }
"""

_SCRIPT = """
// Where the map tooltip goes, as a pure function so it can be tested. (px, py) is
// the pointer and b the visible part of the tooltip's container, both in the
// coordinates its left/top are measured in. A pointer gets the tooltip below and
// to the right, flipped when that runs out of room; a finger covers what is below
// it, so a tap gets it centered above, dropped below only when there is no room.
// Either way it is then clamped inside b, so no part of it is off screen.
function tipPosition(px, py, w, h, b, touch) {
  var pad = 8, gap = 14;
  var x = touch ? px - w / 2 : px + gap;
  if (!touch && x + w > b.right - pad) x = px - w - gap;
  x = Math.max(b.left + pad, Math.min(x, b.right - w - pad));
  var y = touch ? py - h - gap : py + gap;
  if (touch ? y < b.top + pad : y + h > b.bottom - pad) {
    y = touch ? py + gap + 10 : py - h - gap;
  }
  y = Math.max(b.top + pad, Math.min(y, b.bottom - h - pad));
  return {x: x, y: y};
}
(function () {
  var holder = document.getElementById('covmap');
  var tip = document.getElementById('covtip');
  var data = JSON.parse(document.getElementById('coverage-data').textContent);
  function fmt(n) { return n == null ? '' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' million'
    : Math.round(n).toLocaleString('en-US'); }
  function highlight(key) {
    var on = holder.querySelectorAll('.c.hl');
    for (var i = 0; i < on.length; i++) on[i].classList.remove('hl');
    if (!key) return;
    for (var f in data.c) if (data.c[f][0] === key) {
      ['c', 'd'].forEach(function (p) {
        var el = document.getElementById(p + f); if (el) el.classList.add('hl'); });
    }
  }
  function line(cls, text, lead) {
    var s = document.createElement('span'); s.className = cls;
    if (lead) { var b = document.createElement('b'); b.textContent = lead; s.appendChild(b);
      s.appendChild(document.createTextNode(' ')); }
    s.appendChild(document.createTextNode(text));
    return s;
  }
  var shown = null;
  function hide() { tip.style.display = 'none'; shown = null; }
  // Where the tooltip may go, in the coordinates its left/top are measured in: the
  // part of its own container that is on screen. It was measured from the map,
  // which sits below the card's heading, so it landed a heading's height from the
  // pointer; and nothing kept it inside the card or the screen.
  // Where the tooltip may go, in the coordinates its left/top are measured in. It
  // was measured from the map, which sits below the card's heading, so it landed
  // a heading's height from the pointer; and nothing kept it in view.
  //
  // Across, it stays inside both the card and the screen. Down, only the screen
  // counts: a card scrolled almost out of view leaves no room for the tooltip
  // inside its visible part, and on screen is what matters. The screen is the
  // visual viewport where there is one, so a pinch-zoomed phone clamps to what is
  // actually visible, and it starts below the site's pinned nav bar.
  var nav = document.querySelector('nav');
  var navPinned = nav && /fixed|sticky/.test(getComputedStyle(nav).position);
  function visibleBounds(parent) {
    var pb = parent.getBoundingClientRect();
    var ox = pb.left + parent.clientLeft, oy = pb.top + parent.clientTop;
    var de = document.documentElement, vv = window.visualViewport;
    var sl = vv ? vv.offsetLeft : 0, st = vv ? vv.offsetTop : 0;
    var sr = sl + (vv ? vv.width : de.clientWidth), sb = st + (vv ? vv.height : de.clientHeight);
    if (navPinned) st = Math.max(st, nav.getBoundingClientRect().bottom);
    return {ox: ox, oy: oy,
            left: Math.max(0, sl - ox), right: Math.min(parent.clientWidth, sr - ox),
            top: st - oy, bottom: sb - oy};
  }
  function place(evt, touch) {
    var b = visibleBounds(tip.offsetParent || holder);
    var pos = tipPosition(evt.clientX - b.ox, evt.clientY - b.oy,
                          tip.offsetWidth, tip.offsetHeight, b, touch);
    tip.style.left = pos.x + 'px'; tip.style.top = pos.y + 'px';
  }
  function show(evt, el, touch) {
    if (shown !== el) {
      var f = el.id.slice(1), hit = data.c[f], name = el.getAttribute('data-n') || '';
      var st = data.s[f.slice(0, 2)];
      tip.textContent = '';
      tip.appendChild(line('t', st ? name + ', ' + st : name));
      if (hit) {
        var a = data.a[hit[0]];
        tip.appendChild(line('l', a.n, 'Source:'));
        tip.appendChild(line('l', a.f, 'Observed:'));
        if (hit[1]) tip.appendChild(line('l', fmt(hit[1]) + ' homes'));
      } else {
        tip.appendChild(line('l', 'No assessor source yet; building data is modeled.'));
      }
      tip.style.display = 'block';
      shown = el;
    }
    place(evt, touch);
  }
  fetch('coverage-map.svg').then(function (r) { return r.ok ? r.text() : ''; }).then(function (svg) {
    if (!svg) return;
    holder.innerHTML = svg;
    var lastType = 'mouse';
    function county(e) { return e.target.closest ? e.target.closest('.c') : null; }
    holder.addEventListener('pointerdown', function (e) { lastType = e.pointerType || 'mouse'; });
    // Hover for a mouse or a hovering pen; a finger has no hover, so it taps.
    holder.addEventListener('pointermove', function (e) {
      if (e.pointerType === 'touch') return;
      lastType = e.pointerType || 'mouse';
      var el = county(e);
      if (el) show(e, el, false); else hide();
    });
    holder.addEventListener('mouseleave', function () { if (lastType !== 'touch') hide(); });
    // A tap shows the county until the next tap; there is no hover to end it.
    holder.addEventListener('click', function (e) {
      var el = county(e);
      if (el) show(e, el, lastType === 'touch'); else hide();
    });
    // pointerdown, not click: iOS Safari sends no click for a tap on plain text, so
    // a tap beside the map would never have closed the tooltip.
    document.addEventListener('pointerdown', function (e) {
      if (!holder.contains(e.target)) hide();
    });
    // Any scroll moves the map under a tooltip placed for where it was. A wheel
    // scroll fires no pointermove, so for a mouse the next move puts it back.
    window.addEventListener('scroll', hide, {passive: true});
    // Close on a real change of width (a phone turned on its side), not on every
    // resize: iOS fires one when its toolbar slides back in, which a tap near the
    // bottom of the screen causes, and the tooltip vanished as it appeared.
    var lastWidth = document.documentElement.clientWidth;
    window.addEventListener('resize', function () {
      var w = document.documentElement.clientWidth;
      if (w !== lastWidth) { lastWidth = w; hide(); }
    });
    // Panning or zooming a pinch-zoomed page moves the visible area out from under
    // the tooltip, and fires no window scroll.
    if (window.visualViewport) {
      window.visualViewport.addEventListener('scroll', function () {
        if (lastType === 'touch') hide(); });
    }
  }).catch(function () {});
  var rows = document.querySelectorAll('.bar-row');
  for (var i = 0; i < rows.length; i++) (function (row) {
    var key = row.getAttribute('data-adapter');
    function on() { highlight(key);
      for (var j = 0; j < rows.length; j++) rows[j].classList.toggle('dim', rows[j] !== row); }
    function off() { highlight(null); for (var j = 0; j < rows.length; j++) rows[j].classList.remove('dim'); }
    row.addEventListener('mouseenter', on); row.addEventListener('focus', on);
    row.addEventListener('mouseleave', off); row.addEventListener('blur', off);
  })(rows[i]);
})();
"""

def render(m: dict) -> str:
    measured = measured_rows(m)
    newest = max(r["since"] for r in m["adapters"])
    tier_counts = {t: sum(r["homes"] for r in m["adapters"] if r["depth"] == t)
                   for t in (1, 2, 3)}
    legend = "".join(
        f'<span style="--sw:var(--tier-{t})">{esc(TIER_LABELS[t])} '
        f'({homes_text(tier_counts[t])} homes)</span>' for t in (3, 2, 1) if tier_counts[t])
    legend += '<span style="--sw:var(--tier-0)">Modeled only</span>'
    yb = both(dumbbells, measured, "yb10_base", "yb10_adapter",
                   "year built within ±10 years of the assessor's", True)
    grade_rows = [r for r in measured if r.get("grade_base") is not None]
    gr = both(dumbbells, grade_rows, "grade_base", "grade_adapter",
                   "building grade differs from the true attributes' grade", False)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Coverage &mdash; Housing Nutrition Label</title>
<meta name="description" content="Where the Housing Nutrition Label reads an observed building record from the assessor instead of a modeled one: {homes_text(m['total'])} homes across {len(m['adapters'])} sources.">
<link rel="canonical" href="https://housinglabel.dev/coverage.html">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Housing Nutrition Label">
<meta property="og:title" content="Coverage &mdash; Housing Nutrition Label">
<meta property="og:description" content="Where the Housing Nutrition Label reads an observed building record from the assessor instead of a modeled one: {homes_text(m['total'])} homes across {len(m['adapters'])} sources.">
<meta property="og:image" content="https://housinglabel.dev/img/share.png">
<meta property="og:image:alt" content="A row of colorful houses under the words Housing Nutrition Label.">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="favicon.svg" type="image/svg+xml" sizes="any">
<link rel="icon" href="favicon.ico" type="image/x-icon" sizes="any">
<link rel="apple-touch-icon" href="apple-touch-icon.png" sizes="180x180">
<meta name="theme-color" content="#1d3461">
<link rel="stylesheet" href="style.css">
<style>{_STYLE}
{county_css(m)}
</style>
</head><body class="cov sky-sage">
<!-- GENERATED by scripts/build_coverage.py — do not edit by hand. -->
<a href="#main" class="skip-link">Skip to content</a>
{nav_html("coverage.html")}
<main id="main">
<header class="sky masthead"><h1>Where the label reads the assessor&rsquo;s record</h1></header>
<div class="report">
<p class="lede">Everywhere, the label <em>models</em> a building from national data: a
structure inventory and the census tract's year-built distribution. Where a county or
state publishes its assessment roll, the label reads what the assessor
<em>observed</em> instead &mdash; the actual year built, floor area and, in some places,
stories, walls, foundation and condition. Today that covers
<strong>{homes_text(m['total'])} homes</strong>, {m['share_pct']:.1f}% of all US housing units, from {len(m['adapters'])} sources
queried live in {m['counties']:,} counties across {m['states']} states and DC.</p>

<div class="card">
  <h2>Share of US homes</h2>
  <p class="sub">Each segment is one source, sized by the housing units in the counties it answers for. Hover a segment for its name.</p>
  {share_bar(m)}
  <div class="share-cap"><span>{homes_text(m['total'])} covered</span><span>{homes_text(m['national'])} US housing units</span></div>
</div>

<div class="card map-wrap">
  <h2>Counties with an observed record source</h2>
  <p class="sub">The key shows how much of the building comes from the record. Hover or tap a county for what its assessor supplies; hover a source in the chart below to find its counties.</p>
  <div id="covmap" role="img" aria-label="Map of US counties shaded by how much of the building record the assessor supplies; the same detail is listed under Counties covered"><noscript><p>The interactive map needs JavaScript; the tables below carry the same information.</p></noscript></div>
  <div class="tip" id="covtip" role="tooltip"></div>
  <div class="legend">{legend}</div>
  <p class="sub" style="margin-top:.6rem">Every covered county is also listed, by source, under <a href="#county-list">Counties covered</a>.</p>
</div>

<div class="card">
  <h2>Homes covered, by source</h2>
  <p class="sub">ACS housing units in each source's counties.</p>
  {both(homes_bars, m)}
</div>

<div class="card">
  <h2>How coverage has grown</h2>
  <p class="sub">Homes reachable by an assessor source, by the date each one landed in the label.</p>
  {both(timeline_chart, m)}
</div>

<div class="card">
  <h2>What each source supplies</h2>
  <p class="sub">A field is only ever reported when the record unambiguously describes the home being scored &mdash; a tower's total floor area is never passed off as one condo's.</p>
  {field_matrix(m)}
</div>

<div class="card">
  <h2>Does the record make the label more accurate?</h2>
  <p class="sub">Measured where a benchmark exists: homes drawn at random, scored from the address alone, and compared with the assessor's record for that home. Cook County's and DC's references are built from the assessor's tables independently of the adapter; the others are the county's record as the adapter reads it at the parcel itself. <a href="accuracy.html">Full methodology and caveats</a>.</p>
  <div class="key"><span><i style="--k:var(--base)"></i>Modeled</span><span><i style="--k:var(--series)"></i>With the assessor record</span></div>
  <div class="two">
    <div><h3>Year built within ±10 years</h3>{yb}</div>
    <div><h3>Building grade a reader sees is wrong</h3>{gr}</div>
  </div>
</div>

<div class="card">
  <h2>Is the right house found?</h2>
  <p class="sub">The dangerous failure is not a missing record but a neighbor's record shown as yours. Every source is checked end to end: homes drawn at random from the source itself, geocoded exactly as the label does, then looked up. When the address and the parcel do not agree, the label declines to guess and keeps its modeled value.</p>
  {verification_table(m)}
</div>

<div class="card" id="county-list">
  <h2>Counties covered</h2>
  <p class="sub">The map's county detail as a list, with ACS housing units per county.</p>
  {county_lists(m)}
</div>

<div class="card">
  <h2>What this page does and does not say</h2>
  <ul class="notes">
    <li><strong>A source is not a guarantee.</strong> Inside a covered county the label still falls back to its modeled values when the address cannot be matched to exactly one parcel, when the record omits a field, or when the assessor's service is slow. The "answered" rates above are the realistic share.</li>
    <li><strong>Serving is not measuring.</strong> Only the jurisdictions on the <a href="accuracy.html">accuracy page</a> carry measured accuracy figures. The others carry a verification run that checks the right parcel is found, which is a narrower claim.</li>
    <li><strong>Homes are ACS housing units</strong> in each source's counties, the same table the label uses for its year-built fallback. Some sources do not answer for every home in those counties (New York State's public layer, for instance, covers only the counties that opted in, and it is mapped that way).</li>
    <li><strong>Nothing is bundled.</strong> Every record is queried live from the publisher and cached briefly; owner names, mailing addresses and sale prices are never requested.</li>
    <li>What you enter on the label always wins over the assessor, and the assessor wins over the model.</li>
  </ul>
</div>

<p class="fine">{esc(DISCLAIMER)}</p>
<p class="fine">Generated from the adapter registry; newest source added {newest}. Regenerate with <code>python scripts/build_coverage.py --write</code>. County boundaries: US Census Bureau cartographic boundary files via us-atlas.</p>
</div>
</main>
<footer>
  <p>Housing Nutrition Label&trade; &middot;
  <a href="https://github.com/compbiolover/housing-nutrition-label/blob/main/LICENSE">PolyForm Shield 1.0.0</a> &middot;
  <a href="https://github.com/compbiolover/housing-nutrition-label">GitHub</a>
  <span class="tm-notice">Housing Nutrition Label&trade; and HousingLabel.dev are trademarks of Andrew Willems &middot;
  <a href="https://github.com/compbiolover/housing-nutrition-label/blob/main/TRADEMARKS.md">trademark policy</a></span></p>
</footer>
<script type="application/json" id="coverage-data">{tooltip_data(m)}</script>
<script>{_SCRIPT}</script>
<script src="nav.js"></script>
</body></html>
"""


# ── the map asset ──────────────────────────────────────────────────────────────


def draw_map(topo: dict) -> str:
    """Every county as ``<path id="c<FIPS>">``, plus state borders, from TopoJSON."""
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def line(pts, close):
        px, py = round(pts[0][0], 1), round(pts[0][1], 1)
        segs = []
        for x, y in pts[1:]:
            x, y = round(x, 1), round(y, 1)
            dx, dy = round(x - px, 1), round(y - py, 1)
            if dx or dy:
                segs.append(f"{dx:g} {dy:g}".replace(" -", "-"))
                px, py = x, y
        if not segs:
            return ""    # a ring or arc smaller than the drawing's 0.1 px precision
        return f"M{round(pts[0][0], 1):g} {round(pts[0][1], 1):g}l" + " ".join(segs) + \
            ("z" if close else "")

    def ring(idx):
        pts = []
        for i in idx:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        return pts

    def geom_path(g):
        polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        return "".join(line(ring(r), True) for poly in polys for r in poly)

    counties, dots = [], []
    for g in topo["objects"]["counties"]["geometries"]:
        if g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        name = esc((g.get("properties") or {}).get("name", ""))
        counties.append(f'<path class="c" id="c{g["id"]}" data-n="{name}" d="{geom_path(g)}"/>')
        # Too small to find by eye or to hover: give it a dot the page can show.
        polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        pts = [p for poly in polys for r in poly for p in ring(r)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if (max(xs) - min(xs)) * (max(ys) - min(ys)) < 20:
            dots.append(f'<circle class="c dot" id="d{g["id"]}" data-n="{name}" '
                        f'cx="{(max(xs) + min(xs)) / 2:.1f}" cy="{(max(ys) + min(ys)) / 2:.1f}" r="4"/>')
    # State borders as a mesh: each arc once, so shared borders are not stroked twice.
    used = set()
    for g in topo["objects"]["states"]["geometries"]:
        polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        for poly in polys:
            for r in poly:
                used.update(i if i >= 0 else ~i for i in r)
    mesh = "".join(line(arcs[i], False) for i in sorted(used))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 975 610" '
            'role="img" aria-label="US counties">' + "".join(counties)
            + f'<path class="s" d="{mesh}"/>' + "".join(dots) + '</svg>\n')


def fetch_map() -> str:
    import requests
    r = requests.get(ATLAS_URL, timeout=60)
    r.raise_for_status()
    return draw_map(r.json())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="rewrite docs/coverage.html")
    g.add_argument("--check", action="store_true", help="exit 1 if the page is stale")
    g.add_argument("--map", action="store_true", help="redraw docs/coverage-map.svg")
    args = ap.parse_args()
    if args.map:
        MAP.write_text(fetch_map(), encoding="utf-8")
        print(f"wrote {MAP.relative_to(_ROOT)}")
        return 0
    page = render(model())
    if args.check:
        if not MAP.exists():
            print(f"{MAP.relative_to(_ROOT)} is missing; run --map", file=sys.stderr)
            return 1
        if not PAGE.exists() or PAGE.read_text(encoding="utf-8") != page:
            print("docs/coverage.html is out of date with the adapter registry.\n"
                  "Run: python scripts/build_coverage.py --write", file=sys.stderr)
            return 1
        return 0
    if args.write:
        PAGE.write_text(page, encoding="utf-8")
        print(f"wrote {PAGE.relative_to(_ROOT)}")
        return 0
    sys.stdout.write(page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
