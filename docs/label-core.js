/* label-core.js — the single, dependency-free renderer for the Housing
 * Nutrition Label, shared by index.html, examples.html, and label.html.
 *
 * All three pages are fed by the same live scoring API (`/label`, `/presets`);
 * this module turns one API payload into the label card markup, so there is one
 * implementation of the grade bars, the data-quality confidence channel, and
 * the lifetime "cost over a mortgage" strip. The per-dimension confidence tiers
 * and the climate score band come from the API (housing_label.confidence is the
 * Python source of truth); this file only *renders* them and rolls up the
 * composite confidence. Markup matches the #addr-result CSS in style.css.
 *
 * No build step, no framework: exposes a single global `window.LabelCore`.
 */
window.LabelCore = (function () {
  "use strict";

  // ── Grades ─────────────────────────────────────────────────────────────────
  // Chip backgrounds + their letter ink. White on the light A–D fills failed WCAG
  // AA (~1.9–2.3:1); dark ink clears it. A is green-600 so the chip never reads as
  // the brand/CTA green; F keeps white-on-red at a darker red that passes.
  var GRADE_COLORS = { A: "#16a34a", B: "#84cc16", C: "#eab308", D: "#f97316", F: "#dc2626" };
  var GRADE_INK = { A: "#0f172a", B: "#0f172a", C: "#0f172a", D: "#0f172a", F: "#ffffff" };
  function gradeFor(s) {
    if (s >= 80) return "A"; if (s >= 60) return "B"; if (s >= 40) return "C";
    if (s >= 20) return "D"; return "F";
  }
  // The grade the API sent, falling back to the score's own band. Everything that
  // carries a color for a row — the chip and the bar fill — reads from this one
  // letter, so color and letter can never disagree.
  function gradeOf(d) {
    var g = String(d.national_grade || "");
    if (g.length === 1 && "ABCDF".indexOf(g) >= 0) return g;
    return typeof d.score === "number" ? gradeFor(d.score) : "";
  }

  var WALL_LABELS = {
    frame: "wood frame", brick: "brick", "brick-frame": "brick veneer", block: "concrete block",
    icf: "ICF", sip: "SIP", steel: "steel frame", stone: "stone",
    vinyl: "vinyl-sided frame"
  };
  var UPGRADE_LABELS = {
    solar: "solar", backup_generator: "backup generator", fire_sprinklers: "fire sprinklers",
    hurricane_straps: "hurricane straps", fortified_roof: "FORTIFIED roof",
    tornado_safe_room: "tornado safe room", seismic_retrofit: "seismic retrofit",
    flood_vents: "flood vents", radon_mitigation: "radon mitigation"
  };

  // Quotes too: callers also put the result inside attributes.
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; });
  }

  // ── Plain-language "what this row measures" (one sentence per dimension) ────
  // Static editorial copy (the numbers behind each score come from the API's
  // per-dimension `details`); shown when a row is expanded.
  var DIM_ABOUT = {
    resilience: "The average yearly dollar loss this home faces from local natural disasters — flood, wind/tornado, earthquake, and wildfire — as a share of its value. Lower expected loss scores higher.",
    energy: "How much energy the home needs per square foot each year (its Energy Use Intensity), from its age, construction, and local climate zone. Less energy per square foot scores higher.",
    durability: "How much service life the home's major components — structure, roof, systems — still have, from its material, age, grade, and condition. More remaining life scores higher.",
    environmental: "The home's yearly climate footprint: operational carbon from energy, embodied carbon from materials (spread over the building's life), and water use. A smaller total scores higher.",
    infrastructure: "The revenue this home generates — property tax plus the utility and trash fees its residents pay — versus the public cost to serve it (roads, water, sewer, fire, police). The score is a national percentile: the typical US home covers about two-thirds of its cost, so a ratio near 0.66 scores about average and above ~1 the home fully pays its way. Higher is better.",
    health: "A neighborhood health index (CDC PLACES) — the census tract's percentile against the national distribution of US tracts across chronic-disease and health-outcome measures, so it's comparable across cities. Higher means a healthier local context.",
    air_quality: "The neighborhood's ambient air quality — annual fine-particulate (PM2.5) and ozone at the census tract from the CDC Tracking model, plus the county's EPA radon zone — scored against the national distribution of US tracts. Higher means cleaner, safer air.",
    noise: "How quiet the location is — the share of the census tract's residents exposed to loud (≥60 dB) transportation noise from aircraft, highways, and railroads (US DOT BTS National Transportation Noise Map), scored against the national distribution of US tracts. Higher means quieter.",
    socioeconomic: "A census-tract socioeconomic index (Census ACS: poverty, income, housing-cost burden, education, and unemployment) scored against the national distribution of US tracts, comparable across locations. Higher is a stronger local socioeconomic profile.",
    walkability: "How easy it is to run daily errands on foot and by transit (EPA National Walkability Index — intersection density, transit proximity, and land-use mix). Higher means more walkable.",
    climate: "How exposed this location is to worsening climate hazards by mid-century (CMIP6-LOCA2 downscaled projections). Higher means less projected hazard.",
    solar: "How productive rooftop solar is here — the annual energy a standard array makes per kW installed (PVGIS on NSRDB satellite data), scored against the national distribution of US counties. Higher means sunnier, so a system pays off faster. The details show what a typical system would produce, save, and offset in CO₂.",
    water: "How safe the tap water is — of the county's residents on a community water system, the share served by a system that had a recent health-based drinking-water violation (EPA SDWIS), scored against the national distribution of US counties. Higher means cleaner, safer drinking water. (Covers community water systems, not private wells.)"
  };

  // ── Confidence (data quality, separate from the grade) ─────────────────────
  var CONFIDENCE = {
    high: { label: "High" },
    moderate: { label: "Moderate" },
    low: { label: "Low" }
  };
  var CONF_RANK = { low: 1, moderate: 2, high: 3 };
  function confInfo(t) { return CONFIDENCE[t] || null; }
  // Drawn, not typed: the half-filled character shrinks to a speck in some fonts.
  function confMark(t) {
    return '<svg class="conf-dot" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4.75"/>'
      + (t === "low" ? "" : '<path d="M6 1.25a4.75 4.75 0 0 0 0 9.5' + (t === "high" ? "a4.75 4.75 0 0 0 0-9.5" : "") + 'z"/>') + '</svg>';
  }

  // Coverage-penalized composite confidence: average the scored tiers, cap one
  // tier above the weakest, drop a tier when ≥2 dimensions are missing (≤⅓ → Low).
  // `kind` limits it to what one headline grade is built from; resilience feeds both.
  function compositeConfidence(data, kind) {
    var conf = data.confidence || {}, dims = (data.dimensions || []).filter(function (d) {
      return !kind || d.kind === kind || d.key === "resilience";
    });
    var nTotal = dims.length, nScored = 0, ranks = [];
    dims.forEach(function (d) {
      if (typeof d.score === "number") {
        nScored++;
        var r = CONF_RANK[conf[d.key]];
        if (r) ranks.push(r);
      }
    });
    if (!ranks.length) return null;
    var avg = Math.round(ranks.reduce(function (a, b) { return a + b; }, 0) / ranks.length);
    var capped = Math.min(avg, Math.min.apply(null, ranks) + 1);
    var coverage = nScored / nTotal, nMissing = nTotal - nScored, rank = capped;
    if (coverage <= 1 / 3) rank = 1;
    else if (nMissing >= 2) rank = Math.max(1, capped - 1);
    return { tier: ["low", "moderate", "high"][rank - 1], nScored: nScored, nTotal: nTotal };
  }

  // The three marks differ by a few pixels of ink at row size, so the glyph alone can't
  // carry the tier — it's paired with its word ("High data", "Low data") and a
  // per-tier weight. Shape, text, and value, so it survives small type and
  // grayscale. No tabindex here: the row's own panel repeats the provenance in
  // full, and 13 focusable dots put 13 dead stops before the caveats.
  function confDot(data, key) {
    var t = (data.confidence || {})[key], i = confInfo(t);
    if (!i) return "";
    return confMark(t) + ' ' + esc(i.label) + ' data';
  }

  // ── Lifetime "cost over a mortgage" (delta vs. a typical comparable) ───────
  function annuityFactor(years, rate) { return rate === 0 ? years : (1 - Math.pow(1 + rate, -years)) / rate; }
  function fmtMoney(v) { return "$" + Math.round(Math.abs(v)).toLocaleString(); }
  function fmtK(v) { var a = Math.abs(v); return a >= 1000 ? "$" + (Math.round(a / 100) / 10).toFixed(1) + "k" : "$" + Math.round(a); }
  function roundMoney(v) {
    var a = Math.abs(v);
    if (a < 1000) return Math.round(v / 50) * 50;
    var mag = Math.pow(10, Math.floor(Math.log10(a)) - 1);
    return Math.round(v / mag) * mag;
  }
  // house/baseline: {annualEnergyCost, expectedAnnualLoss}. baseline.label names
  // the comparable. Present value of the annual (energy + expected-loss) delta
  // over a 30-yr mortgage, banded across 2%–4% real discount rates.
  // The 30-yr present value of the (energy + expected-loss) annual delta between
  // `house` and a comparable, at a 4% real discount rate. Returns null when
  // neither flow can be compared. Shared by the headline and the secondary line.
  function costPv(house, comparable, rate) {
    var cmpEnergy = house.annualEnergyCost != null && comparable.annualEnergyCost != null;
    var cmpLoss = house.expectedAnnualLoss != null && comparable.expectedAnnualLoss != null;
    if (!cmpEnergy && !cmpLoss) return null;
    var dAnnual = (cmpEnergy ? comparable.annualEnergyCost - house.annualEnergyCost : 0)
      + (cmpLoss ? comparable.expectedAnnualLoss - house.expectedAnnualLoss : 0);
    return dAnnual * annuityFactor(30, rate == null ? 0.04 : rate);
  }

  // `secondary` (optional) adds a second comparison line — the density dividend on
  // multi-unit buildings: this unit vs. "the same home standing alone" (detached).
  // `monthly` (optional) is the modeled energy bill, promoted here from the
  // metrics footnote: it's the one figure on the card a reader can check against
  // their own life, and it belongs with the other money.
  //
  // The headline names what it's measured against and in what units. "$2,600
  // higher" beside a house reads as a purchase-price difference; it is in fact the
  // present value of a modeled running-cost gap — around $90 a year — so the
  // referent ("than a typical home here"), the scope, and the per-year figure sit
  // with the number instead of two smaller lines below it.
  function costStrip(house, baseline, secondary, monthly, subject) {
    if (!house || !baseline) return "";
    var pv = costPv(house, baseline, 0.04);
    if (pv == null) return "";
    var pvs = [Math.abs(pv), Math.abs(costPv(house, baseline, 0.02))];
    var lo = Math.min.apply(null, pvs), hi = Math.max.apply(null, pvs);
    var same = Math.abs(pv) < 1, cheaper = pv > 0;
    var dir = same ? "about the same" : (cheaper ? "less" : "more");
    // Beside a comparison the figure needs a subject: which of the two is cheaper.
    var head = (subject ? esc(subject) + " costs " : "") + (same ? (subject ? "about" : "About") + " the same to run"
      : fmtMoney(roundMoney(pv)) + ' <span class="' + (cheaper ? "cheaper" : "pricier") + '">' + dir + '</span> to run');
    var perYear = Math.round(Math.abs(pv / annuityFactor(30, 0.04)) / 10) * 10;
    var secLine = "";
    if (secondary) {
      var spv = costPv(house, secondary, 0.04);
      if (spv != null && Math.abs(spv) >= 1) {
        var sdir = spv > 0 ? "less" : "more";
        secLine = '<div class="cost-secondary">' + fmtMoney(roundMoney(spv))
          + ' <span class="' + (spv > 0 ? "cheaper" : "pricier") + '">' + sdir + '</span> to run than '
          + esc(secondary.label || "the same home standing alone") + '</div>';
      }
    }
    return '<div class="cost-strip"><div class="cost-cap">Cost to run, over a 30-year mortgage</div>'
      + '<div class="cost-delta">' + head + '</div>'
      + (same
          ? '<div class="cost-vs">as ' + esc(baseline.label || "a typical comparable here") + '</div>'
          : '<div class="cost-vs">than ' + esc(baseline.label || "a typical comparable here")
            + ' &mdash; about ' + fmtMoney(perYear) + ' a year</div>')
      + (same ? "" : '<div class="cost-band">' + fmtK(lo) + '–' + fmtK(hi) + ' ' + dir
          + ' depending on how future costs are weighed</div>')
      + secLine
      + (monthly != null ? '<div class="cost-energy">Estimated energy bill: <strong>$'
          + Math.round(monthly) + ' a month</strong></div>' : "")
      + '<div class="cost-note">Counts energy bills and likely disaster losses only &mdash; not the '
      + 'purchase price, property tax, or upkeep. In today’s dollars.</div></div>';
  }

  // ── How local a row's figure really is ─────────────────────────────────────
  // Many rows describe the census tract, the county, or the water utility rather
  // than the parcel, and which one varies by address (a slow upstream drops solar
  // from parcel to county; water uses the utility when EPA maps one). The API says
  // which in `location_notes`, so read it per label. "" = this address, or not said.
  // ponytail: matches the note's wording; give the payload a geo_level field if
  // those notes are ever reworded (test_subscores.py pins the current wording).
  function rowPlace(note) {
    note = String(note || "");
    if (/refined to this parcel|queried at this parcel/i.test(note)) return "";
    if (/national-average/i.test(note)) return "National average";
    if (/SDWIS record for/i.test(note)) return "Water utility figure";
    if (/\btract \d/i.test(note)) return "Neighborhood figure";
    if (/\bcounty \d/i.test(note)) return "County figure";
    return "";
  }
  // "Beats N% of US homes" is a claim about this home, so only a figure for this
  // home may make it.
  function rankText(d, data) {
    var p = d.national_percentile;
    if (typeof p !== "number" || !isFinite(p)) return "";
    var place = rowPlace((data.location_notes || {})[d.key]);
    if (!place) return "Beats " + Math.min(p, 99) + "% of US homes";
    if (place === "National average") return place + ", not local data";
    return place + (p >= 100 ? ": best possible nationally" : ": beats " + p + "% nationally");
  }

  // Expandable detail panel body: plain-language "what this measures" + the real
  // per-dimension numbers from the API + a data-quality provenance line.
  function dimDetail(d, data) {
    var html = "";
    var about = DIM_ABOUT[d.key];
    if (about) html += '<p class="dim-about">' + esc(about) + '</p>';
    var rows = (data.details || {})[d.key] || [];
    var pct = typeof d.national_percentile === "number" && isFinite(d.national_percentile)
      ? d.national_percentile : null;
    if (rows.length || pct != null) {
      html += '<dl class="dim-nums">';
      // The percentile spelled out, in the one place with room for a sentence.
      if (pct != null) {
        html += '<div class="dim-num"><dt>National rank</dt><dd>' + esc(rankText(d, data)) + '</dd></div>';
      }
      rows.forEach(function (row) {
        html += '<div class="dim-num"><dt>' + esc(row.label) + '</dt><dd>' + esc(row.value) + '</dd></div>';
      });
      html += '</dl>';
    }
    var ci = confInfo((data.confidence || {})[d.key]);
    if (ci) {
      var note = (data.confidence_notes || {})[d.key];
      html += '<p class="dim-prov">' + confMark((data.confidence || {})[d.key]) + ' Data quality: '
        + '<strong>' + esc(ci.label) + '</strong>' + (note ? ' &mdash; ' + esc(note) : '') + '</p>';
    }
    return html;
  }

  // ── Per-dimension row — a tap/click-to-expand disclosure (native <details>) ──
  // The summary is the score bar + grade + confidence dot; expanding reveals what
  // the category measures and the actual numbers behind the score. Native
  // <details> gives free mobile-tap, mouse-click, and keyboard/screen-reader
  // support with no JS wiring and no inline handlers (CSP-safe).
  // The row is three beats: name + score/grade, the bar, then a small caption for
  // everything that used to be crowded onto the first line. That caption is where
  // the percentile gets to be a sentence — "17th US" reads as a rank *from the
  // top* (i.e. excellent) when it means the opposite — and where the data-quality
  // tier can carry its own word instead of an 11px glyph nobody can resolve.
  var CHEVRON = '<svg class="dim-chevron" viewBox="0 0 18 18" aria-hidden="true"><path d="M6.5 3.5 12 9l-5.5 5.5"/></svg>';
  function dimRow(d, data) {
    var right, bar, notes = [];
    if (d.score == null) {
      right = '<span class="na">Not scored here</span>';
      bar = '<div class="score-bar"></div>';
      notes.push("No data for this address &mdash; left out of the overall score");
    } else {
      var sc = Number(d.score);
      if (!isFinite(sc)) sc = 0;
      sc = Math.max(0, Math.min(100, sc));
      var band = (data.bands || {})[d.key], whisker = "";
      if (band && isFinite(band.low) && isFinite(band.high)) {
        var wlo = Math.max(0, Math.min(100, band.low)), whi = Math.max(0, Math.min(100, band.high));
        whisker = '<div class="ci-whisker" style="left:' + wlo + '%;width:' + Math.max(0, whi - wlo)
          + '%"></div>';
      }
      var rank = rankText(d, data);
      if (rank) notes.push(esc(rank));
      if (whisker) notes.push("Bracket: range across emissions scenarios");
      if (d.key === "resilience") notes.push("Counts toward both Building and Site");
      var g = gradeOf(d);
      // Score and grade, not "48.5 / C" — a slash between them reads as a
      // fraction ("48.5 out of C"). The chip is the same badge the composite
      // uses, and the bar takes its color from the same letter.
      right = '<span class="dim-score">' + sc.toFixed(1)
        + (g ? '<span class="grade grade-' + g.toLowerCase() + '">' + esc(g) + '</span>' : '') + '</span>';
      bar = '<div class="score-bar"><div class="fill" style="width:' + sc + '%'
        + (g ? ';background:' + GRADE_COLORS[g] : '') + '"></div>' + whisker + '</div>';
    }
    var dot = confDot(data, d.key);
    if (dot) notes.push(dot);
    return '<details class="score-bar-container dim-row" data-dim="' + esc(d.key) + '"><summary class="dim-summary">'
      + '<div class="score-bar-label"><span class="dim-name">' + CHEVRON + esc(d.label) + '</span>' + right + '</div>'
      + bar
      + '<div class="dim-meta"><span class="dim-notes">' + notes.join(" &middot; ") + '</span></div>'
      + '</summary><div class="dim-detail">' + dimDetail(d, data) + '</div></details>';
  }

  // The 13 rows split the way a buyer's question does: is the problem the house,
  // or the block? The payload tags each dimension `construction`, `location` or
  // `context` — this only draws the line it already knows about.
  //
  // `context` is Health and Socioeconomic. They are shown in full, with their
  // sources and drill-downs, but they do NOT feed the Site & environment grade,
  // because both measure the PEOPLE nearby (ACS income and education, CDC PLACES
  // disease prevalence) rather than the place, and both are constant across a
  // census tract. A per-address letter grade built on them is a map of
  // neighborhoods graded by their residents — see simulate/dimensions.py.
  var GROUP_LABEL = {
    construction: "The building itself",
    location: "The site &amp; environment",
    context: "Neighborhood context <span>Not counted in Building or Site; included in Overall</span>"
  };
  var GROUP_ORDER = ["construction", "location", "context"];
  function dimRows(dims, data) {
    var groups = [], byKind = {};
    dims.forEach(function (d) {
      var k = GROUP_LABEL[d.kind] ? d.kind : "";
      if (!byKind[k]) { byKind[k] = []; groups.push(k); }
      byKind[k].push(d);
    });
    groups.sort(function (a, b) {
      return GROUP_ORDER.indexOf(a) - GROUP_ORDER.indexOf(b);
    });
    var grouped = groups.length > 1 && groups.every(function (k) { return !!GROUP_LABEL[k]; });
    return groups.map(function (k) {
      var rows = byKind[k].map(function (d) { return dimRow(d, data); }).join("");
      return (grouped ? '<h3 class="dim-group">' + GROUP_LABEL[k] + '</h3>' : "") + rows;
    }).join("");
  }

  // Two facts, not one: how the overall number was built (an average over only the
  // dimensions that could be scored — so two addresses with different coverage
  // aren't strictly comparable), and how solid the underlying data is. Joining
  // them with a middot made them look like the same kind of claim.
  function compositeConfLine(data) {
    var cc = compositeConfidence(data);
    if (!cc) return { html: "", cc: null };
    // Per grade, not one overall tier: well-sourced site data was vouching for a
    // building made of typical defaults.
    var tiers = [["Building", "construction"], ["Site", "location"]].map(function (g) {
      var c = compositeConfidence(data, g[1]);
      return c && { name: g[0], tier: c.tier, info: confInfo(c.tier) };
    }).filter(Boolean);
    var missing = (data.dimensions || []).filter(function (d) { return d.score == null; })
      .map(function (d) { return d.label; });
    var ccLbl = "Data quality: " + tiers.map(function (t) { return t.name + " " + t.info.label; }).join(", ")
      + ". " + (data.confidence_legend || "");
    var html = '<div class="composite-conf">'
      + '<div class="cc-avg">The average of the ' + cc.nScored + ' dimension'
      + (cc.nScored === 1 ? "" : "s") + ' we could score'
      + (cc.nTotal !== cc.nScored ? ' here, out of ' + cc.nTotal : "") + '.'
      + (missing.length ? ' Not scored: ' + esc(missing.join(", ")) + '.' : "") + '</div>'
      + '<div class="cc-conf tip" tabindex="0" aria-label="' + esc(ccLbl) + '" data-tip="' + esc(data.confidence_legend || "") + '">'
      + 'Data quality: ' + tiers.map(function (t) {
          return '<span class="cc-tier">' + t.name + ' ' + confMark(t.tier) + ' '
            + esc(t.info.label) + '</span>';
        }).join(" &middot; ") + '</div></div>';
    return { html: html, cc: cc };
  }

  // What the rows are measured in, above the rows: the column head a nutrition
  // panel has, then the grade key, then why rows and headline grades can differ.
  var GRADE_RANGE = { A: "80+", B: "60–79", C: "40–59", D: "20–39", F: "0–19" };
  function rowsHead(ranked) {
    return '<div class="rows-head"><span class="dim-hint">Tap a row for the details</span>'
      + '<strong>Score out of 100</strong></div>'
      + '<div class="legend">' + ["A", "B", "C", "D", "F"].map(function (g) {
          return '<span><span class="swatch" style="background:' + GRADE_COLORS[g] + '"></span>'
            + '<b>' + g + '</b> ' + GRADE_RANGE[g] + '</span>';
        }).join("") + '</div>'
      + (ranked ? '<p class="scale-note">Rows are graded on this score. The Building and Site grades above are '
          + 'ranks against US homes, so rows graded C can still add up to a low rank.</p>' : "");
  }
  function legendHtml() {
    return '<div class="conf-legend">' + ["high", "moderate", "low"].map(function (t) {
        return '<span class="cc-tier">' + confMark(t) + ' ' + CONFIDENCE[t].label + '</span>';
      }).join(" ") + ' How solid the data is, not how good the score is.</div>';
  }

  // One labeled bar, for the views that set scores side by side. `text` replaces
  // the number when it isn't a plain score (a percentile).
  function barRow(label, score, grade, text) {
    var ok = typeof score === "number", g = ok ? (grade || gradeFor(score)) : "";
    return '<div class="bar-row"><span class="bar-lab">' + esc(label) + '</span>'
      + '<div class="score-bar">' + (ok ? '<div class="fill" style="width:' + Math.max(0, Math.min(100, score))
          + '%;background:' + (GRADE_COLORS[g] || "#64748b") + '"></div>' : "") + '</div>'
      + '<span class="dim-score">' + (ok ? esc(text || score.toFixed(1)) : "N/A")
      + (GRADE_COLORS[g] ? '<span class="grade grade-' + g.toLowerCase() + '">' + g + '</span>' : "") + '</span></div>';
  }
  function barGroup(title, aside, rows) {
    return '<div class="bar-group"><div class="bar-head"><span class="dim-name">' + esc(title) + '</span>'
      + (aside || "") + '</div>' + rows + '</div>';
  }
  function masthead() { return '<div class="label-mast" translate="no">Housing Nutrition Label&trade;</div>'; }

  // ── The disclaimer ─────────────────────────────────────────────────────────
  // Wording comes from the payload (`housing_label.legal` is the source of truth,
  // and the same string reaches the badge and the CLI), so it cannot fork between
  // what the API says and what this file draws. The fallback below is for a
  // payload that predates the field — a cached response, an older self-hosted
  // API, examples.html's stored fixtures — because a card with no notice at all
  // is the one outcome that isn't allowed. tests/test_disclaimer.py fails if the
  // two copies drift.
  var DISCLAIMER_FALLBACK = "Informational purposes only. This label is a modeled estimate built from "
    + "public data. It is not an inspection, appraisal, survey, or insurance "
    + "quote, and it is not legal, financial, insurance, engineering, or real "
    + "estate advice. It describes what the model expects of a home like this "
    + "one at this location; it cannot tell you the condition, safety, value, or "
    + "insurability of any particular property. Verify anything you would act on "
    + "with a qualified professional. Provided as is, without warranty.";

  // Rendered inside the card, not in the page footer: the card is the unit that
  // gets screenshotted, shared, and embedded, and it travels without the page.
  function legalNote(data) {
    var text = (data && data.disclaimer) || DISCLAIMER_FALLBACK;
    return '<p class="label-legal">' + esc(text) + '</p>' + printStamp();
  }

  // ── The print colophon ─────────────────────────────────────────────────────
  // A printed label outlives the tab it came from: it goes in the folder with the
  // inspection report, and it gets read again by someone who was never at the
  // screen. A sheet of grades with no date and no source is the copy that gets
  // misread a year later, so the card carries a colophon that exists only on
  // paper — where the address bar, the nav, and the footer all disappear.
  //
  // Hidden on screen (see .print-stamp in label-core.css) rather than injected at
  // print time: markup that is already in the DOM survives a print started from
  // the browser menu, a keyboard shortcut, or a print preview that never fires an
  // event we could listen for.
  function printDate() {
    try {
      return new Date().toLocaleDateString(undefined,
        { year: "numeric", month: "long", day: "numeric" });
    } catch (e) { return new Date().toDateString(); }
  }
  // The whole link, so paper leads back to this label and not just to the site.
  function pageLink() { try { return location.href; } catch (e) { return "housinglabel.dev"; } }
  function printStamp() {
    return '<p class="print-stamp">Printed from <span class="print-link">' + esc(pageLink())
      + '</span> on <span class="print-date">' + esc(printDate()) + '</span>'
      + ' &middot; scores are recomputed from live public data, so re-score before'
      + ' relying on a printed copy.</p>';
  }
  // The stamp is written when the card renders, which can be hours before anyone
  // prints it. Refresh the date on the way into the dialog so a page left open
  // overnight doesn't print yesterday's.
  if (typeof window !== "undefined" && window.addEventListener) {
    window.addEventListener("beforeprint", function () {
      var d = printDate(), nodes = document.querySelectorAll(".print-date");
      for (var i = 0; i < nodes.length; i++) nodes[i].textContent = d;
      nodes = document.querySelectorAll(".print-link");
      for (i = 0; i < nodes.length; i++) nodes[i].textContent = pageLink();
    });
  }


  // The two headline axes, side by side. The composite alone answers neither
  // question a buyer has — a well-built house on a hard site and a poor one on an
  // easy site average to the same middling number, and the reader cannot tell
  // which they are looking at. Both letters are national percentiles ("beats N%
  // of US homes"), so they are directly comparable to each other.
  // "51th pct". Both axes are percentiles, so the suffix is data-dependent and
  // cannot be a fixed string in the markup.
  function ordSuffix(n) {
    if (n % 100 >= 11 && n % 100 <= 13) return "th";
    return { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th";
  }

  function axisPair(data) {
    var axes = [
      { cap: "The building", score: data.construction_score,
        grade: data.construction_national_grade,
        blurb: "How it is built: envelope, materials, and how it stands up to hazards" },
      { cap: "The site", score: data.location_score,
        grade: data.location_national_grade,
        blurb: "What surrounds it: air, noise, water, hazards, and services" }
    ];
    if (axes.every(function (a) { return a.score == null; })) return "";

    var cells = axes.map(function (a) {
      var g = a.grade || "\u2014";
      var bg = GRADE_COLORS[g] || "#64748b", ink = GRADE_INK[g] || "#ffffff";
      var pct = a.score == null ? null : Math.round(a.score);
      return '<div class="axis-cell"><div><div class="axis-cap">' + a.cap + '</div>'
        + '<div class="axis-blurb">' + a.blurb + '</div></div>'
        + '<div class="axis-num">' + (pct == null ? "N/A" : pct)
        + (pct == null ? "" : '<span class="axis-pct">' + ordSuffix(pct) + ' percentile</span>') + '</div>'
        + '<span class="grade-xl" style="background:' + bg + ';color:' + ink + '">' + esc(g) + '</span></div>';
    }).join("");

    var note = axisNote(axes[0].score, axes[1].score);
    return '<div class="axis-pair"><div class="axis-lead">Ranked against US homes</div>' + cells + '</div>'
      + (note ? '<div class="axis-note">' + note + '</div>' : "");
  }

  // Two grades that disagree are the whole point of splitting them, but a reader
  // shown "A" and "D" with no gloss will assume one of them is wrong. Each side is
  // described by its OWN rank: choosing the sentence from the gap alone told a
  // 59th-percentile site that it did not beat most US homes.
  // Mirrored by _axis_note() in housing_label/label_svg.py.
  function axisNote(b, s) {
    if (b == null || s == null || Math.abs(Math.round(b - s)) < 20) return "";
    function side(v) { v = Math.round(v); return v > 50 ? "above most" : v < 50 ? "below most" : "in the middle"; }
    var B = side(b), S = side(s);
    if (B === S) {
      return "Both rank " + B + ", but the " + (b > s ? "building ranks well above the site." : "site ranks well above the building.");
    }
    return "The building ranks " + B + "; the site ranks " + S + ".";
  }

  // What the home is, with every value nobody observed marked as such. The card is
  // what gets printed and screenshotted, so the caveat has to sit on the value.
  // The year mirrors housing_label.confidence.year_built_display: a neighborhood
  // typical is stated as the range it came from.
  function buildSummary(data) {
    var h = data.house || {}, info = data.building || {}, bits = [];
    function mark(key) {
      var s = (info[key] || {}).status;
      return s === "assumed" ? " (assumed)" : s === "estimated" ? " (estimated)" : "";
    }
    if (h.construction) bits.push((WALL_LABELS[h.construction] || h.construction) + mark("construction"));
    var yb = info.year_built;
    if (yb && yb.value != null && yb.status === "assumed") {
      var tr = yb.typical_range;
      bits.push("built " + (tr && tr.length === 2 && tr[0] != null && tr[1] != null
        ? tr[0] + "\u2013" + tr[1] : "~" + yb.value) + " (area typical)");
    } else if (yb && yb.value != null) {
      bits.push("built " + yb.value + mark("year_built"));
    } else if (h.year_built) {
      bits.push("built " + h.year_built);
    }
    if (h.sqft != null) bits.push(Math.round(h.sqft).toLocaleString() + " sqft" + mark("sqft"));
    return bits.join(" \u00b7 ");
  }

  // Full label card. `opts` may carry {heading, subline} to override the header
  // (label.html supplies a preset name + description; the address pages supply
  // the resolved location + a build summary). Returns an HTML string.
  function renderCard(data, opts) {
    opts = opts || {};
    var loc = data.location || {};
    var comp = data.composite_score;
    var compGrade = data.composite_national_grade || "—";
    var color = GRADE_COLORS[compGrade] || "#64748b";
    var ink = GRADE_INK[compGrade] || "#ffffff";   /* white on the gray fallback = 4.7:1 */
    var m = data.metrics || {};
    var h = data.house || {};

    // The energy bill moves into the cost strip when there is one; the two terms
    // of art left here get their plain-language gloss inline, because "fiscal
    // ratio 0.14" tells a reader nothing on its own.
    var strip = costStrip(data.cost, data.baseline_cost, data.detached_cost, m.est_monthly_energy_cost);
    var metricBits = [];
    if (m.eui_kbtu_sqft_yr != null)
      metricBits.push("Uses " + m.eui_kbtu_sqft_yr.toFixed(1) + " kBTU of energy per sqft a year (EUI)");
    if (!strip && m.est_monthly_energy_cost != null)
      metricBits.push("Estimated energy bill $" + Math.round(m.est_monthly_energy_cost) + " a month");
    if (m.fiscal_ratio != null)
      metricBits.push("Its property tax and utility fees cover " + m.fiscal_ratio.toFixed(2)
        + "× what city services here cost (fiscal ratio)");

    var heading = opts.heading || loc.label || (h.lat + ", " + h.lon);
    // The scored/total count is stated in words under the composite ("the average
    // of the 12 dimensions we could score here, out of 13"), so the bare "12/13
    // dimensions" here was the same fact twice, in the more cryptic form.
    var metaParts = [];
    if (loc.county_name) metaParts.push(esc(loc.county_name));
    if (loc.climate_zone) metaParts.push("IECC " + esc(loc.climate_zone));

    var subline = opts.subline != null ? opts.subline : esc(buildSummary(data));

    // Detected building context (NSI 2022). Shown only for multi-unit buildings — for
    // a single-family home it just confirms the default assumption, so it's noise.
    var st = data.structure, structLine = "";
    if (st && (st.structure_type === "multifamily" || (st.num_units && st.num_units > 1))) {
      var sbits = [(st.num_units ? st.num_units + "-unit " : "multi-unit ") + "building"];
      if (st.stories) sbits.push(st.stories + (st.stories === 1 ? " story" : " stories"));
      structLine = "Detected here: " + esc(sbits.join(" · ")) + " (" + esc(st.source || "NSI 2022") + ")";
    }

    var html = '<div class="label-card">' + masthead() + '<div class="label-head"><div>'
      + '<h2 class="label-title">' + esc(heading) + '</h2>'
      + (metaParts.length ? '<div class="meta">' + metaParts.join(" &middot; ") + '</div>' : "")
      + (subline ? '<div class="build-line">' + subline + '</div>' : '')
      + (structLine ? '<div class="build-line">' + structLine + '</div>' : '')
      + '</div></div>';

    // The pair leads. The composite averages the two questions a buyer has into a
    // number that answers neither, so it follows, smaller, with its own explanation.
    html += axisPair(data);
    // "59.9" alone is not a quantity — readers guess percent, price, or index.
    // The denominator and the caption say what it is before the grade chip has to.
    var confLine = compositeConfLine(data);
    html += '<div class="overall"><div><span class="composite-cap">Overall</span> <span class="composite-num">'
      + (comp == null ? "N/A" : comp.toFixed(1)) + (comp == null ? "" : '<span class="of100">/100</span>') + '</span>'
      + confLine.html + '</div><span class="grade-lg" style="background:' + color + ';color:' + ink + '">'
      + esc(compGrade) + '</span></div>';
    // Caveats change how a specific row should be read ("Infrastructure Burden
    // falls back to the pilot cost model"), so they land before the numbers they
    // qualify rather than below all thirteen.
    (data.caveats || []).forEach(function (c) {
      html += '<div class="insight warn card-caveat">' + esc(c) + '</div>';
    });
    html += strip;
    html += rowsHead(data.construction_score != null || data.location_score != null);
    html += dimRows(data.dimensions || [], data);
    if (metricBits.length) html += '<p class="meta card-metrics">' + esc(metricBits.join("  ·  ")) + '</p>';
    if (confLine.cc) html += legendHtml();
    html += legalNote(data);
    return html + '</div>';
  }

  // Two builds, leading with what differs. `a` is the baseline; every change reads
  // from a to b. The full labels are the caller's to append.
  function compareCard(a, b) {
    function delta(d) {
      return '<span class="' + (d > 0 ? "up" : "down") + '">' + (d > 0 ? "+" : "−") + Math.abs(d).toFixed(1) + '</span>';
    }
    function pct(v) { return typeof v === "number" ? Math.round(v) + ordSuffix(Math.round(v)) : ""; }
    // One bar when the two agree: the same bar twice reads as a comparison to make.
    function pair(title, va, vb, ga, gb, fmt) {
      var same = !(typeof va === "number" && typeof vb === "number") ? va === vb : Math.abs(vb - va) < 0.05;
      return same
        ? barGroup(title, '<span class="flat">No change</span>', barRow("Both", va, ga, fmt && fmt(va)))
        : barGroup(title, typeof va === "number" && typeof vb === "number" ? delta(vb - va) : "",
            barRow(a.name, va, ga, fmt && fmt(va)) + barRow(b.name, vb, gb, fmt && fmt(vb)));
    }
    var other = {}, changed = [], same = [];
    (b.dimensions || []).forEach(function (d) { other[d.key] = d; });
    (a.dimensions || []).forEach(function (d) {
      var o = other[d.key] || {}, both = typeof d.score === "number" && typeof o.score === "number";
      if (both ? Math.abs(o.score - d.score) >= 0.05 : d.score !== o.score) changed.push([d, o, both ? Math.abs(o.score - d.score) : 0]);
      else same.push(d);
    });
    changed.sort(function (x, y) { return y[2] - x[2]; });
    var cost = null;
    if (a.cost) { cost = {}; for (var k in a.cost) cost[k] = a.cost[k]; cost.label = a.name; }
    var html = '<div class="label-card compare-card">' + masthead()
      + '<div class="label-head"><div><h2 class="label-title">' + esc(b.name) + ' compared with ' + esc(a.name) + '</h2>'
      + [a, b].map(function (p) {
          return '<div class="build-line"><strong>' + esc(p.name) + '</strong> &middot; ' + esc(p.description) + '</div>';
        }).join("") + '</div></div>'
      + '<div class="bar-section"><div class="axis-lead">Building and Site ranked against US homes</div>'
      + pair("The building", a.construction_score, b.construction_score, a.construction_national_grade, b.construction_national_grade, pct)
      + pair("The site", a.location_score, b.location_score, a.location_national_grade, b.location_national_grade, pct)
      + pair("Overall, out of 100", a.composite_score, b.composite_score, a.composite_national_grade, b.composite_national_grade)
      + '</div>' + costStrip(b.cost, cost, null, null, b.name)
      + '<h3 class="dim-group">What changes<span>Scores out of 100, biggest change first</span></h3>'
      + (changed.length ? changed.map(function (c) {
          return pair(c[0].label, c[0].score, c[1].score, gradeOf(c[0]), gradeOf(c[1]));
        }).join("") : '<p class="scale-note">Nothing. These two builds score the same here.</p>');
    if (same.length) {
      html += '<details class="fold"><summary>' + CHEVRON + same.length + (same.length === 1 ? " score stays" : " scores stay")
        + ' the same</summary>' + same.map(function (d) { return barRow(d.label, d.score, gradeOf(d)); }).join("") + '</details>';
    }
    return html + legalNote(b) + '</div>';
  }

  // ── Over time ──────────────────────────────────────────────────────────────
  // What kind of "over time" a series is. A reader who can't tell a measurement
  // from a forecast from an aging curve has been misled, so it is said in words.
  var BASIS_LABELS = { observed: "measured", projection: "projected", aging: "modeled as the home ages" };

  // One address with the clock moved. The takeaway leads; the dimensions with no
  // series keep their reasons, folded away.
  function timelineCard(data, heading) {
    var series = data.series || {}, labels = data.labels || {}, aging = data.as_of || [];
    var keys = Object.keys(series);
    function name(k) { return labels[k] || k.replace(/_/g, " "); }
    function change(d) {
      if (typeof d !== "number") return "";
      return Math.abs(d) < 0.05 ? '<span class="flat">No change</span>'
        : '<span class="' + (d > 0 ? "up" : "down") + '">' + (d > 0 ? "+" : "−") + Math.abs(d).toFixed(1) + '</span>';
    }
    var says = keys.filter(function (k) { return typeof series[k].delta === "number"; }).map(function (k) {
      var d = series[k].delta, n = Math.abs(d).toFixed(1);
      return name(k) + (Math.abs(d) < 0.05 ? " holds steady" : (d > 0 ? " rises " : " falls ") + n + " points")
        + " (" + (BASIS_LABELS[series[k].basis] || series[k].basis) + ").";
    });
    var graded = aging.filter(function (p) { return typeof p.building_score === "number"; });
    if (graded.length > 1) {
      var g0 = graded[0].building_national_grade, g1 = graded[graded.length - 1].building_national_grade;
      says.push(g0 === g1 ? "The Building grade stays " + g0 + "." : "The Building grade goes from " + g0 + " to " + g1 + ".");
    }
    var html = '<div class="label-card time-card">' + masthead()
      + '<div class="label-head"><div><h2 class="label-title">' + esc(heading) + '</h2>'
      + '<div class="build-line">How this address changes over time</div></div></div>'
      + '<p class="takeaway">' + esc(says.length ? says.join(" ") : "Nothing scored at this address has a time series yet.") + '</p>'
      + (keys.length ? '<p class="scale-note">' + esc(data.legend || "") + '</p>' : "");
    keys.forEach(function (k) {
      var s = series[k], ci = confInfo((data.confidence || {})[k]);
      html += '<h3 class="dim-group">' + esc(name(k)) + '<span>Score out of 100, ' + esc(BASIS_LABELS[s.basis] || s.basis) + '</span></h3>'
        + barGroup("Change", change(s.delta), (s.points || []).map(function (p) {
            return barRow(p.label || p.t, p.score);
          }).join(""));
      // The Building grade moves only because Durability does, so it sits here.
      if (k === "durability" && graded.length) {
        html += barGroup("What that does to the Building grade", '<span class="flat">Rank against US homes</span>',
          graded.map(function (p) {
            var r = Math.round(p.building_score);
            return barRow("As of " + p.year, p.building_score, p.building_national_grade, r + ordSuffix(r));
          }).join(""))
          + '<p class="scale-note">Only Durability moves with the calendar. Energy Efficiency follows the era the '
          + 'home was built in, and the embodied carbon in Environmental Footprint was fixed at construction.</p>';
      }
      if (s.caveat || s.source || ci) {
        html += '<details class="fold"><summary>' + CHEVRON + 'About this data</summary>'
          + (s.caveat ? '<p>' + esc(s.caveat) + '</p>' : "")
          + '<p>' + (ci ? confMark(data.confidence[k]) + ' ' + esc(ci.label) + ' data. ' : "") + esc(s.source || "") + '</p></details>';
      }
    });
    var pit = data.point_in_time || {}, still = Object.keys(pit);
    if (still.length) {
      html += '<details class="fold fold-major"><summary>' + CHEVRON + 'Why ' + still.length
        + (still.length === 1 ? " score has" : " scores have") + ' no trend</summary><dl class="why">'
        + still.map(function (k) {
            // Every reason opens with the same words, which the heading now says once.
            var why = String(pit[k]).replace(/^Point-in-time only( for now)? — /, "");
            return '<dt>' + esc(name(k)) + '</dt><dd>' + esc(why.charAt(0).toUpperCase() + why.slice(1)) + '</dd>';
          }).join("") + '</dl></details>';
    }
    return html + legalNote(data) + '</div>';
  }

  return {
    GRADE_COLORS: GRADE_COLORS, gradeFor: gradeFor, gradeOf: gradeOf, esc: esc,
    WALL_LABELS: WALL_LABELS, UPGRADE_LABELS: UPGRADE_LABELS,
    CONFIDENCE: CONFIDENCE, confInfo: confInfo, compositeConfidence: compositeConfidence,
    CHEVRON: CHEVRON, confDot: confDot, dimRow: dimRow, dimRows: dimRows, costStrip: costStrip,
    renderCard: renderCard, buildSummary: buildSummary, axisNote: axisNote, rowPlace: rowPlace, compareCard: compareCard,
    legalNote: legalNote, DISCLAIMER_FALLBACK: DISCLAIMER_FALLBACK,
    timelineCard: timelineCard
  };
})();
