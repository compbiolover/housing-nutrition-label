#!/usr/bin/env python3
"""Measure how far poor condition should pull Expected Remaining Life down.

Prints the values for ``CONDITION_LIMIT`` in enrich/durability.py: a county's assessed
building value in each condition, as a multiple of the same house in average condition.

Source (keyless, public): Allegheny County property assessments, via WPRDC — the roll
the Allegheny adapter already reads. Single-family houses, compared within grade,
exterior wall and municipality, and adjusted for size and year built. 95% intervals are
heteroskedasticity-robust.

Limits: one county, and its values come partly from its own depreciation schedule, so
this is how assessors weigh condition rather than an independent test. Valid sale prices
give similar ratios for fair and poor (0.73, 0.51) but higher ones for very poor and
unsound (0.45, 0.39); this copy of the roll has no sale dates, so they are a cross-check
only. Few homes built since 1986 are rated poor or worse; the last line pools them.

Run:  python scripts/calibrate_condition_limits.py
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

from housing_label.enrich.assessor.allegheny import ASSESSMENT_RESOURCE, ASSESSMENT_URL

FIELDS = ["YEARBLT", "CONDITIONDESC", "FINISHEDLIVINGAREA", "GRADE", "EXTFINISH_DESC",
          "MUNIDESC", "FAIRMARKETBUILDING"]
PAGE = 32000            # the datastore's maximum
WITHIN = ["GRADE", "EXTFINISH_DESC", "MUNIDESC"]
WORSE = ["POOR", "VERY POOR", "UNSOUND"]


def _page(offset: int) -> dict:
    r = requests.get(ASSESSMENT_URL, timeout=120, params={
        "resource_id": ASSESSMENT_RESOURCE, "fields": ",".join(FIELDS), "sort": "_id",
        "filters": json.dumps({"USEDESC": "SINGLE FAMILY"}), "limit": PAGE, "offset": offset})
    r.raise_for_status()
    return r.json()["result"]


def load() -> pd.DataFrame:
    first = _page(0)
    with ThreadPoolExecutor(3) as pool:
        rest = list(pool.map(_page, range(PAGE, first["total"], PAGE)))
    df = pd.DataFrame([row for page in [first, *rest] for row in page["records"]])
    if len(df) != first["total"]:
        raise SystemExit(f"got {len(df)} of {first['total']} records")
    df = df[(df["YEARBLT"] > 1850) & (df["FINISHEDLIVINGAREA"] > 400)
            & (df["FAIRMARKETBUILDING"] > 1000) & df["CONDITIONDESC"].notna()]
    return df.fillna({c: "none" for c in WITHIN})


def ratios(df: pd.DataFrame, title: str) -> None:
    conditions = [c for c in df["CONDITIONDESC"].unique() if c != "AVERAGE"]
    area = np.log(df["FINISHEDLIVINGAREA"])
    data = pd.DataFrame({c: (df["CONDITIONDESC"] == c).astype(float) for c in conditions}
                        | {"area": area, "area2": area ** 2, "year": df["YEARBLT"] - 1900.0,
                           "y": np.log(df["FAIRMARKETBUILDING"])})
    for _ in range(30):                     # absorb the three groupings
        for key in WITHIN:
            data -= data.groupby(df[key]).transform("mean")
    x, y = data.drop(columns="y").to_numpy(), data["y"].to_numpy()
    inv = np.linalg.pinv(x.T @ x)
    beta = inv @ x.T @ y
    score = x * (y - x @ beta)[:, None]
    se = np.sqrt(np.diag(inv @ score.T @ score @ inv))
    print(f"\n{title}: {len(df):,} homes")
    for i in np.argsort(-beta[:len(conditions)]):
        lo, mid, hi = np.exp(beta[i] + np.array([-1.96, 0, 1.96]) * se[i])
        n = (df["CONDITIONDESC"] == conditions[i]).sum()
        print(f"  {conditions[i]:<14}{mid:.2f}  ({lo:.2f}-{hi:.2f}, {n:,} homes)")


def main() -> None:
    df = load()
    ratios(df, "All years, relative to AVERAGE")
    new = df[df["YEARBLT"] >= 1986]
    ratios(new.assign(CONDITIONDESC=new["CONDITIONDESC"].mask(
        new["CONDITIONDESC"].isin(WORSE), "POOR OR WORSE")), "Built since 1986")


if __name__ == "__main__":
    main()
