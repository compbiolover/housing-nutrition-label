# Do assessor quality grades tell us about workmanship?

**Decision (January 2027): do not score them.** Assessors' construction-quality grades (A, B, C+ and so on) do not show that a newer home was built well. A low grade does go with more building defects, but mostly because those homes are already rated in poor condition, which the label uses.

## Test

Two cities publish both assessor grades and city inspection records by parcel, so a grade can be checked against something the assessor did not write.

| | Philadelphia | Pittsburgh |
|---|---|---|
| Homes | 443,391 single-family, built by 2014 | 70,238 single-family, built by 2018 |
| Grade | OPA `quality_grade` | Allegheny County `GRADE` |
| Defect outcome | L&I citations since 2015 for exterior structure, walls, roof, interior surfaces, plumbing, electrical hazard, unsafe or unfit structure | PLI "Building Maintenance" cases with a violation found, since June 2020 |
| Placebo outcome | Weeds, rubbish, sanitation | Weeds, refuse |

Each number is how often graded homes were cited relative to grade C homes (Mantel-Haenszel risk ratio, 95% interval), comparing only homes in the same place, decade and size group. Place is the census tract in Philadelphia and the ward in Pittsburgh. Philadelphia also matches on owner-occupancy.

The placebo matters: construction quality should not affect weeds. If a grade predicts weeds as well as it predicts defects, it is describing owners and neighborhoods.

## Results

| Compared with C | Defects | Weeds and trash |
|---|---|---|
| **B or better**, Philadelphia | 0.90 (0.83–0.99) | 0.77 (0.72–0.82) |
| **B or better**, Pittsburgh | 0.69 (0.54–0.89) | 0.78 (0.69–0.87) |
| **C+**, Philadelphia | 1.00 (0.96–1.04) | 1.01 (0.99–1.03) |
| **C+**, Pittsburgh | 0.94 (0.81–1.08) | 0.95 (0.89–1.01) |
| **C- or worse**, Philadelphia | 1.24 (1.17–1.31) | 1.08 (1.04–1.12) |
| **C- or worse**, Pittsburgh | 1.32 (1.22–1.44) | 1.11 (1.07–1.15) |

- **High grades:** homes graded B or better have fewer defects, but the placebo falls too, by more in Philadelphia. In Pittsburgh the defect gap disappears within smaller areas (assessor map sheets: 1.10, 0.76–1.58).
- **Low grades:** a real signal in both cities, since defects rise more than the placebo. Matching on the assessor's condition rating as well cuts it to 1.06 (1.00–1.12) in Philadelphia and 1.19 (1.02–1.39, within map sheets) in Pittsburgh.

### Newer homes

| Philadelphia, built 1990–2014, B or better vs any C | Ratio |
|---|---|
| Defects, same tract, decade and owner type | 0.81 (0.53–1.23) |
| Weeds and trash, same match | 0.52 (0.38–0.71) |
| Work not workmanlike or not matching plans or permit | 1.13 (0.55–2.31) |

No sign that grade tracks workmanship, though only 1.4% of these homes were cited for a defect, so a modest effect could be missed. Two practical problems would remain even with an effect:

- **Missing:** 94% of Philadelphia homes built since 2020, and 21% of those built 2015–2019, have no usable grade.
- **Little spread:** in Allegheny County, 95% of homes built since 2015 are graded B or better (A, B or X). Only 0.3% are below C.

## Limits

- Citations depend on complaints and inspections, mostly of what is visible from outside. They would not catch hidden problems such as unsealed outlets.
- Grades are current, not as of the citation date, so a low grade may partly reflect problems already found.
- Philadelphia and Pittsburgh are older housing markets in one state.

## What would measure workmanship

A blower-door result, which the label already accepts (`ach50`). Some energy codes require one for new homes, so the number may exist for a 2024 house even though no public record carries it.

## Sources

Retrieved January 1, 2027, all public and keyless:

- Philadelphia `opa_properties_public` and `violations`, from `phl.carto.com/api/v2/sql`
- Allegheny County property assessments and Pittsburgh PLI/DOMI/ES violations (resource `70c06278-92c5-4040-ab28-17671866f81c`), from `data.wprdc.org`
