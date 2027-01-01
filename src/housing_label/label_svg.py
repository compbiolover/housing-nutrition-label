#!/usr/bin/env python3
"""The printable sheet: the whole label as one page of vector, for paper.

``badge.py`` renders the label small enough to sit in somebody else's sidebar.
This renders the opposite artifact — every dimension, the two headline axes, the
running-cost line, and the full disclaimer, laid out on one US Letter page — for
the two things a reader does with a label once they care about the house: print
it, and put it in a file next to the inspection report.

Why a second renderer rather than screenshotting the page
---------------------------------------------------------
The web card is HTML, and HTML has no page. Everything about it that works on a
screen — a scrollable column, rows that open on tap, a dark theme, a layout that
reflows at 380px — is either meaningless or actively wrong once the thing is a
sheet of paper. So the two surfaces are drawn separately and constrained
differently:

* **The sheet has an edge.** Content is budgeted against ``PAGE_H`` and the rows
  run in two columns, so a 13-dimension label lands inside one page rather than
  breaking across two at whatever point the browser chose. Nothing is hidden to
  achieve that: the disclosure panels the screen hides behind a tap are the one
  thing left off, because their numbers are the API's own ``details`` and a page
  that carried all thirteen of them would be a booklet, not a label.
* **The sheet has no dark mode.** Paper is white and toner is expensive, so
  ``theme`` defaults to ``light`` here where the badge defaults to ``auto``.
  Dark is still available for an SVG that will be embedded in a dark document.
* **Color is never the only channel.** Every grade appears as a letter *and* a
  bar length *and* a number, so the sheet survives a grayscale printer, a fax,
  and a photocopy of a photocopy — the same rule the site follows for color
  blindness, which paper enforces far more often.

Drawn as text, not as paths
---------------------------
Every string is a real ``<text>`` element, so the sheet stays searchable,
selectable, and re-editable in Illustrator or Inkscape after it leaves here.
That costs the same thing it costs the badge: no web fonts and no text
measurement, so every element is positioned absolutely and long strings are
truncated or wrapped against an *estimated* advance width (``_ADVANCE``) that
deliberately over-estimates. A line that comes out short is a layout that
breathes; a line that comes out long is a layout that collides.

Two further constraints the badge doesn't have, both from print tooling:

* **No ``dominant-baseline``.** Browsers honor it; several print and design
  applications do not, and a grade letter that slides out of its chip in
  Illustrator is a broken document. Vertical centring here is arithmetic
  (``_center_baseline``) against the font size.
* **Physical units on the root.** ``width="8.5in"`` (with a px ``viewBox``)
  means the file imports and prints at true size instead of at whatever a
  consumer guesses 816 user units means.

Everything caller-supplied — the address, the location label, the caveats — goes
through ``_esc`` and a width cap, the same as in ``badge.py``: an SVG is a
document a browser will parse if it is ever opened directly.
"""

from __future__ import annotations

import math
import re

# badge.py is where the SVG primitives and the grade palette live; importing
# them (rather than restating them) is what keeps a printed grade the same
# color as the same grade on the site and on an embedder's page. The palette
# has a drift test against docs/label-core.js — see tests/test_badge.py — and
# that test protects this file for free.
from housing_label.badge import (
    FONT, GRADE_COLORS, GRADE_INK, HOME, THEME_NAMES, UNSCORED, UNSCORED_INK,
    WORDMARK, _esc, _ordinal, _theme_css,
)
from housing_label.confidence import year_built_display
from housing_label.legal import DISCLAIMER, DISCLAIMER_SHORT

# ── The page ─────────────────────────────────────────────────────────────────
# US Letter at the 96 px/in the SVG user unit is defined against. A4 is narrower
# (8.27in), so a Letter-width sheet scales down to fit it; the reverse — an A4
# sheet on Letter — would leave a margin nobody asked for on the wider paper.
PAGE_W = 816
PAGE_H = 1056
# 0.5in. Below this, consumer inkjets start clipping, and the sheet is meant to
# come out of whatever printer is in the house.
PAD = 48
COL = PAGE_W - 2 * PAD
# The frame sits on that margin and everything else sits inside the frame.
IN = PAD + 16
IN_W = COL - 32
GUTTER = 24
COL_W = (IN_W - GUTTER) / 2

# Estimated advance width as a fraction of the font size, per weight. There is no
# web font and no way to measure text, so these are deliberately generous: the
# system stack resolves to Segoe UI, Roboto, or SF depending on the machine, and
# the widest of those has to fit.
_ADVANCE = {400: 0.52, 600: 0.55, 700: 0.57, 800: 0.58, 900: 0.6}

