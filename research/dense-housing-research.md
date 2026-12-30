# Supporting Dense Housing (Apartments, Townhomes, Condos) — Research & Roadmap

Research backing the roadmap item: *"properly support housing that is denser than
single-family detached — apartments, townhomes, and condominiums."* Today the label
is built entirely on single-family detached parcels and silently mis-scores anything
denser. This document records the diagnosis (what breaks and why), a multi-source
methodology review (how dense housing *should* be scored), the key design decision,
and a phased implementation plan.

---

## Bottom line

The engine has **no concept of building/structure type.** A dense address is scored as
a one-unit, 2,000-sqft detached house on its own lot, with its home value guessed from
the county single-family median. "Multi-unit" support today is a single arithmetic
trick — `build_parcel_row` divides only *value* and *lot acreage* by the unit count —
so of the nine dimensions **only Infrastructure meaningfully responds to density,
Environmental shifts slightly, and Energy does not respond at all** (despite the docs
advertising a shared-wall bonus that isn't implemented).

Fixing this is a **multi-PR program** with one foundational unlock — **detecting the
structure type and unit count from an address** (national datasets exist: FEMA USA
Structures, the USACE National Structure Inventory) — and then adopting established
per-dimension methods (FEMA Hazus occupancy classes, ENERGY STAR / ResStock multifamily
benchmarks, condo "value-per-door" valuation). The pivotal design choice is the **unit
of analysis**: score a *representative dwelling unit in its building context*.

---

## Part 1 — Diagnosis: why it doesn't work today

### Root cause: zero structure-type awareness
Nothing in `src/housing_label` branches on building type. A tree-wide search for
`condo|apartment|multifamily|townhome|structure_type|land_use|NUMUNIT` finds only doc
strings and the hidden `duplex`/`quadplex` presets. The Shelby CAMA field that encodes
style (`STYLE`) is ingested (`ingest/shelby_parcels.py:43`) and preserved
(`ingest/clean.py:15`) but **never read by any model**; the condo-unit fields
(`UNITNO`, `UNITDESC`) are dropped in cleaning (`ingest/clean.py:42`); and the pipeline
pulls only the single-family dwelling table `ASSR_DWELDAT`, never the commercial /
multifamily tables. Every model treats its input as one detached dwelling with its own
roof, foundation, exterior shell, and yard.

### The "multi-unit = fraction of a single-family home" model
`build_parcel_row` (`simulate/dimensions.py:126-150`) is the only place the unit count
is read into the model, and it divides **only** two fields:

```python
per_unit_acres = float(cfg.get("lot_acres", 0.25)) / units
per_unit_value = float(cfg.get("value", 160_000)) / units
# SFLA (sqft), EXTWALL, BSMT, COND, GRADE, YRBLT: unchanged, taken as per-unit
```

So `units` moves the label through exactly two channels: per-unit **value** (→
Infrastructure tax revenue and dollar EALs) and per-unit **lot acreage** (→
Infrastructure DU/acre and Environmental outdoor water).

### Per-dimension response to `units` today
| Dimension | Responds to units? | How |
|---|---|---|
| Infrastructure | **Yes (primary)** | `lot ÷ units` → DU/acre → road/water/police cost curves; fiscal ratio rises with density |
| Environmental | Weakly | smaller per-unit lot → less outdoor irrigation water |
| Energy | **No** | detached SF archetype; **no party-wall / shared-system term exists** |
| Resilience | No (score) | EAL-rate based; only the dollar loss scales with per-unit value |
| Durability, Health, Socioeconomic, Walkability, Climate | No | unit-blind |

### Docs-vs-code discrepancy (a correctness bug)
`methodology.html:96` and `examples.html:277` advertise a *"multi-unit shared-wall
bonus: 2 units = 0.85×, 3–4 = 0.80×, 5+ = 0.75×"* and *"the shared-wall efficiency bonus
cuts energy 25%."* **Neither exists in the engine.** The real `ENVELOPE_EUI_FACTOR` is
`{"icf": 0.92, "sip": 0.95}` and there is no unit-count factor anywhere. The declining
"Energy/Unit/Mo" figures in the examples table come only from the presets' smaller
per-unit sqft, not from any shared-wall model.

### Prioritized failure modes (what a real dense address gets wrong)
- **P0 — no type/units signal from an address.** The geocoder returns neither; the web
  form has no units or building-type field; everything defaults to `units=1, sqft=2000`
  detached (`simulate/location.py:41-57`, `house.py:665`, `dimensions.py:126`).
- **P0 — value auto-fill is the ACS single-family/owner-occupied median** (B25077,
  `house.py:1502-1507` → `propertytax.py:84-93`). For an apartment building every dollar
  figure is off by ~N units; for a condo the per-unit split double-divides a value that
  is already one unit. **Partially fixed:** `build_parcel_row` no longer divides an
  auto-filled median (a per-home figure, flagged by `value_source == AUTOFILL_VALUE_SOURCE`)
  across the unit count — that double-division was collapsing the Infrastructure fiscal
  ratio to a 0.0 / F for a multi-unit address. An explicit *total-building* value still
  divides. The remaining Phase 3 work is a real per-unit / value-per-door basis (a
  single-family median is still only an approximation of an apartment's per-door value).
- **P1 — Durability** credits each stacked unit its own roof/foundation/structural shell
  (`durability.py:116-125`) — meaningless for a 4th-floor condo.
- **P1 — Energy** uses NREL ResStock detached-single-family archetypes with no
  party-wall credit (`energy.py:101-108,166`), biasing attached forms to *higher* EUI →
  *worse* Energy scores, the opposite of reality.
- **P1 — Infrastructure** hard-codes "1 dwelling unit per parcel"
  (`infrastructure.py:47-49,338-339`) and extrapolates Memphis-sprawl cost curves past
  their calibration for true mid-rise density.
- **P2 — Resilience** fragility is wood-frame-detached (Hazus wood-frame damage ratios;
  no mid-rise concrete/steel construction type; per-parcel flood exposure applied to
  every floor of a stacked building). **P2 — Environmental** assumes a private yard and a
  fixed 2.65 occupancy (`environmental.py:155,246-271`; `RMBED` forced to NaN).
- **P3 — UI** exposes only 5 single-family presets plus a "compare 1–4 units" what-if;
  the multi-unit presets exist but are hidden from the website.

**Summary:** a townhome is the *least* wrong (detached-ish, own roof, fee-simple). A
condo is scored as if it owned the whole building. An apartment building is outside the
model's universe entirely.

---

## Part 2 — The key design decision: unit of analysis

Score a **representative dwelling unit in its building context.** Introduce explicit
`structure_type` (detached / townhome / low-rise MF / mid-rise / high-rise), `num_units`,
and `stories`; each dimension then uses the *unit* where the resident experiences it
(interior systems, in-unit energy, the unit's value) and the *building* where physics is
shared (structural shell, roof, foundation, party walls, central systems, density).

- **Condo** — owned per unit; value = the unit; shell/roof/systems = building. Score the
  unit; attribute shared elements at building level.
- **Apartment** — whole-building income property; the resident still occupies one unit.
  Score a representative unit; value via income / "value-per-door", not the SF median.
- **Townhome** — attached fee-simple; a narrow single-family **plus** a party-wall energy
  credit. Closest to today's model.

*Alternatives:* whole-building-only (loses the per-unit view the label is about) and
strict per-unit (can't represent shared physics) — both rejected. This framing is the
crux to confirm before the Phase 2 per-dimension build.

---

## Part 3 — Per-dimension methodology (adopt, don't invent)

- **Structure/type detection** — spatially join the geocoded point to a national
  building dataset (below) for occupancy type, stories, and footprint; layer assessor
  land-use codes where available.
- **Resilience** — use **FEMA Hazus occupancy classes**: RES1 (single-family) vs
  RES3A–RES3F (multifamily, binned by unit count), each with its own depth-damage and
  fragility functions; add mid-rise concrete/steel/podium construction types; make flood
  exposure floor-aware (upper units are safer); base the dollar loss on the correct value.
- **Energy** — the real **attached/party-wall envelope credit** (attached and stacked
  units have far less exterior surface per unit) plus **multifamily EUI archetypes**
  (NREL ResStock multifamily; ENERGY STAR Portfolio Manager multifamily national median
  source EUI ≈ 106 kBtu/sqft/yr), and central-system representation. This is where the
  promised shared-wall bonus becomes real and defensible.
- **Durability** — shared systems (roof, foundation, shell) attributed at building level;
  unit-level systems (interior finishes, in-unit HVAC / water heater) per unit.
- **Environmental** — per-unit / per-capita framing (multifamily is greener per unit:
  shared walls, smaller units, less exterior); drop private-yard irrigation for stacked
  units; occupancy from actual bedroom count.
- **Infrastructure** — use the real unit count for DU/acre instead of the `lot÷units`
  proxy; fix the revenue side to per-unit value × units; recalibrate/flag cost curves for
  genuine mid-rise density.
- **Value/tax** — condo = per-unit comparable value (don't re-divide); apartment =
  income / value-per-door; stop applying the SF owner-occupied median to dense buildings.
- **Location dimensions** (health, socioeconomic, walkability, climate) — unchanged; they
  are already location-only and unit-agnostic.

---

## Part 4 — External data sources

Structure type + unit count (the foundational enabler):
- **FEMA USA Structures** — ~125M building footprints with occupancy type
  (`OCC_CLS` / `PRIM_OCC`), public, national. <https://gis-fema.hub.arcgis.com/pages/usa-structures>
- **USACE National Structure Inventory (NSI)** — ~123M structures with stories, square
  footage, and occupancy type, public, national.
  <https://www.hec.usace.army.mil/confluence/nsi/>
  - **We are using the 2022 release for now** (noted 2026-12-30). The NSI API has answered
    404 since about 2026-12-25, with no word on when it returns. The 2022 state
    GeoPackages are still up: 50 states plus DC, one zip per state FIPS code (Hawaii is
    15), about 12 GB zipped in all. Call anything built from them 2022 data.
  - Download them all (into `nsi_2022/`, which git ignores) with:

    ```bash
    mkdir -p nsi_2022 && cd nsi_2022
    for s in 01 02 04 05 06 {08..13} {15..42} {44..51} {53..56}; do
      curl -fO --retry 3 -C - "https://nsi.sec.usace.army.mil/downloads/nsi_2022/nsi_2022_$s.gpkg.zip"
    done
    ```

  - Each zip holds one `nsi` point layer (EPSG:4326) with the API's column names, except
    that there is no `resunits`.
  - **How labels read it:** `scripts/build_nsi_2022.py` packs the state files into one
    `nsi_2022.bin`, attached to the `nsi-2022` GitHub release, plus a small index that
    ships with the package. `enrich/structure.py` downloads only the tiles around the
    address. The API is no longer called; going back to it means restoring `_nsi_query`.
  - **Unit counts are estimates.** Without `resunits`, a building gets its class's typical
    count, or floor area / 750 sq ft for the open-ended 50+ class.
  - For 2026 state files, email the NSI helpdesk (nsi@usace.army.mil). The API's current
    address is still `https://nsi.sec.usace.army.mil/nsiapi/`; it has not moved.
- **Census Bureau** address / housing-unit counts by block; assessor land-use codes
  (jurisdiction-specific; e.g. NY 210 one-family vs 411 apartment).

Per-dimension methodology:
- **FEMA Hazus** occupancy classes RES1 / RES3A–F and their damage functions.
  <https://www.fema.gov/floodplain-management/tools-resources/hazus>
- **DOE ENERGY STAR Portfolio Manager** multifamily benchmarking + **NREL ResStock**
  multifamily archetypes. <https://www.energystar.gov/buildings/benchmark>,
  <https://resstock.nrel.gov/>
- Condo/apartment valuation: "value-per-door" and income-capitalization approaches
  (Appraisal Institute, *The Valuation of Condominiums, Cooperatives, and PUDs*).

---

## Part 5 — Phased roadmap

- **Phase 0 — Correctness floor + honesty (this PR).** Remove the false shared-wall
  energy claim from the docs; add a caveat that fires for multi-unit input warning that
  several dimensions use single-family assumptions; commit this research doc.
- **Phase 1 — Detect structure type + unit count from an address (implemented).**
  `enrich/structure.py` queries the **USACE NSI** live API (keyless) for the nearest
  structure, mapping Hazus `occtype` → `structure_type` plus `resunits`/`num_story`/
  `bldgtype`. `resolve_location` populates `structure_type`/`num_units`/`stories`/
  `bldg_material` on `Location`; the payload exposes a `structure` block; the
  dense-housing caveat now fires on *detected* multi-family (not just a `units` param);
  the label shows a "Detected here: N-unit building" line; and the home-page form gained
  a dwelling-units field. Detection is informational — the scores are still modeled
  single-family (flagged by the caveat); Phase 2 lets it drive scoring.
- **Phase 2 — Per-dimension multifamily methodology** (Resilience / Energy / Durability /
  Environmental / Infrastructure) per Part 3, on the confirmed *representative-unit-in-
  building-context* framing.
  - **Energy — implemented.** A shared-wall EUI credit (`attachment_eui_factor` in
    `simulate/dimensions.py`) lowers a unit's energy use for attached/stacked homes —
    ~10% (duplex) to ~27% (20+ units), tracking EIA RECS. The building's unit count is
    the caller's explicit `units` when > 1, else the detected multi-family count; it
    threads through `compute_construction_dimensions` → `_adjusted_energy` and flows into
    the energy score, monthly cost, and environmental operational carbon. The caveat now
    drops Energy from the single-family-assumption list.
  - **Resilience — implemented.** For a detected multi-family building, its structural
    material (`_MATERIAL_RESILIENCE` in `simulate/house.py`) drives the construction
    resilience factors instead of the single-family type — reinforced concrete/steel for
    a mid-rise, load-bearing masonry otherwise — because a concrete or steel frame is far
    more wind-, seismic-, and fire-resistant than wood (FEMA Hazus building types). Flood
    exposure is also **floor-aware** (`flood_floor_factor`): a representative unit averaged
    over the building's `stories` carries ~1/stories of the ground-floor exposure (FEMA
    P-259), floored at 0.15. A wood-framed multi-family keeps the single-family factors.
    The `structure` dict (type, material, stories) threads from `build_label_parts` into
    `simulate`. The caveat now drops Resilience from the single-family-assumption list.
  - **Durability — implemented.** For a detected multi-family building, the shared
    structural shell (foundation, frame, load-bearing walls) is a building-level element,
    not one house's wood frame, so its service life is driven by the detected material
    (`_MF_SHELL_SERVICE_LIFE` in `enrich/durability.py`): concrete/steel 120 yr, masonry
    110 yr, vs the 100 yr wood-frame baseline (ISO 15686 / CIRIA design service lives). Only
    the 0.30-weighted `structural_shell` component is lengthened (via `age_basket`'s
    `shell_life` override); the shorter-cycle unit-level systems (roof, interior finishes,
    in-unit HVAC/water heater) keep their per-unit schedules, and wood/unknown multi-family
    keeps the baseline. `mf_material` threads through `compute_construction_dimensions` →
    `model_parcel_durability`. The caveat now drops Durability from the single-family list.
  - **Infrastructure — implemented (density side).** `build_parcel_row` already splits
    lot area per unit for an explicit unit count; the gap was a building only *detected*
    as multi-family (no entered units), which was scored as one detached home on the lot.
    `compute_construction_dimensions` now folds the detected unit count (`mf_units`) into
    the DU/acre density (scaling the infra row's `CALC_ACRE`), so a detected apartment's
    shared land and services amortize across its real units instead of reading as
    single-family sprawl. Only the density changes; the per-unit *value/tax basis* is
    still the single-family county median and is deferred to Phase 3 (value-per-door /
    per-unit comparable). The caveat now says Infrastructure reflects the building's unit
    density, with the value basis as the remaining approximation.
  - **Environmental — implemented (water side).** A unit in a stacked/attached
    multi-unit building carries no private-yard irrigation, so `water_use_gal_yr`
    (`enrich/environmental.py`) drops the outdoor load when `is_multifamily` — its
    water footprint is indoor-only, making an apartment/condo unit greener on water
    than a detached home of the same size (per-unit/per-capita framing the plan
    called for). `compute_construction_dimensions` sets the flag from the effective
    unit count (explicit > 1 or a detected multi-family). Occupancy still uses the
    bedroom-count proxy (national default when bedrooms are unknown), since detection
    doesn't carry per-unit bedrooms; noted for a future refinement. The caveat now
    lists Environmental among the building-context dimensions.
  - **Phase 2 is complete** for all construction-driven dimensions (Energy,
    Resilience, Durability, Infrastructure, Environmental). The remaining dense-
    housing dollar error is the per-unit value basis (Phase 3).
- **Phase 3 — Value / tax basis** — the single-family median value applied to dense
  buildings is the last major dollar error; folds the Infrastructure revenue side in too.
  - **Data layer implemented (3a).** A per-unit "value-per-door" is derived by the
    standard apartment income / cap-rate method: `value = annual_rent × occupancy ×
    (1 − opex) / cap_rate`. `data/multifamily_value.py` (mirroring `propertytax.py`)
    reads a bundled `rent_county.csv` — ACS B25064 median gross rent, built by
    `scripts/build_rent.py` — and applies bundled constants (occupancy 0.93, opex 0.40,
    cap rate 0.055; CBRE/Statista/Census-sourced). A `monthly_rent` override is the
    **HUD-FMR seam**: a future `fmr_county.csv` (HUD Fair Market Rents, 40th-percentile
    market rent, the preferred input — HUD's bulk files are keyless but were blocked by
    egress policy at build time) drops in with no formula change. Not yet wired into
    scoring — that is 3b.
  - **Wiring implemented (3b).** `build_label_parts` auto-fill now branches on the
    detected structure: a **multi-family** address uses `value_per_door_for_county`
    (income-based value-per-door) instead of the single-family owner median, tagged
    `value_source = VALUE_PER_DOOR_SOURCE`. `build_parcel_row` treats both auto-fill
    sources (median and value-per-door) as already-per-unit via `_PER_UNIT_VALUE_SOURCES`,
    so neither is re-divided across units. Effect: a detected LA apartment is valued at
    ~$220k/door (income estimate) rather than the ~$732k county single-family median —
    each unit is no longer priced as a whole house. Caveat/methodology updated; a
    single-family or manual-unit address keeps the median.
  - **Dollar-EAL consistency implemented (3c).** `simulate()` used raw `cfg["value"]`
    for the dollar EAL, so a multi-unit label mixed whole-building loss dollars with a
    per-unit infrastructure basis. A shared `per_unit_home_value(cfg)` now backs both
    `build_parcel_row` and the EAL: a total-building value is split across units, an
    already-per-unit auto-fill (median / value-per-door) is used as-is. Every dollar
    figure on the label is now on the same representative-unit basis (e.g. a $500k
    quadplex: EAL on $125k/unit, matching the fiscal ratio, not the whole $500k).
    Single-family is unchanged.
  - **Phase 3 core complete** (3a data, 3b wiring, 3c dollar consistency). Remaining
    optional Phase 3 work: a multifamily/commercial **assessment class** (5+ units
    often assessed at a higher ratio) and swapping in **HUD FMR** rent via the seam.
- **Trust caller-entered structure (detection-miss fallback).** NSI mislabels many
  garden-apartment complexes as clusters of single-family structures (verified: 3720
  Spruce Ridge Way, Knoxville → 93 identical `RES1` at the address, no `RES3` to find),
  so nearest-structure detection can't recover multi-family there. Fix: an
  `effective_structure(cfg, location)` helper (`simulate/dimensions.py`) merges a
  caller-entered unit count / `bldg_material` / `stories` over the NSI reading and
  treats **units > 1 as multi-family** even when NSI didn't. A declared multi-unit
  building now gets value-per-door (only needs county rent); entering the shell
  **material** and **height** additionally drives Resilience (material factors +
  floor-aware flood) and Durability (shell service life). When those aren't supplied,
  the caveat prompts for them instead of silently using single-family assumptions.
  Exposed as `--building-material`/`--stories` (CLI), `bldg_material`/`stories`
  (API `/label`), and **Building material + Stories inputs on the web form**
  (`docs/index.html`), which post through to the API alongside the unit count.
- **Auto-detect the NSI-mislabeled complexes (no entry needed).** Rather than only
  reading the nearest structure, `structure_for_point` (`enrich/structure.py`) now
  inspects the whole NSI box and recognizes a multi-unit *site* the nearest-structure
  classification misses. Empirical discriminator study (Knoxville / LA / Montpelier;
  see below) found the clean signal is an **identical-footprint cluster** — NSI's
  signature for a templated apartment complex it modeled as single-family structures.
  Detection fires when the nearest is `RES3` (as before), OR ≥8 residential structures
  share one footprint, OR ≥15 `RES3` structures sit in the box (a dense apartment
  district where the nearest centroid is a house). Structure *density* was rejected as
  a signal — a dense small-town single-family street (Montpelier: 13 structures within
  50 m) matches an apartment complex on that axis. Measured separation:

  | address | identical footprints | `RES3` nearby | verdict |
  |---|---|---|---|
  | 3720 Spruce Ridge Way (apartments) | 30 | 0 | multi-family (cluster) |
  | Lake Ave, Knoxville (apartments) | 13 | 32 | multi-family (cluster / district) |
  | W Blount Ave (condos) | 22 | 57 | multi-family |
  | single-family (Scenic/Sherwood/Woodbine/Montpelier) | 1–2 | 0–8 | single-family |

  The exact per-building unit count is **not** recoverable (the box spans the whole
  community), so a heuristically detected site carries an **estimated** count (median
  nearby `RES3` bin, else a representative default of 8), `units_confidence="estimated"`,
  `detection="nsi-cluster"`, and no shell material/height (the nearest structure is a
  mislabeled house). Value-per-door + per-unit framing engage automatically; the caveat
  says the count is estimated and prompts to confirm it (Energy/Infrastructure) and to
  add material/height (Resilience/Durability). Result: **3720 Spruce Ridge Way now
  auto-scores as a multi-unit building at ~$134k/door with no manual entry.**
- **Phase 3 — Value / tax basis** for condos and apartments (Part 3).
- **Phase 4 — UX & presentation** — building-type-aware presets, building context on the
  label, per-unit framing, confidence flags.
- **Phase 5 — Multifamily reference data / local grades** — the offline dataset is
  single-family only, so multifamily local percentile grades need a reference set (folds
  into the "scale beyond Shelby County" epic).

## Verification approach
Score known apartment, condo, and townhome addresses against a nearby single-family
address; confirm type/units detection (Phase 1), sane dollar figures (Phase 3), and that
Energy/Resilience/Durability move in the right direction for attached/stacked forms
(Phase 2). Unit tests per new lookup and per dimension (mirror `tests/test_utility_rates.py`);
regression test that single-family scores are unchanged when `structure_type = detached`.

---

## Reuse (existing patterns)
`data/*.py` FIPS/latlon lookups with US-average fallback (`egrid.py`, `govfinance.py`,
`propertytax.py`, `utility_rates.py`) are the template for the structure lookup;
`simulate/location.py::resolve_location` is where to thread the new fields; the `enrich/*`
row-model functions already take injected params (climate zone, grid factor, rates), so
structure/unit params attach the same way; the `/density` plumbing and the
`duplex`/`quadplex` presets (`house.py:334-353`) are reusable scaffolding.
