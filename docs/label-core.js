/* label-core.js — the single, dependency-free renderer for the Housing
 * Nutrition Label, shared by index.html, examples.html, and label.html.
 *
 * All three pages are fed by the same live scoring API (`/label`, `/presets`);
 * this module turns one API payload into the label card markup, so there is one
 * implementation of the scores, the data-quality confidence channel, and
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
  // per-dimension `details`); shown when a row is expanded. Sources, datasets and
  // formulas belong on the methodology page, which every row links to.
  var DIM_ABOUT = {
    resilience: "The average yearly dollar loss this home faces from flood, wind and tornado, earthquake, and wildfire, as a share of its value. Lower expected loss scores higher.",
    energy: "How much energy the home needs per square foot each year, from its age, construction, and local climate. Less energy scores higher.",
    durability: "How much life the home's major parts, such as its structure, roof, and systems, should have left, estimated from age, material, and condition. It doesn't check how well they were built or installed. More life left scores higher.",
    environmental: "The home's yearly climate footprint: carbon from its energy use and its building materials, and water use. A smaller total scores higher.",
    infrastructure: "What this home pays in property tax and utility fees, compared with what it costs the public to serve it with roads, water, sewer, fire, and police. The typical US home covers about two-thirds of its cost. Covering more scores higher.",
    health: "How healthy the people in this neighborhood are, across chronic disease and other health measures, compared with neighborhoods nationwide. A healthier neighborhood scores higher.",
    air_quality: "Fine-particle and ozone pollution in the neighborhood, plus the county's radon risk, compared with the rest of the country. All three are harmful to breathe, so lower levels score higher.",
    noise: "The share of people in the neighborhood exposed to loud noise from aircraft, highways, and trains, compared with the rest of the country. Quieter scores higher.",
    socioeconomic: "Poverty, income, housing costs, education, and unemployment in the neighborhood, compared with neighborhoods nationwide. Higher income and education raise the score; more poverty, unemployment, and housing-cost strain lower it.",
    walkability: "How easy it is to run daily errands on foot and by transit. More walkable scores higher.",
    climate: "How exposed this location is to worsening climate hazards by mid-century. Less projected hazard scores higher.",
    solar: "How much electricity rooftop solar panels would make here, compared with the rest of the country. Sunnier scores higher.",
    water: "How many people on public water here were recently served by a system that broke a health-based drinking-water rule. Fewer scores higher. Private wells aren't covered."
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
  // present value of a modeled running-cost gap — around $90 a year — so "to run"
  // and the referent ("than a typical home here") stay with the number.
  //
  // With `subject` (Compare) everything shows. On the label itself the per-year
  // figure, the range and the scope fold away under the headline.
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
    var perYear = "about " + fmtMoney(Math.round(Math.abs(pv / annuityFactor(30, 0.04)) / 10) * 10) + " a year";
    var vs = (same ? "as " : "than ") + esc(baseline.label || "a typical comparable here");
    var band = same ? "" : '<div class="cost-band">' + fmtK(lo) + '–' + fmtK(hi) + ' ' + dir
      + ' depending on how future costs are weighed</div>';
    var note = '<div class="cost-note">Counts energy bills and likely disaster losses only &mdash; not the '
      + 'purchase price, property tax, or upkeep. In today’s dollars.</div>';
    if (subject) {
      return '<div class="cost-strip"><div class="cost-cap">Cost to run, over a 30-year mortgage</div>'
        + '<div class="cost-delta">' + head + '</div>'
        + '<div class="cost-vs">' + vs + (same ? "" : ' &mdash; ' + perYear) + '</div>' + band + note + '</div>';
    }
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
    return part("cost", "cost-strip", '<div><h3 class="part-cap">' + head + ' over 30 years</h3><p class="part-sub">' + vs
        + (monthly != null ? '. Energy bill about <strong>$' + Math.round(monthly) + ' a month</strong>' : "") + '.</p></div>',
      (same ? "" : '<div class="cost-vs">That is ' + perYear + ', over a 30-year mortgage.</div>') + band + secLine + note);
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
  // per-dimension numbers from the API + the data-quality tier + the way to the method.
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
      // The API's note is written for people checking the method, so it lives on the
      // methodology page. The one part that is about THIS home stays: a score built on
      // area typicals. ponytail: matches the note's wording (test_confidence.py pins it).
      var standin = /neighborhood typical/.test((data.confidence_notes || {})[d.key] || "");
      html += '<p class="dim-prov">' + confMark((data.confidence || {})[d.key]) + ' Data quality: '
        + '<strong>' + esc(ci.label) + '</strong>.' + (standin ? ' This uses typical values for the area, not a record of '
          + 'this home, so the grade could be off. Entering the home\u2019s real details helps.' : '') + '</p>';
    }
    if (about) {
      // A new tab, so the label and whatever is open on it stay put.
      html += '<p class="dim-more"><a href="methodology.html#' + d.key.replace("_", "-") + '" target="_blank" rel="noopener">How '
        + esc(d.label) + ' is scored<span class="lf-sr-only"> (opens in a new tab)</span></a></p>';
    }
    return html;
  }

  // ── Folding parts and rows — native <details> ─────────────────────────────
  // Native <details> gives free mobile-tap, mouse-click, and keyboard/screen-reader
  // support with no JS wiring and no inline handlers (CSP-safe).
  //
  // A `part` is a section of the label: a headline grade over its scores, the cost
  // working, the key, the disclaimer. Its summary has to make sense closed, and
  // paper prints it open (see beforeprint below and @media print). `data-open` is
  // the key label-form.js uses to keep a reader's folds across a repaint.
  var CHEVRON = '<svg class="dim-chevron" viewBox="0 0 18 18" aria-hidden="true"><path d="M6.5 3.5 12 9l-5.5 5.5"/></svg>';
  function part(key, cls, summary, body, open) {
    return '<details class="part ' + cls + '" data-open="' + key + '"' + (open ? " open" : "") + '><summary>' + CHEVRON
      + summary + '</summary><div class="part-body">' + body + '</div></details>';
  }

  // A row is one line, like a food label's: name, score, grade. Expanding it gives
  // what it measures and the numbers behind it. Only an exception earns a word
  // beside the name: weak data, or a figure that fell back to the county or the
  // nation and so must not pass as this address.
  function rowFlag(d, data) {
    var flags = [], place = rowPlace((data.location_notes || {})[d.key]);
    if (place === "County figure" || place === "National average") flags.push(place);
    if ((data.confidence || {})[d.key] === "low") flags.push("Low data");
    return flags.length ? ' <span class="dim-flag">' + flags.join(", ") + '</span>' : "";
  }
  function dimRow(d, data) {
    var scored = d.score != null, sc = Number(d.score), g = gradeOf(d);
    if (!isFinite(sc)) sc = 0;
    sc = Math.max(0, Math.min(100, sc));
    // Score and grade, not "48.5 / C" — a slash between them reads as a
    // fraction ("48.5 out of C").
    return '<details class="dim-row" data-dim="' + esc(d.key) + '" data-open="' + esc(d.key) + '"><summary class="dim-summary">'
      + CHEVRON + '<span class="dim-name">' + esc(d.label) + (scored ? rowFlag(d, data) : "") + '</span>'
      + (scored ? '<span class="dim-score">' + sc.toFixed(1)
          + (g ? '<span class="grade grade-' + g.toLowerCase() + '">' + esc(g) + '</span>' : '') + '</span>'
        : '<span class="na">Not scored here</span>')
      + '</summary><div class="dim-detail">'
      + (scored ? "" : '<p class="dim-about">No data for this address, so it is left out of the overall score.</p>')
      + dimDetail(d, data) + '</div></details>';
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
  //
  // So each headline grade IS the heading of the scores behind it, and context is
  // a third heading with no grade on it.
  function rowsOf(data, kind) { return (data.dimensions || []).filter(function (d) { return d.kind === kind; }); }
  function rowList(dims, data) {
    return '<div class="rows-head"><span class="dim-hint">Open a row for details</span><strong>Score out of 100</strong></div>'
      + dims.map(function (d) { return dimRow(d, data); }).join("");
  }
  // What a closed grade still says: its weakest and strongest score.
  function extremes(dims) {
    var s = dims.filter(function (d) { return typeof d.score === "number"; })
      .sort(function (a, b) { return a.score - b.score; });
    if (s.length < 2) return "";
    return [["Lowest", s[0]], ["Highest", s[s.length - 1]]].map(function (x) {
      return '<span>' + x[0] + ': <strong>' + esc(x[1].label) + ', ' + gradeOf(x[1]) + '</strong></span>';
    }).join(" ");
  }

  // Two facts, not one: how the overall number was built (an average over only the
  // dimensions that could be scored — so two addresses with different coverage
  // aren't strictly comparable), and how solid the underlying data is. Joining
  // them with a middot made them look like the same kind of claim.
  function compositeConfLine(data) {
    var cc = compositeConfidence(data);
    if (!cc) return "";
    // Per grade, not one overall tier: well-sourced site data was vouching for a
    // building made of typical defaults.
    var tiers = [["Building", "construction"], ["Site", "location"]].map(function (g) {
      var c = compositeConfidence(data, g[1]);
      return c && '<span class="cc-tier">' + g[0] + ' ' + confMark(c.tier) + ' ' + confInfo(c.tier).label + '</span>';
    }).filter(Boolean);
    var missing = (data.dimensions || []).filter(function (d) { return d.score == null; })
      .map(function (d) { return d.label; });
    return '<div class="composite-conf"><div class="cc-avg">The average of '
      + (cc.nScored === cc.nTotal ? "all " + cc.nTotal : cc.nScored + " of " + cc.nTotal) + ' scores.'
      + (missing.length ? ' Not scored: ' + esc(missing.join(", ")) + '.' : "") + '</div>'
      + '<div class="cc-conf">Data quality: ' + tiers.join(" &middot; ") + '</div></div>';
  }

  // The keys, for whoever wants them: grade bands, why rows and headline grades can
  // differ, and what data quality means.
  var GRADE_RANGE = { A: "80+", B: "60–79", C: "40–59", D: "20–39", F: "0–19" };
  function howToRead(ranked) {
    return part("read", "part-read", '<h3 class="part-line">How to read this label</h3>',
      '<div class="legend">' + ["A", "B", "C", "D", "F"].map(function (g) {
          return '<span><span class="swatch" style="background:' + GRADE_COLORS[g] + '"></span>'
            + '<b>' + g + '</b> ' + GRADE_RANGE[g] + '</span>';
        }).join("") + '</div>'
      + (ranked ? '<p class="scale-note">The Building and Site grades are ranks against US homes. The scores inside '
          + 'them are out of 100, so several C scores can still add up to a low rank.</p>' : "")
      + legendHtml());
  }
  function legendHtml() {
    return '<div class="conf-legend">' + ["high", "moderate", "low"].map(function (t) {
        return '<span class="cc-tier">' + confMark(t) + ' ' + CONFIDENCE[t].label + '</span>';
      }).join(" ") + ' Data quality is how solid the data is, not how good the score is.</div>';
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
  // The paragraph folds, but its point never does: the summary line is the notice a
  // screenshot carries, so keep it a statement ("a modeled estimate, not advice…"),
  // not the word "Disclaimer". tests/test_disclaimer.py pins that.
  var DISCLAIMER_LINE = "A modeled estimate, not advice, an inspection, or an appraisal";
  function legalNote(data) {
    var text = (data && data.disclaimer) || DISCLAIMER_FALLBACK;
    return part("legal", "label-legal", '<span class="part-line">' + DISCLAIMER_LINE + '</span>', '<p>' + esc(text) + '</p>')
      + printStamp();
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
  // Closed parts open for paper, where nobody can tap them, and close again after.
  // The print stylesheet does the same through ::details-content; this covers
  // browsers without it. Rows (.dim-row) print as the reader left them.
  if (typeof window !== "undefined" && window.addEventListener) {
    var opened = [];
    window.addEventListener("afterprint", function () {
      opened.splice(0).forEach(function (el) { el.open = false; });
    });
    window.addEventListener("beforeprint", function () {
      Array.prototype.forEach.call(document.querySelectorAll(".part:not([open])"), function (el) {
        el.open = true; opened.push(el);
      });
      var d = printDate(), nodes = document.querySelectorAll(".print-date");
      for (var i = 0; i < nodes.length; i++) nodes[i].textContent = d;
      nodes = document.querySelectorAll(".print-link");
      for (i = 0; i < nodes.length; i++) nodes[i].textContent = pageLink();
    });
  }


  // The two headline axes. The composite alone answers neither question a buyer
  // has — a well-built house on a hard site and a poor one on an easy site average
  // to the same middling number, and the reader cannot tell which they are looking
  // at. Both letters are national percentiles ("beats N% of US homes"), so they are
  // directly comparable to each other.
  // "51th pct". Both axes are percentiles, so the suffix is data-dependent and
  // cannot be a fixed string in the markup.
  function ordSuffix(n) {
    if (n % 100 >= 11 && n % 100 <= 13) return "th";
    return { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th";
  }

  function sections(data) {
    var axes = [
      { cap: "The building", kind: "construction", score: data.construction_score,
        grade: data.construction_national_grade },
      { cap: "The site", kind: "location", score: data.location_score,
        grade: data.location_national_grade }
    ];
    var ranked = axes.some(function (a) { return a.score != null; });
    var html = axes.map(function (a, i) {
      var dims = rowsOf(data, a.kind), g = a.grade || "\u2014";
      // A guessed year built can leave the Building grade spanning letters. The range is the grade.
      var span = a.kind === "construction" && a.score != null ? data.construction_range : null;
      if (span) g = span.grades;
      if (!ranked && !dims.length) return "";
      var pct = a.score == null ? null : Math.round(span ? span.high : a.score);
      var also = a.kind === "location" && dims.some(function (d) { return d.key === "resilience"; })
        ? '<p class="scale-note">Disaster Resilience counts toward both Building and Site.</p>' : "";
      // The first one starts open: three rows, and proof that the grades open.
      return part(a.kind, "axis-cell", '<div><h3 class="axis-cap">' + a.cap + '</h3><p class="part-sub">' + (span ? "A range, because the year built is a neighborhood typical." : extremes(dims)) + '</p></div>'
        + (ranked ? '<div class="axis-num">' + (pct == null ? "N/A" : (span ? Math.round(span.low) + "\u2013" : "") + pct + ordSuffix(pct) + '<span class="axis-pct">percentile</span>') + '</div>'
          + '<div class="grade-xl' + (span ? " grade-span" : "") + '" style="background:' + (GRADE_COLORS[g] || "#64748b") + ';color:' + (GRADE_INK[g] || "#ffffff") + '">' + esc(g) + '</div>' : ""),
        rowList(dims, data) + also, i === 0);
    }).join("");
    if (ranked) html = '<div class="axis-pair"><div class="axis-lead">Ranked against US homes</div>' + html + '</div>';
    else if (html) html = '<div class="axis-rows">' + html + '</div>';
    var context = rowsOf(data, "context");
    if (context.length) {
      html += part("context", "axis-cell", '<div><h3 class="part-cap">Neighborhood context</h3>'
        + '<p class="part-sub">Health and socioeconomic scores. Not counted in Building or Site; included in Overall.</p></div>',
        rowList(context, data));
    }
    // A payload that predates `kind` still shows every score.
    var loose = (data.dimensions || []).filter(function (d) { return !/^(construction|location|context)$/.test(d.kind); });
    return html + (loose.length ? rowList(loose, data) : "");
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

    var heading = opts.heading || loc.label || (h.lat + ", " + h.lon);
    // The scored/total count is stated in words under the composite ("the average
    // of the 12 dimensions we could score here, out of 13"), so the bare "12/13
    // dimensions" here was the same fact twice, in the more cryptic form.
    var metaParts = [];
    if (loc.county_name) metaParts.push(esc(loc.county_name));

    var subline = opts.subline != null ? opts.subline : esc(buildSummary(data));

    // Detected building context (NSI 2026). Shown only for multi-unit buildings — for
    // a single-family home it just confirms the default assumption, so it's noise.
    var st = data.structure, structLine = "";
    if (st && (st.structure_type === "multifamily" || (st.num_units && st.num_units > 1))) {
      var sbits = [(st.num_units ? st.num_units + "-unit " : "multi-unit ") + "building"];
      if (st.stories) sbits.push(st.stories + (st.stories === 1 ? " story" : " stories"));
      structLine = "Detected here: " + esc(sbits.join(" · ")) + " (" + esc(st.source || "NSI 2026") + ")";
    }

    var html = '<div class="label-card">' + masthead() + '<div class="label-head"><div>'
      + '<h2 class="label-title">' + esc(heading) + '</h2>'
      + (metaParts.length ? '<div class="meta">' + metaParts.join(" &middot; ") + '</div>' : "")
      + (subline ? '<div class="build-line">' + subline + '</div>' : '')
      + (structLine ? '<div class="build-line">' + structLine + '</div>' : '')
      + '</div></div>';

    // Caveats change how a specific row should be read ("Infrastructure Burden
    // falls back to the pilot cost model"), so they land before the numbers they
    // qualify, and never fold.
    (data.caveats || []).forEach(function (c) {
      html += '<div class="insight warn card-caveat">' + esc(c) + '</div>';
    });
    // The pair leads. The composite averages the two questions a buyer has into a
    // number that answers neither, so it follows, smaller, as the total.
    html += sections(data);
    // "59.9" alone is not a quantity — readers guess percent, price, or index.
    // The denominator and the caption say what it is before the grade chip has to.
    html += '<div class="overall"><div><span class="composite-cap">Overall</span> <span class="composite-num">'
      + (comp == null ? "N/A" : comp.toFixed(1)) + (comp == null ? "" : '<span class="of100">/100</span>') + '</span>'
      + compositeConfLine(data) + '</div><span class="grade-lg" style="background:' + color + ';color:' + ink + '">'
      + esc(compGrade) + '</span></div>';
    html += costStrip(data.cost, data.baseline_cost, data.detached_cost, m.est_monthly_energy_cost);
    html += howToRead(data.construction_score != null || data.location_score != null);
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
      // The Building grade moves only because Expected Remaining Life does, so it sits here.
      if (k === "durability" && graded.length) {
        html += barGroup("What that does to the Building grade", '<span class="flat">Rank against US homes</span>',
          graded.map(function (p) {
            var r = Math.round(p.building_score);
            return barRow("As of " + p.year, p.building_score, p.building_national_grade, r + ordSuffix(r));
          }).join(""))
          + '<p class="scale-note">Only Expected Remaining Life moves with the calendar. Energy Efficiency follows the era the '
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
    CHEVRON: CHEVRON, renderCard: renderCard, buildSummary: buildSummary, compareCard: compareCard,
    legalNote: legalNote, DISCLAIMER_FALLBACK: DISCLAIMER_FALLBACK,
    timelineCard: timelineCard
  };
})();