# Mirrors GROUP_LABEL in docs/label-core.js. Context dimensions count in Overall but
# in neither headline grade (see simulate/dimensions.py), and the heading says so.
_SITE = "The site & environment"
_GROUPS = [
    ("construction", "The building itself", ""),
    ("location", _SITE, ""),
    ("context", "Neighborhood context", "Not counted in Building or Site; included in Overall"),
]
_AXES = [
    ("The building", "construction",
     "How it is built: envelope, materials, and how it stands up to hazards"),
    ("The site", "location", "What surrounds it: air, noise, water, hazards, and services"),
]

_CONF_RANK = {"low": 1, "moderate": 2, "high": 3}
_CONF_WORD = {"low": "Low", "moderate": "Moderate", "high": "High"}

# The mark (●/◐/○) that the web card pairs with its word is dropped here. At this
# size on paper the three are one dot of ink apart, and unlike a screen there is no
# zoom — so the sheet carries the word alone.
_WALL_LABELS = {
    "frame": "wood frame", "brick": "brick", "brick-frame": "brick veneer",
    "block": "concrete block", "icf": "ICF", "sip": "SIP", "steel": "steel frame",
    "stone": "stone", "vinyl": "vinyl-sided frame",
}


# ── Text metrics (estimated — see the module docstring) ──────────────────────
def _num(v) -> str:
    """Compact number for an attribute: 12.0 → 12, 12.50 → 12.5."""
    s = f"{float(v):.2f}".rstrip("0").rstrip(".")
    return s or "0"


def _text_w(text: str, size: float, weight: int = 400) -> float:
    return len(text) * size * _ADVANCE[weight]


def _fit(text, width: float, size: float, weight: int = 400) -> str:
    """One line, truncated with an ellipsis if it would overrun ``width``."""
    text = " ".join(str(text).split())
    if not text or _text_w(text, size, weight) <= width:
        return text
    keep = max(1, int(width / (size * _ADVANCE[weight])) - 1)
    return text[:keep].rstrip(" ,;:·") + "…"


def _wrap(text, width: float, size: float, weight: int = 400, max_lines: int = 2) -> list[str]:
    """Greedy word wrap to at most ``max_lines``; the overflow is ellipsized onto
    the last line rather than dropped, so a truncated caveat still reads as one."""
    words = " ".join(str(text).split()).split(" ")
    if words == [""]:
        return []
    lines, cur, i = [], "", 0
    while i < len(words):
        trial = words[i] if not cur else cur + " " + words[i]
        if not cur or _text_w(trial, size, weight) <= width:
            cur, i = trial, i + 1
            continue
        lines.append(cur)
        cur = ""
        if len(lines) == max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
        i = len(words)
    if i < len(words) and lines:
        lines[-1] = _fit(lines[-1] + " " + " ".join(words[i:]), width, size, weight)
    return lines


def _center_baseline(cy: float, size: float) -> float:
    """Baseline that visually centers a line of ``size`` on ``cy``.

    Not ``dominant-baseline="central"``: browsers honor that attribute, several
    print and design applications quietly ignore it, and a grade letter sitting
    outside its chip in Illustrator is a broken document. 0.355em is the usual
    cap-height/2 for the system stack.
    """
    return cy + size * 0.355


# ── Primitives ───────────────────────────────────────────────────────────────
def _t(x, y, text, size, *, fill="var(--tx)", weight=None, anchor=None,
       ls=None, raw=False) -> str:
    attrs = [f'x="{_num(x)}"', f'y="{_num(y)}"', f'font-size="{_num(size)}"', f'fill="{fill}"']
    if weight:
        attrs.append(f'font-weight="{weight}"')
    if anchor:
        attrs.append(f'text-anchor="{anchor}"')
    if ls is not None:
        attrs.append(f'letter-spacing="{_num(ls)}"')
    return f'<text {" ".join(attrs)}>{text if raw else _esc(text)}</text>'


def _rule(y, x=IN, w=IN_W, h=1, color="var(--hair)") -> str:
    """A hairline between rows, or (5 and 12 high, in ink) the bars between sections."""
    return (f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}" '
            f'fill="{color}"/>')


def _chip(x, y, w, h, grade: str, size: float) -> str:
    """A grade letter on its own colored field. Color and letter are read from
    the same value, so they cannot disagree — and the letter is what carries the
    grade when the sheet is photocopied in black and white."""
    bg = GRADE_COLORS.get(grade, UNSCORED)
    ink = GRADE_INK.get(grade, UNSCORED_INK)
    return (f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}" '
            f'rx="2" fill="{bg}"/>'
            + _t(x + w / 2, _center_baseline(y + h / 2, size), grade, size,
                 fill=ink, weight=700, anchor="middle"))


