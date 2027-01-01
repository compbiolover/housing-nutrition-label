# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

**Primary: homebuyers.** They are weighing a specific address and want to know what the listing doesn't tell them: how well the home is likely built, what it costs to run, what hazards it faces, and what surrounds it. When audiences conflict, the homebuyer wins.

**Secondary**, served without overriding homebuyers:

- **Renters:** the same questions, with less control over the building.
- **Developers and researchers:** use the API, CLI, and bulk scoring; check and cite the methodology and accuracy work.
- **Builders and planners:** use what-if builds, density comparison, and infrastructure burden to show what better construction or compact development changes.

## Product Purpose

Housing Nutrition Label gives any U.S. residential address a free, standardized scorecard: thirteen dimensions, each scored 0–100 from public data, with a national grade and percentile. It exists because a home is one of the largest purchases people make and one of the hardest to judge.

Success is **public adoption**: people score homes, share labels, and embed the badge.

## Positioning

- It answers "is it the house, or is it the block?" with two separate headline grades, one for the building and one for the site, where a single composite would hide the difference.
- Scores come entirely from free public data, and the method is published and reproducible.
- Where a public assessment roll is available, the label uses the assessor's observed building record instead of a modeled one, and the resulting accuracy is measured and published.

## Operating Context

- The core flow is to enter an address, place name, or current location, get a label, correct any building details, then share, print, or explore what-if views.
- Views: this home, what-if build, compare builds, density comparison, and change over time.
- A scored location is kept in the page link, so a label can be bookmarked or shared.
- Labels also travel off the site as an embeddable badge, a printable sheet, JSON, CLI output, and bulk CSV.
- Supporting pages cover methodology, accuracy, coverage, examples, setup, and reference.

## Capabilities and Constraints

- **Dimensions, as grouped on the label:**
  - *Building:* Energy Efficiency, Expected Remaining Life, Environmental Footprint.
  - *Site and environment:* Disaster Resilience, Infrastructure Burden, Air Quality, Noise, Walkability, Climate Projections, Solar Potential, Water Quality.
  - *Neighborhood context:* Health Impact, Socioeconomic.
- Disaster Resilience is displayed under the site but depends on both location and construction, and it contributes to both headline grades.
- **Grades:** A ≥ 80, B ≥ 60, C ≥ 40, D ≥ 20, F < 20, on the same thresholds everywhere.
- **Composite:** the mean of all scored dimensions, including the two neighborhood-context ones. The building and site grades exclude those two.
- Residential addresses by default; explicit API/CLI overrides may score positively identified non-residential buildings.
- A score is a modeled estimate for a home like this one at this location. It is not a finding about the condition, safety, value, or insurability of a particular property.
- Current implementation: hand-written HTML, CSS, and JavaScript in `docs/`, published to GitHub Pages with no build step, calling a Python scoring API hosted on Render. This describes today's setup; it is not a binding constraint.
- Source-available under PolyForm Shield 1.0.0.
- **Undecided:** paid offerings and pricing. `research/` holds recommendations only, so do not present them as available.

## Brand Commitments

- The names are **Housing Nutrition Label™** and **HousingLabel.dev**. Use ™, never ®, until a registration issues (`TRADEMARKS.md`).
- **The nutrition-label format is fixed.** The label reads as a standardized, nutrition-facts-style panel, not a generic dashboard.
- **The building/site split is fixed.** The two headline grades stay separate, and Health Impact and Socioeconomic stay out of both because they measure the people nearby rather than the place.
- **The honesty signals are fixed:**
  - The disclaimer travels with every label, on every surface. On the web label its full text folds under a line that still says it is a modeled estimate, not advice, an inspection, or an appraisal.
  - Confidence is shown separately from the grade, so "high confidence" never reads as "good score."
  - A dimension that can't be scored shows as N/A and is left out of the averages. Some dimensions fall back to county or national data first; do not present those as address-level.
  - Accuracy limits are published.

## Evidence on Hand

- **Live product:** <https://housinglabel.dev>; example label image at `docs/img/label-example.png`.
- **Accuracy:** `docs/accuracy.html`, generated from `research/accuracy/results.json`. Results are per jurisdiction. They are not comparable with one another and are not a national accuracy figure.
- **Coverage:** `docs/coverage.html`. As of December 2026 it reports 33 assessor sources reaching 61.0M homes, 42.4% of U.S. housing units, across 317 counties in 23 states and DC. Read the page for current figures before quoting them.
- **Methodology and citations:** `docs/methodology.html` and `research/`.
- **Worked examples:** `docs/examples.html`. Some of its tables are marked illustrative.
- **Not in the repository; do not invent:** testimonials, user counts, customers, press, partner logos, endorsements, or validation against real-world losses. Using federal data does not imply an agency's endorsement.

## Product Principles

1. **Answer the buyer first.** Someone with an address should reach a useful answer before meeting the methodology.
2. **Say which part is the house and which is the place.** Never let one number blur the two.
3. **Show uncertainty as plainly as the score.** Limits, gaps, and confidence are part of the label.
4. **Keep it standard.** The same thresholds and structure at every address make labels comparable.
5. **Make every label fit to travel.** A shared, embedded, or printed label must stand alone, with its meaning and disclaimer intact.

## Accessibility & Inclusion

The target is **WCAG 2.2 AA**. It is a goal for future work; the site has not been audited against it.
