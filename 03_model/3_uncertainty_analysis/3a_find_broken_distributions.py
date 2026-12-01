"""
Step 3a: scan the background databases for uncertainty distributions that cannot be right.

Found on 27 Nov 2026: SF6 from aluminium hydroxide production (IAI Area, Asia, without China) is stored as a NORMAL
distribution with scale 0.1414 around 9.13e-9 kg. For a normal distribution the scale is an absolute standard
deviation, so this exchange swings by ±0.14 kg SF6 (×24,300 kg CO2-eq) and dominates every Monte Carlo result that
touches aluminium. 0.1414 is a typical lognormal σ, so the type is almost certainly wrong.

Flags, per exchange (technosphere and biosphere):
  normal_wide       type 3 (normal) with standard deviation > |amount|  (can go negative more than ~16 % of the time)
  lognormal_off     type 2 (lognormal) with exp(loc) not within 1 % of |amount|
  range_excludes    type 4 / 5 (uniform / triangular) whose min–max does not contain the amount
  negative_minimum  type 4 / 5 on a positive amount with a negative minimum (or the reverse)
Writes 01_data/02_processed/uncertainty_analysis/3a_broken_distributions.csv
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import bw2data as bd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s

bd.projects.set_current(s.BRIGHTWAY_PROJECT)
rows = []
for scenario, db_name in s.SCENARIOS.items():
    print(f"scanning {db_name} ...")
    for act in bd.Database(db_name):
        for e in act.exchanges():
            t = e.get("uncertainty type", 0)
            if t not in (2, 3, 4, 5):
                continue
            amount, loc, scale = float(e["amount"]), e.get("loc"), e.get("scale")
            lo, hi = e.get("minimum"), e.get("maximum")
            flag = None
            if t == 3 and scale is not None and abs(scale) > abs(amount):
                flag = "normal_wide"
            elif t == 2 and loc is not None and amount != 0 and abs(np.exp(loc) / abs(amount) - 1) > 0.01:
                flag = "lognormal_off"
            elif t in (4, 5) and lo is not None and hi is not None:
                if not (lo <= amount <= hi):
                    flag = "range_excludes"
                elif amount > 0 > lo or amount < 0 < hi:
                    flag = "negative_minimum"
            if flag:
                rows.append({"database": db_name, "flag": flag, "type": e["type"],
                             "input": e.input["name"], "input_location": e.input.get("location",
                                                                                    "/".join(e.input.get("categories", ()))),
                             "activity": act["name"], "activity_location": act["location"],
                             "amount": amount, "uncertainty type": t, "loc": loc, "scale": scale,
                             "minimum": lo, "maximum": hi,
                             "input_id": e.input.id, "output_id": act.id})
table = pd.DataFrame(rows)
s.UNCERTAINTY_FOLDER.mkdir(parents=True, exist_ok=True)
out = s.UNCERTAINTY_FOLDER / "3a_broken_distributions.csv"
table.to_csv(out, index=False)
print(f"\n{len(table)} exchanges flagged. Saved {out}")
if len(table):
    print(table.groupby(["database", "flag", "type"]).size().to_string())
    nw = table[table.flag == "normal_wide"].assign(ratio=lambda t: t.scale / t.amount.abs())
    print("\nnormal_wide, most extreme (standard deviation / amount):")
    print(nw.sort_values("ratio", ascending=False).head(15)[
        ["database", "input", "activity", "activity_location", "amount", "scale", "ratio"]].to_string(index=False))