def _bar(x, y, w, h, score, grade: str) -> str:
    """Score bar: a track, and a fill in the grade's color as long as the score."""
    pct = 0.0 if score is None else max(0.0, min(100.0, float(score)))
    out = _rule(y, x, w, h, "var(--bd)")
    if pct > 0:
        out += _rule(y, x, w * pct / 100, h, GRADE_COLORS.get(grade, UNSCORED))
    return out


# ── Payload reading ──────────────────────────────────────────────────────────
def _grade_of(d: dict) -> str:
    """The grade the API sent, falling back to the score's own band — the same
    rule (and the same thresholds) as ``gradeOf`` in docs/label-core.js. Returns
    an em dash rather than inventing a letter for an unscored dimension."""
    g = str(d.get("national_grade") or "")
    if g in GRADE_COLORS:
        return g
    s = d.get("score")
    if not isinstance(s, (int, float)):
        return "—"
    return "A" if s >= 80 else "B" if s >= 60 else "C" if s >= 40 else "D" if s >= 20 else "F"


def _composite_confidence(payload: dict, kind: str | None = None):
    """Coverage-penalized composite confidence — the Python of
    ``compositeConfidence`` in docs/label-core.js, kept in step so the printed
    sheet and the screen it was printed from cannot report different data
    quality for the same house."""
    conf = payload.get("confidence") or {}
    # `kind` limits it to what one headline grade is built from; resilience feeds both.
    dims = [d for d in payload.get("dimensions") or []
            if not kind or d.get("kind") == kind or d.get("key") == "resilience"]
    n_total = len(dims)
    ranks, n_scored = [], 0
    for d in dims:
        if isinstance(d.get("score"), (int, float)):
            n_scored += 1
            r = _CONF_RANK.get(conf.get(d.get("key")))
            if r:
                ranks.append(r)
    if not ranks or not n_total:
        return None
    # int(x + 0.5), not round(): JS Math.round is half-up and Python's round is
    # half-to-even, and 2.5 is a reachable average of three tiers.
    avg = int(sum(ranks) / len(ranks) + 0.5)
    capped = min(avg, min(ranks) + 1)
    coverage, n_missing = n_scored / n_total, n_total - n_scored
    rank = 1 if coverage <= 1 / 3 else max(1, capped - 1) if n_missing >= 2 else capped
    return {"tier": ["low", "moderate", "high"][rank - 1],
            "n_scored": n_scored, "n_total": n_total}


def _r(v: float) -> int:
    """JS Math.round semantics (half up), so a printed dollar figure rounds the
    way the same figure rounded on screen."""
    return int(math.floor(v + 0.5))


def _annuity(years: int, rate: float) -> float:
    return years if rate == 0 else (1 - (1 + rate) ** -years) / rate


def _cost_pv(house: dict, comparable: dict, rate: float = 0.04):
    """Present value over a 30-year mortgage of the annual (energy + expected
    loss) gap against a comparable. Mirrors ``costPv`` in docs/label-core.js —
    tests/test_label_svg.py fails if that file's horizon or discount rate moves
    without this one following."""
    if not house or not comparable:
        return None
    e = house.get("annualEnergyCost") is not None and comparable.get("annualEnergyCost") is not None
    lo = house.get("expectedAnnualLoss") is not None and comparable.get("expectedAnnualLoss") is not None
    if not e and not lo:
        return None
    d = ((comparable["annualEnergyCost"] - house["annualEnergyCost"]) if e else 0) \
        + ((comparable["expectedAnnualLoss"] - house["expectedAnnualLoss"]) if lo else 0)
    return d * _annuity(30, rate)


def _round_money(v: float) -> float:
    a = abs(v)
    if a < 1000:
        return _r(v / 50) * 50
    mag = 10 ** (int(math.floor(math.log10(a))) - 1)
    return _r(v / mag) * mag


def _money(v: float) -> str:
    return "$" + f"{abs(_r(v)):,}"


# ── Sections ─────────────────────────────────────────────────────────────────
# Each takes the y its content starts at and returns the y the next one starts at.
# They follow renderCard() in docs/label-core.js, in the same order.
def _masthead(out: list, y: float) -> float:
    # textLength sets the width exactly whatever font the reader has; the size is
    # what an application that ignores the attribute falls back to.
    out.append(f'<text x="{IN}" y="{_num(y + 44)}" font-size="54" font-weight="900" '
               f'fill="var(--ink)" textLength="{IN_W}">Housing Nutrition Label™</text>')
    out.append(_rule(y + 56, color="var(--ink)"))
    return y + 64


