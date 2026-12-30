# Assessor coverage in the ten most populous states

Measured 2026-10-03. This note records what was found for each state, so the next
person does not research it again. Each adapter's module docstring has the full
measurements: service URLs, fields, fill rates, timings, terms, and its end-to-end
verification.

"Homes" below means ACS housing units (`src/housing_label/data/year_built_county.csv`).
A county counts as covered when an adapter is registered for it. That is a claim
that an observed year built is available there, so a county is registered only
where the source fills that field for most homes.

## Where each state stands

| State | Before | After | Adapters |
|---|---:|---:|---|
| Florida | 100% | 100% | `fl` (statewide) |
| New York | 80% | 80% | `nyc`, `nys` |
| North Carolina | 64% | 64% | `nc` (46 counties) |
| Texas | 0% | 48% | `tx`: Harris, Dallas, Tarrant, Bexar, Travis, Fort Bend, Montgomery |
| Michigan | 0% | 46% | `mi`: the 7 SEMCOG counties of Southeast Michigan |
| Ohio | 0% | 42% | `oh`: Franklin, Cuyahoga, Summit, Montgomery, Delaware, Butler, Lorain, Fairfield, Licking |
| Illinois | 42% | 42% | `cook_il` |
| California | 25% | 38% | `la`, `ca` (Riverside, Contra Costa, San Joaquin), `sf` |
| Pennsylvania | 13% | 37% | `phl`, `allegheny`, `pa` (Montgomery, York, Northampton, Cumberland) |
| Georgia | 0% | 19% | `ga`: Fulton, Clayton, Chatham, Forsyth |

Across the ten states, 54% of homes are now covered. Nationally the figure is 35%.

## Held back for their terms (a product decision, not a data gap)

These sources carry the data and were measured. Each one's license restricts
reproduction or redistribution, so none is registered. If a decision allows one,
enabling it is a small change. Richmond is already configured in `ga.py`
(`_HELD_FOR_TERMS`).

| County | Homes | What the terms say |
|---|---:|---|
| Gwinnett, GA | 341k | "internal purposes by recipient only and may not be distributed or sold" |
| Cobb, GA | 314k | "Copyright Cobb County. All rights reserved."; the county sells the data |
| Richmond (Augusta), GA | 93k | "strictly forbidden to sell or reproduce these maps or data for any reason without the written consent" of the Commission |
| Berks, PA | 172k | may "NOT be copied, redistributed, resold … or provided in whole or part to any other entity" |
| Lehigh, PA | 151k | building-footprint years stop at 2015; "Not to be sold" |
| Peoria, IL | 85k | licensed to "not for profit" organizations for "internal, governmental consulting purposes only" |
| San Bernardino, CA | 744k | year built is published, but the county removed street addresses from parcel data citing AB 1785 (Gov. Code 7928.205). Confirming an address would mean re-joining it from the county's address-point layer. |
| Ventura, CA | 296k | a layer behind a county web app whose terms say the GIS exists "solely for the convenience of the County" |

These registered sources publish no license text, or only a disclaimer. Each is
public record served without a key. Confirm them before a commercial launch:
- Texas: all seven appraisal-district services.
- San Joaquin, CA.
- Clayton and Forsyth, GA.
- Summit, Butler and Lorain, OH.
- York and Northampton, PA. York's disclaimer says "illustration and demonstration purposes only".

## No usable year built in public data

- **California.** San Diego publishes only a two-digit "effective" year, and its own metadata says not to use it for age. Orange's year built is a snapshot frozen around 1997. Alameda, Sacramento, Fresno, Kern and San Mateo publish nothing public.
- **Texas.** StratMap, the statewide TxGIO parcel layer, has year built for about 92 more counties, about 28% more of Texas's homes. Its `query` operation is disabled, though. The one operation that works, `identify`, returns owner names and mailing addresses, which this project does not fetch. If TxGIO re-enabled `query`, a statewide adapter would be possible. Separately, El Paso, Williamson, Galveston, Bell, McLennan, Hays, Smith, Webb and Ellis were not looked for at their own appraisal districts.
- **Illinois outside Cook.** DuPage, Will, Kane, Winnebago, McHenry, St. Clair, Sangamon and Champaign publish none. Township assessors hold those records, and none has a keyless API. Madison's server could not be reached through the proxy because of a TLS error.
- **Pennsylvania.** Bucks, Delaware, Chester, Lancaster, Westmoreland, Luzerne, Dauphin and Erie publish none. PASDA has no statewide layer with year built.
- **Ohio.** Hamilton's regional GIS (CAGIS) has none; its footprint layer's year column is entirely empty. Lucas publishes the year only in an Access download. Stark has none. Mahoning's covers commercial buildings only. Warren's old auditor host now redirects to an unrelated site and must not be used. Lake was unreachable all day; re-check it.
- **Georgia.** DeKalb's year-built columns are empty in every row. Cherokee, Hall, Muscogee, Macon-Bibb, Paulding and Clarke have none. No public parcel service was found for Henry, Douglas or Houston.
- **Michigan outside SEMCOG.** Kent, Genesee, Ingham, Ottawa, Kalamazoo and Saginaw have no county-wide source. Flint, Grand Rapids and Kalamazoo publish city-only data, which is too partial to register for a whole county.

