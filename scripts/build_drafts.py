#!/usr/bin/env python3
"""Build the energy factor for how often a resident says the home is drafty.

Writes ``src/housing_label/data/recs_drafts.csv`` (answer, eui_factor, ci_low, ci_high,
homes), read by the Energy dimension when somebody answers the drafts question.

Source (keyless, public): EIA Residential Energy Consumption Survey 2020 microdata,
18,496 occupied homes. https://www.eia.gov/consumption/residential/data/2020/

Each factor compares homes giving that answer with the average home that matches on
build era, climate zone, housing type, size, heating fuel and equipment, household size,
income, tenure and daytime winter thermostat setting. It is a weighted regression of log
site energy per square foot; 95% intervals use EIA's 60 jackknife replicate weights.
"Most" and "all of the time" are pooled: few homes say either, and their estimates agree.

Limits: an association in survey data, not an experiment, and homes built since 2000
are too few to estimate alone (often drafty: +2.7%, interval -6% to +12%).

Run:  python scripts/build_drafts.py                # downloads the microdata
      python scripts/build_drafts.py --csv recs2020_public_v7.csv
"""

from __future__ import annotations

import argparse
import csv
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:     # so scripts._common imports when run directly
    sys.path.insert(0, str(_ROOT))

from scripts._common import download  # noqa: E402

OUT = _ROOT / "src" / "housing_label" / "data" / "recs_drafts.csv"
URL = ("https://www.eia.gov/consumption/residential/data/2020/csv/"
       "recs2020_public_v7.csv")

# RECS DRAFTY: 1 all, 2 most, 3 some of the time, 4 never.
ANSWER = {1: "often", 2: "often", 3: "sometimes", 4: "never"}
ANSWERS = ["never", "sometimes", "often"]
CONTROLS = ["YEARMADERANGE", "IECC_climate_code", "TYPEHUQ", "FUELHEAT", "EQUIPM",
            "NHSLDMEM", "MONEYPY", "KOWNRENT", "TEMPHOME"]
REPLICATES = [f"NWEIGHT{i}" for i in range(1, 61)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=None, help="local RECS 2020 microdata (skip download)")
    args = ap.parse_args()

    import numpy as np
    import pandas as pd

    path = args.csv or download(URL, _ROOT / ".recs_cache" / "recs2020.csv",
                                min_size=1 << 24, timeout=600)
    df = pd.read_csv(path)
    answer = df["DRAFTY"].map(ANSWER)
    if answer.isna().any():
        raise SystemExit("unrecognized RECS DRAFTY codes")

    log_area = np.log(df["TOTSQFT_EN"])
    x = pd.concat(
        [(answer == a).astype(float).rename(a) for a in ANSWERS[1:]]
        + [log_area.rename("area"), (log_area ** 2).rename("area2")]
        + [pd.get_dummies(df[c].astype(str), prefix=c, drop_first=True, dtype=float)
           for c in CONTROLS], axis=1)
    x.insert(0, "const", 1.0)
    design = x.to_numpy()
    y = np.log(df["TOTALBTU"] / df["TOTSQFT_EN"]).to_numpy()
    member = np.stack([(answer == a).to_numpy() for a in ANSWERS])

    def effects(weight):
        """Log effect of each answer, relative to the weighted-average home."""
        root = np.sqrt(weight)
        beta = np.linalg.lstsq(design * root[:, None], y * root, rcond=None)[0]
        vs_never = np.array([0.0, beta[1], beta[2]])
        return vs_never - vs_never @ (member @ weight) / weight.sum()

    est = effects(df["NWEIGHT"].to_numpy(float))
    reps = np.array([effects(df[c].to_numpy(float)) for c in REPLICATES])
    half = 1.96 * np.sqrt(((reps - est) ** 2).sum(axis=0) * 59 / 60)

    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["answer", "eui_factor", "ci_low", "ci_high", "homes"])
        for a, e, h, n in zip(ANSWERS, est, half, member.sum(axis=1)):
            w.writerow([a, *(round(float(np.exp(v)), 3) for v in (e, e - h, e + h)), n])
    print(f"Wrote {OUT.relative_to(_ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