def _build_line(payload: dict) -> str:
    """What the home is, with every value nobody observed marked as such. Mirrors
    ``buildSummary`` in docs/label-core.js."""
    house, info = payload.get("house") or {}, payload.get("building") or {}

    def mark(key: str) -> str:
        status = (info.get(key) or {}).get("status")
        return f" ({status})" if status in ("assumed", "estimated") else ""

    bits = []
    if house.get("construction"):
        bits.append(_WALL_LABELS.get(house["construction"], house["construction"])
                    + mark("construction"))
    yb = year_built_display(info)
    if yb:
        # An assumed year already says "(area typical)".
        bits.append(f"built {yb}" + ("" if "(" in yb else mark("year_built")))
    elif house.get("year_built"):
        bits.append(f'built {house["year_built"]}')
    if house.get("sqft") is not None:
        bits.append(f'{_r(house["sqft"]):,} sqft' + mark("sqft"))
    st = payload.get("structure") or {}
    if st.get("num_units") and st["num_units"] > 1:
        bits.append(f'{st["num_units"]}-unit building')
    return " · ".join(bits)


def _identity(out: list, payload: dict, address, y: float) -> float:
    """Which house this is, before anything about how good it is."""
    loc = payload.get("location") or {}
    house = payload.get("house") or {}
    heading = address or loc.get("label") or ""
    # Both halves or neither: a payload carrying one coordinate is a payload with
    # no location, and half a coordinate is not a heading.
    if not heading and house.get("lat") is not None and house.get("lon") is not None:
        heading = f'{house["lat"]}, {house["lon"]}'
    for line in _wrap(heading, IN_W, 21, 800, max_lines=2):
        out.append(_t(IN, y + 18, line, 21, weight=800, fill="var(--ink)"))
        y += 25
    meta = " · ".join(
        b for b in (loc.get("county_name"),
                    f'IECC {loc["climate_zone"]}' if loc.get("climate_zone") else None,
                    _build_line(payload)) if b)
    for line in _wrap(meta, IN_W, 12, max_lines=2):
        out.append(_t(IN, y + 13, line, 12, fill="var(--mu)"))
        y += 17
    return y + 8


def _axis_note(b: float | None, s: float | None) -> str:
    """Explain two headline grades that sit a band or more apart, describing each
    by its own rank. Mirrors axisNote() in docs/label-core.js."""
    if b is None or s is None or abs(_r(b - s)) < 20:
        return ""

    def side(v: float) -> str:
        return "above most" if _r(v) > 50 else "below most" if _r(v) < 50 else "in the middle"
    if side(b) == side(s):
        hi, lo = ("building", "site") if b > s else ("site", "building")
        return f"Both rank {side(b)}, but the {hi} ranks well above the {lo}."
    return f"The building ranks {side(b)}; the site ranks {side(s)}."


def _axis_pair(out: list, payload: dict, y: float) -> float:
    """The two headline grades, the biggest things on the sheet and the same size.
    A buyer asks two questions, not one, and the composite averages them away."""
    out.append(_rule(y, h=12, color="var(--ink)"))
    y += 12
    if all(payload.get(f"{k}_score") is None for _cap, k, _b in _AXES):
        return y
    right = IN + IN_W
    out.append(_t(right, y + 15, "Ranked against US homes", 11.5, weight=700,
                  fill="var(--ink)", anchor="end"))
    y += 21
    for cap, key, blurb in _AXES:
        score = payload.get(f"{key}_score")
        grade = payload.get(f"{key}_national_grade") or "—"
        out.append(_rule(y))
        out.append(_t(IN, y + 23, cap, 23, weight=900, fill="var(--ink)"))
        spread = payload.get(f"{key}_range") if score is not None else None
        if spread:
            blurb, grade = "A range, because the year built is a neighborhood typical", spread["grades"]
        out.append(_t(IN, y + 40, blurb, 11, fill="var(--mu)"))
        if score is None:
            out.append(_t(right - 54, y + 32, "Not scored", 17, weight=700,
                          fill="var(--mu)", anchor="end"))
        else:
            pct = _r(float(spread["high"] if spread else score))
            shown = f'{_r(float(spread["low"]))}–{pct}' if spread else str(pct)
            out.append(_t(right - 133, y + 36, shown, 32, weight=900,
                          fill="var(--ink)", anchor="end"))
            out.append(_t(right - 130, y + 36, f"{_ordinal(pct)} percentile", 11,
                          fill="var(--mu)", weight=600))
        out.append(_chip(right - 42, y + 5, 42, 42, grade, 18 if spread else 25))
        y += 52
    # Two grades that disagree are the point of splitting them, but a reader shown
    # "A" and "D" with no gloss assumes one of them is wrong.
    note = _axis_note(payload.get("construction_score"), payload.get("location_score"))
    if note:
        out.append(_rule(y))
        out.append(_t(IN, y + 16, note, 11.5))
        y += 23
    return y