## Follow-ups worth doing

- Ask TxGIO to re-enable `query` on StratMap. It is the largest single gain left in these ten states.
- Move house-number range matching ("1622-1624 FORBES AVE") into `_shared`. Philadelphia and Allegheny each have a copy, and SEMCOG's range addresses never confirm without it.
- Move unit-designator comparison into `_shared`. `dc`, `phl`, `allegheny` and `pa` each have their own copy.
- Atlanta's "2304 BOULEVARD GRANADA SW" does not match the matcher's "BLVD GRANADA SW". The leading-type rule does not apply when a quadrant follows the name.

## Beyond the top ten: toward 40% (2026-10-04)

These adapters took national coverage from 34.8% to just over 41%:

| Adapter | Area | Homes |
|---|---|---:|
| `nj` | New Jersey, all 21 counties (NJOGIS Parcels and MOD-IV Composite) | 3.79M |
| `tx` (extended) | Collin, Denton, El Paso, Williamson and Cameron counties, TX | 1.56M |
| `mn` | the seven Twin Cities metro counties (MetroGIS regional parcels) | 1.33M |
| `co` | Denver, Jefferson, Adams, Douglas and Boulder counties, CO | 1.10M |
| `pdx` | Multnomah, Washington and Clackamas counties, OR (Oregon Metro RLIS) | 0.79M |
| `mo` | Jackson County, MO (Kansas City) | 0.34M |
| `va` | Chesterfield County and the City of Richmond, VA | 0.26M |

### Held back for their terms