def _confidence_line(out: list, payload: dict, y: float) -> float:
    """How Overall was built, and how solid the data under each headline grade is."""
    cc = _composite_confidence(payload)
    if not cc:
        return y
    quality = ", ".join(f'{name} {_CONF_WORD[c["tier"]]}' for name, c in (
        ("Building", _composite_confidence(payload, "construction")),
        ("Site", _composite_confidence(payload, "location"))) if c)
    n, total = cc["n_scored"], cc["n_total"]
    text = (f'The average of the {n} dimension{"" if n == 1 else "s"} we could score'
            + (f" here, out of {total}" if n != total else "") + f". Data quality: {quality}.")
    missing = [str(d.get("label") or d.get("key") or "") for d in payload.get("dimensions") or []
               if not isinstance(d.get("score"), (int, float))]
    if missing:
        text += f' Not scored: {", ".join(missing)}.'
    for line in _wrap(text, IN_W - 60, 11, max_lines=2):
        out.append(_t(IN, y + 11, line, 11, fill="var(--mu)"))
        y += 14
    return y


def _overall(out: list, payload: dict, y: float) -> float:
    """The composite, after the pair and smaller. "59.9" alone is not a quantity,
    so it carries its denominator and a line saying what it is an average of."""
    comp = payload.get("composite_score")
    grade = payload.get("composite_national_grade") or "—"
    shown = "N/A" if comp is None else f"{float(comp):.1f}"
    out.append(_rule(y))
    out.append(_t(IN, y + 20, "Overall", 16, weight=800, fill="var(--ink)"))
    out.append(_t(IN + 68, y + 20, shown, 16, weight=800, fill="var(--ink)"))
    if comp is not None:
        out.append(_t(IN + 71 + _text_w(shown, 16, 700), y + 20, "/100", 11, fill="var(--mu)",
                      weight=600))
    out.append(_chip(IN + IN_W - 34, y + 7, 34, 34, grade, 20))
    return max(_confidence_line(out, payload, y + 25), y + 41) + 8


def _caveats(out: list, payload: dict, y: float) -> float:
    """Caveats land above the numbers they qualify, the same order the card uses:
    a note that a row rests on a pilot cost model changes how that row is read,
    and a reader who meets it underneath thirteen rows has already read them."""
    for c in payload.get("caveats") or []:
        lines = _wrap(c, IN_W - 24, 11, max_lines=2)
        if not lines:
            continue
        h = 12 + 14 * len(lines)
        out.append(f'<rect x="{IN + 1}" y="{_num(y + 1)}" width="{IN_W - 2}" height="{_num(h - 2)}" '
                   f'fill="var(--note)" stroke="var(--ink)" stroke-width="2"/>')
        for i, line in enumerate(lines):
            out.append(_t(IN + 12, y + 17 + i * 14, line, 11))
        y += h + 8
    return y


def _cost_strip(out: list, payload: dict, y: float) -> float:
    """The running-cost headline, as a present value over a 30-year mortgage. The
    referent travels with the number: "$2,600 more" beside a house reads as a
    price difference unless it says what it is measured against."""
    house, base = payload.get("cost"), payload.get("baseline_cost")
    pv = _cost_pv(house, base)
    if pv is None:
        return y
    right = IN + IN_W
    label = (base or {}).get("label") or "a typical comparable here"
    out.append(_rule(y, h=5, color="var(--ink)"))
    out.append(_t(IN, y + 21, "Cost to run, over a 30-year mortgage", 11.5, weight=700,
                  fill="var(--ink)"))
    if abs(pv) < 1:
        head, than = "About the same to run", f"as {label}"
    else:
        word, color = ("less", "--less") if pv > 0 else ("more", "--more")
        head = (f'{_money(_round_money(pv))} <tspan fill="var({color})">{word}</tspan> to run')
        per_year = _r(abs(pv / _annuity(30, 0.04)) / 10) * 10
        than = f"than {label} — about {_money(per_year)} a year"
    out.append(_t(IN, y + 45, head, 23, weight=900, fill="var(--ink)", raw=True))
    monthly = (payload.get("metrics") or {}).get("est_monthly_energy_cost")
    if monthly is not None:
        out.append(_t(right, y + 45, f"Estimated energy bill: ${_r(monthly):,} a month", 11.5,
                      weight=700, fill="var(--ink)", anchor="end"))
    out.append(_t(IN, y + 62, _fit(than, IN_W, 11.5), 11.5))
    out.append(_t(IN, y + 77, "Counts energy bills and likely disaster losses only, not the "
                  "purchase price, property tax, or upkeep. In today’s dollars.", 10,
                  fill="var(--mu)"))
    return y + 88


def _rows_head(out: list, payload: dict, y: float) -> float:
    """What the rows are measured in, above the rows. Mirrors ``rowsHead``."""
    out.append(_rule(y, h=12, color="var(--ink)"))
    y += 12
    x = IN
    for g, span in (("A", "80+"), ("B", "60–79"), ("C", "40–59"), ("D", "20–39"), ("F", "0–19")):
        out.append(f'<rect x="{_num(x)}" y="{_num(y + 7)}" width="10" height="10" rx="2" '
                   f'fill="{GRADE_COLORS[g]}"/>')
        out.append(_t(x + 15, y + 16, f"{g} {span}", 11, fill="var(--mu)"))
        x += 70
    out.append(_t(IN + IN_W, y + 16, "Score out of 100", 11.5, weight=700, fill="var(--ink)",
                  anchor="end"))
    y += 24
    if any(payload.get(f"{k}_score") is not None for _c, k, _b in _AXES):
        out.append(_t(IN, y + 10, "The Building and Site grades above are ranks against US homes, so "
                      "rows graded C can still add up to a low rank.",
                      10, fill="var(--mu)"))
        y += 18
    return y


def _rank_text(d: dict, payload: dict) -> str:
    """"Beats N% of US homes" is a claim about this home, so only a figure for this
    home may make it. Mirrors ``rowPlace`` and ``rankText`` in docs/label-core.js."""
    p = d.get("national_percentile")
    if not isinstance(p, (int, float)):
        return ""
    p = _r(p)
    note = str((payload.get("location_notes") or {}).get(d.get("key")) or "")
    if not note or re.search(r"refined to this parcel|queried at this parcel", note, re.I):
        return f"Beats {min(p, 99)}% of US homes"
    if re.search(r"national-average", note, re.I):
        return "National average, not local data"
    for pattern, place in ((r"SDWIS record for", "Water utility figure"),
                           (r"\btract \d", "Neighborhood figure"),
                           (r"\bcounty \d", "County figure")):
        if re.search(pattern, note, re.I):
            return place + (": best possible nationally" if p >= 100 else f": beats {p}% nationally")
    return f"Beats {min(p, 99)}% of US homes"


def _dim_row(out: list, d: dict, payload: dict, x: float, y: float, air: float) -> float:
    """Name, number, and letter; the bar; then a caption with the rank spelled out,
    since "17th US" reads as a rank from the top when it means the opposite. ``air``
    is extra height for the row, when the page has some to give."""
    score, grade = d.get("score"), _grade_of(d)
    scored = isinstance(score, (int, float))
    out.append(_rule(y, x, COL_W))
    bottom, y = y + air, y + air * 0.4
    out.append(_t(x, y + 14, _fit(d.get("label") or d.get("key") or "", COL_W - 100, 12.5, 700),
                  12.5, weight=700))
    if scored:
        out.append(_t(x + COL_W - 24, y + 14, f"{float(score):.1f}", 12.5, weight=700, anchor="end"))
        out.append(_chip(x + COL_W - 18, y + 2, 18, 15, grade, 11))
        notes = [_rank_text(d, payload)]
    else:
        out.append(_t(x + COL_W, y + 14, "Not scored here", 11, fill="var(--mu)", anchor="end"))
        notes = ["No data for this address, so left out of Overall"]
    out.append(_bar(x, y + 19 + air * 0.2, COL_W, 6, score if scored else None, grade))
    tier = (payload.get("confidence") or {}).get(d.get("key"))
    if scored and tier in _CONF_WORD:
        notes.append(f"{_CONF_WORD[tier]} data")
    if scored and d.get("key") == "resilience":
        notes.append("Counts in both grades")
    y = bottom + 25 - air * 0.2
    for line in _wrap(" · ".join(n for n in notes if n), COL_W, 10, max_lines=2):
        out.append(_t(x, y + 10, line, 10, fill="var(--mu)"))
        y += 13
    return y + 2 + air * 0.2