| County | Homes | What the terms say |
|---|---:|---|
| Clark, NV (Las Vegas) | 949k | Sold under a GIS subscriber license whose §8 bars disclosing, distributing or transferring the product without GISMO's consent. The free REST layer serves the same roll. |
| Washoe, NV (Reno) | 218k | "the data itself may not be resold"; the county license allows internal use only |
| Fairfax, VA | 430k | "Copyright by Fairfax County. Except as provided herein, all rights are reserved." |
| Arlington, VA | 122k | "non commercial, personal use only" (the portal's current terms) |
| St. Louis County, MO | 446k | "Copyright 2019 St. Louis County. All rights reserved." The service metadata says "Use Constraints: None", so the two texts conflict. |
| St. Louis City, MO | 174k | "No information may be sold or redistributed in any manner unless written permission is received" |
| Davidson, TN (Nashville) | 357k | "Commercial use of the materials is prohibited without the written permission of the Metro" |
| Arapahoe, CO | 269k | "furnished with all rights reserved" |
| Weld, CO | 130k | "developed solely for internal use only by Weld County", with no grant of rights |
| Kauai, HI | 30k | "limited to internal and partner official use only" |
| Pinal, AZ | 185k | falls under A.R.S. 39-121.03 commercial-purpose requests, the rule that excluded Maricopa |

### No usable year built in public data

- **Honolulu, HI.** The only year-built source is a 2013 planning snapshot. The live roll's dwelling table is not published.
- **Pima County, AZ.** The only source covers the City of Tucson, which holds 44% of the county's homes.
- **Jefferson County, KY (Louisville).** The property valuation office sells year built by subscription.
- **Shelby County, TN (Memphis).** The county server fails the TLS handshake (it needs legacy renegotiation).
- **Northern Virginia.** Prince William, Loudoun and Alexandria have nothing usable: Loudoun has only an undocumented planning layer, and Alexandria has years on footprints but no address to join on. Henrico and Virginia Beach are blocked by the egress proxy.
- **Texas.** Hidalgo's sources are unreachable, need a token, or have empty year fields. Galveston, Hays, Brazoria and Nueces have no year field. Bell has only a neighborhood median. Lubbock has no state codes on its current layer.
- **Colorado.** Larimer has no year or area on its parcel layer.

### Public records with no license text

Confirm these before a commercial launch:
- Collin, El Paso and Cameron, TX: city republications of the appraisal rolls.
- Denton County, TX.
- Jackson County, MO.
- City of Richmond, VA.
- Douglas County, CO: the improvements table is CC BY-SA 4.0 (share-alike).

### Built but held for coverage

`wi.py` is complete and verified (170 homes sampled, 153 resolved, 0 wrong), but
it registers no county. Each source covers only its own city: the City of
Milwaukee's MPROP file covers 61% of Milwaukee County's homes, and the City of
Madison's parcels cover 51% of Dane County's. No county-wide or suburban year
built exists; the Wisconsin V12 statewide layer has none either. The Tucson,
Flint and Grand Rapids precedent is not to register a county on partial data. To
enable one, remove it from `wi._HELD_FOR_COVERAGE` and add a coverage-page entry.

### Santa Clara County, CA (2026-12-30)

`santa_clara.py` adds San Jose and its county: 0.70M homes, year built only. The October
survey recorded the county as publishing nothing; it missed the Planning Department's
weekly parcel layer, created that April. California goes from 38% to 43% of homes, and
the country from 41.2% to 41.7%.

Also checked that day, by layer metadata:
- **King County, WA (Seattle):** no year built on the property or parcel services.
- **Pierce County, WA (Tacoma):** none on the parcel layer. The assessor publishes it
  only in bulk text files.
- **New Mexico:** the State Engineer's 2025 county parcels layer now needs a token, and its
  portal has self-signup turned off. Doña Ana County publishes its own; see below.

## Finding the rest: the source catalog (2026-12-30)

`scripts/find_sources.py` asks every uncovered county's listed map service whether it has
a year built, and keeps the answers in `research/source_catalog.csv`. A candidate there is
a lead: the terms, the meaning of the year and the address match still need a person.

Seven leads were checked by hand. The first six were also run end to end: 150 homes each,
drawn at random, geocoded and looked up as the product does, with a prototype of `ca.py`'s
lookup. In 900 homes no lookup returned another house. Tulsa, Lake, Solano, Santa Barbara
and Doña Ana then became adapters the same day (0.99M homes; the country goes from 41.7%
to 42.4%); their modules hold the final measurements. Sonoma and Lane are still open.

| County | Homes | Right record | Terms found | What an adapter must handle |
|---|---:|---:|---|---|
| Tulsa, OK | 298k | 118/150 | no license text; "Tulsa County Assessor" | addresses are written "425 S 50 AV W" for 425 S 50th West Ave; the description says February 2025, but the rows include homes built in 2026 |
| Lake, IL | 271k | 118/150 | no license text | `improve_eff_year_built` is the effective year; read `improve_year_built` |
| Sonoma, CA | 208k | 125/150 | attribution to "County of Sonoma" required; general reference only. The description also mentions attributes "licensed for internal use ONLY" and does not say which: ask the county | parcels with two homes carry one year |
| Solano, CA | 165k | 129/150 | warranty disclaimer only | `use_desc` is sometimes a tax exclusion, not a use |
| Santa Barbara, CA | 161k | 137/150 | liability disclaimer only | nothing unusual |
| Doña Ana, NM | 92k | 106/150 | no license text; official 2026 roll | no site city or ZIP |
| Lane, OR | 170k | not run | no license text | the parcel layer has no address (layer 0 has, joined on `maptaxlot`), and 1,908 of 92,342 residential years are a carport's or paving's (`STATCLDES` "Accessory Structure(s)") |

Solano and Santa Barbara do not say whether the year is the actual one. In parcel-map pages
built all at once in 1950-1975, 3.7% and 1.9% of their homes carry a year 10 or more later
than the page's. Actual years give 1.8% in Sonoma and 2.9% in Lake; effective years give
17.9% and 6.2%. Santa Barbara's is an actual year; Solano's very likely is.

The search also contradicts entries above. Lake, IL; Columbia, GA; Westmoreland, PA; Lucas,
OH; Henrico, VA; and Hidalgo, TX all have a layer with recent years filled in. Only Lake's
has been checked by hand.

### Indiana

`ind.py` covers Vanderburgh County (Evansville). Elsewhere in Indiana:
- **Marion County (Indianapolis):** the only year built is a 2009 snapshot. It
  misses 21 of 120 current houses and shows the old year for at least one house
  rebuilt in 2024.
- **Hamilton County:** its parcel service is marked "internal use only".
- **Statewide:** IndianaMap's parcel layers carry no year built, and the richer
  DLGF layer is restricted.