def _dim_columns(out: list, payload: dict, y: float, air: float) -> float:
    """The thirteen rows, grouped the way a buyer's question splits: is the problem
    the house, or the block? One column on the web; two here, because a Letter page
    is as wide as two of those columns and not tall enough for one."""
    dims = payload.get("dimensions") or []
    groups = [(label, sub, [d for d in dims if d.get("kind") == kind])
              for kind, label, sub in _GROUPS]
    groups = [g for g in groups if g[2]]
    if len(groups) > 1 and sum(len(g[2]) for g in groups) == len(dims):
        site = [g for g in groups if g[0] == _SITE]
        columns = [[g for g in groups if g[0] != _SITE], site]
    else:
        half = (len(dims) + 1) // 2
        columns = [[("", "", dims[:half])], [("", "", dims[half:])]]

    metrics, bits = payload.get("metrics") or {}, []
    if metrics.get("eui_kbtu_sqft_yr") is not None:
        bits.append(f'Uses {metrics["eui_kbtu_sqft_yr"]:.1f} kBTU of energy per sqft a year (EUI)')
    if metrics.get("est_monthly_energy_cost") is not None and _cost_pv(
            payload.get("cost"), payload.get("baseline_cost")) is None:
        bits.append(f'Estimated energy bill ${_r(metrics["est_monthly_energy_cost"]):,} a month')
    if metrics.get("fiscal_ratio") is not None:
        bits.append(f'Its property tax and utility fees cover {metrics["fiscal_ratio"]:.2f}× '
                    "what city services here cost (fiscal ratio)")
    if _composite_confidence(payload):
        bits.append("“High data” means solid data, not a good score.")

    ends = []
    for i, column in enumerate(columns):
        x, cy = IN + i * (COL_W + GUTTER), y
        for label, sub, rows in column:
            if label:
                out.append(_rule(cy, x, COL_W, h=5, color="var(--ink)"))
                out.append(_t(x, cy + 21, label, 15, weight=900, fill="var(--ink)"))
                cy += 27
                if sub:
                    out.append(_t(x, cy + 7, sub, 10, fill="var(--mu)"))
                    cy += 13
            for d in rows:
                cy = _dim_row(out, d, payload, x, cy, air)
            cy += 4
        ends.append(cy)
    if bits:
        # The web card has these below the rows; the shorter column has the room.
        i = ends.index(min(ends))
        x, cy = IN + i * (COL_W + GUTTER), ends[i]
        out.append(_rule(cy, x, COL_W, h=5, color="var(--ink)"))
        cy += 8
        for bit in bits:
            for line in _wrap(bit, COL_W, 10, max_lines=2):
                out.append(_t(x, cy + 10, line, 10, fill="var(--mu)"))
                cy += 13
            cy += 2
        ends[i] = cy + 4
    return max(ends)


def _footer(out: list, payload: dict, y: float, generated, source: str) -> float:
    """The fine print, in full. On a screen the notice is one scroll from the
    numbers; on paper it is one glance, and a sheet that leaves the house is the
    copy most likely to be read with nothing of ours anywhere near it — so this
    carries the whole disclaimer rather than the short form the badge uses."""
    out.append(_rule(y))
    y += 5
    for line in _wrap(payload.get("disclaimer") or DISCLAIMER, IN_W, 9, max_lines=5):
        out.append(_t(IN, y + 9, line, 9, fill="var(--mu)"))
        y += 11.5
    stamp = [f"{WORDMARK} · {source}"]
    if generated:
        stamp.append(f"scored {generated}")
    out.append(_t(IN, y + 12, _fit(" · ".join(stamp), IN_W, 9), 9, fill="var(--mu)"))
    return y + 22


# ── The sheet ────────────────────────────────────────────────────────────────
def validate_theme(theme: str) -> None:
    """Raise ValueError on an unknown theme.

    Exposed separately from ``render_sheet`` so a caller can refuse a bad
    parameter *before* paying for a scoring pass. The rendering is the cheap end
    of ``GET /label.svg``; the label behind it is a dozen federal datasets and a
    metered unit of somebody's daily allowance, and a typo in a cosmetic
    parameter should cost neither.
    """
    if theme not in THEME_NAMES:
        raise ValueError(f"unknown theme {theme!r}; choose one of: {', '.join(THEME_NAMES)}")


def _sheet_css(theme: str) -> str:
    """The badge's theme tokens plus the label card's own (docs/label-core.css)."""
    css = _theme_css(theme)
    light = ("--ink:#13233d;--hair:rgba(19,35,61,.28);--note:#fbe3b4;"
             "--less:#166534;--more:#b91c1c")
    dark = ("--ink:#e8e6e0;--hair:rgba(232,230,224,.28);--note:#4a3714;"
            "--less:#4ade80;--more:#f87171")
    css += f":root{{{light if theme != 'dark' else dark}}}"
    if theme == "auto":
        css += f"@media(prefers-color-scheme:dark){{:root{{{dark}}}}}"
    return css


def render_sheet(payload: dict, *, address: str | None = None, theme: str = "light",
                 generated: str | None = None, source: str = HOME) -> str:
    """Render a scored label payload as a one-page, self-contained SVG sheet.

    ``payload`` is what ``simulate.house.label_payload`` returns; only fields the
    web card already reads are used, and every one of them is optional, so a
    trimmed or older payload renders a sparser sheet rather than failing. Sparser,
    not smaller: the page is never shorter than ``PAGE_H``, because a sheet is a
    sheet — content that ends early leaves white space at the bottom, the way it
    would on paper, rather than cropping the page to the last line drawn. Content
    that overruns is what grows the file, onto a second page.

    ``theme`` defaults to ``light`` — this artifact exists to be printed, and
    paper has no dark mode. ``generated`` is a caller-formatted date stamped in
    the footer; it is a parameter rather than ``date.today()`` because the sheet
    should be reproducible from its payload, and because the date that matters is
    the one the label was *scored*, not the one the file was written.

    Raises ValueError on an unknown theme: an unrecognized query parameter should
    be a 400 at the edge, not a silent fallback.
    """
    validate_theme(theme)

    def draw(air: float = 0) -> tuple[list[str], float]:
        out: list[str] = []
        y = _masthead(out, PAD + 8)
        y = _identity(out, payload, address, y)
        y = _axis_pair(out, payload, y)
        y = _overall(out, payload, y)
        y = _caveats(out, payload, y)
        y = _cost_strip(out, payload, y)
        y = _rows_head(out, payload, y)
        y = _dim_columns(out, payload, y, air)
        return out, _footer(out, payload, y, generated, source)

    # Drawn tight first, then again with whatever the page has left shared out among
    # the rows of the longer column, so it still fits.
    out, y = draw()
    spare = PAGE_H - PAD - y
    kinds = [d.get("kind") for d in payload.get("dimensions") or []]
    if spare > 0 and kinds:
        site = kinds.count("location")
        out, y = draw(min(10, spare / max(site, len(kinds) - site)))
    # One heavy frame, square corners, ending where the label does.
    out.append(f'<rect x="{PAD + 1}" y="{PAD + 1}" width="{COL - 2}" height="{_num(y - PAD - 2)}" '
               'fill="none" stroke="var(--ink)" stroke-width="2"/>')
    height = max(PAGE_H, _r(y + PAD))

    grades = ", ".join(
        "{} {}".format(cap.lower().removeprefix("the "),
                       payload.get(f"{k}_national_grade") or "not scored")
        for cap, k, _b in _AXES)
    title = "Housing Nutrition Label"
    if address or (payload.get("location") or {}).get("label"):
        shown_addr = address or payload["location"]["label"]
        title += " \u2014 " + _fit(shown_addr, 400, 12)
    comp_grade = payload.get("composite_national_grade") or "not scored"
    title += f". Overall {comp_grade}; {grades}."
    title += f" {DISCLAIMER_SHORT}"

    return (
        # Physical units on the root with a px viewBox: the file prints and
        # imports at true size instead of at whatever a consumer decides 816 user
        # units mean. The page paints its own background — an SVG dropped on a
        # dark slide would otherwise show the slide through every gap.
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_num(PAGE_W / 96)}in" '
        f'height="{_num(height / 96)}in" viewBox="0 0 {PAGE_W} {height}" '
        f'role="img" aria-label="{_esc(title)}" aria-describedby="hnl-disclaimer" '
        f'font-family="{FONT}">'
        f'<title>{_esc(title)}</title>'
        f'<desc id="hnl-disclaimer">{_esc(payload.get("disclaimer") or DISCLAIMER)}</desc>'
        f'<style>{_sheet_css(theme)}</style>'
        f'<rect width="{PAGE_W}" height="{height}" fill="var(--bg)"/>'
        + "".join(out) + '</svg>')


def filename_for(address: str | None, *, ext: str = "svg") -> str:
    """A download filename that survives every filesystem: ASCII, lowercase, no
    spaces. ``housing-label-123-main-st-memphis-tn.svg``."""
    # ASCII alnum only: str.isalnum() is true for "ß" and "é", and a filename
    # that survives a browser download can still confuse a mail gateway or a
    # Windows share. Mirrors slugForFile() in docs/label-form.js.
    slug = "".join(c if (c.isascii() and c.isalnum()) else "-"
                   for c in (address or "").lower())
    slug = "-".join(p for p in slug.split("-") if p)[:60].strip("-")
    return f"housing-label-{slug}.{ext}" if slug else f"housing-label.{ext}"
