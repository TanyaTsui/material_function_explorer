"""
Step 4c: how much does securing each lever group change where the product can end up?

Per function, impact category and lever group, comparing '<group> secured' with 'all paths open' (paired draws):
  area           0.5 × the area between the two distributions of the scaled rank (histograms on common bins);
                 0 = securing the group changes nothing, 1 = the two distributions do not overlap at all
                 (the idea of the δ measure, Borgonovo 2007; cf. Cucurachi et al. 2022, Fig. 1)
  median_shift   median(secured) − median(all paths open), in scaled-rank units; negative = closer to the best
  ks             Kolmogorov–Smirnov distance between the two distributions (a check on 'area')
Also the prototype's and 'all secured' scaled rank, and the medians.

Writes 04_results/tables/sensitivity_<scenario>.csv
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s

SCENARIOS = sys.argv[1:] or s.ANALYSIS_SCENARIOS
N_BINS = 40


def area_between(a, b, bins=N_BINS):
    lo, hi = min(a.min(), b.min()), max(a.max(), b.max())
    if hi - lo < 1e-12:
        return 0.0
    edges = np.linspace(lo, hi, bins + 1)
    pa = np.histogram(a, edges)[0] / len(a)
    pb = np.histogram(b, edges)[0] / len(b)
    return 0.5 * np.abs(pa - pb).sum()


for scenario in SCENARIOS:
    draws = pd.read_csv(s.SENSITIVITY_FOLDER / f"4b_sensitivity_draws_{scenario}.csv")
    rows = []
    for (fid, case, cat), d in draws.groupby(["function_id", "case_id", "impact_category"], sort=False):
        by = {k: v.scaled_rank.to_numpy() for k, v in d.groupby("setting")}
        ref = by["all paths open"]
        for name in [k for k in by if k.endswith(" secured") and k != "all secured"]:
            sec = by[name]
            rows.append({"function_id": fid, "case_id": case, "impact_category": cat,
                         "group": name.removesuffix(" secured"), "area": area_between(ref, sec),
                         "median_shift": np.median(sec) - np.median(ref), "ks": ks_2samp(ref, sec).statistic,
                         "median_secured": np.median(sec), "median_all_paths_open": np.median(ref),
                         "prototype": by["prototype"][0], "all_secured": by["all secured"][0]})
    table = pd.DataFrame(rows)
    table["rank_of_group"] = table.groupby(["function_id", "impact_category"]).area.rank(ascending=False,
                                                                                         method="first").astype(int)
    s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
    out = s.TABLES_FOLDER / f"sensitivity_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"Saved {out}")
    h = table[table.impact_category == s.HEADLINE_CATEGORY]
    print(h[["function_id", "group", "area", "median_shift", "ks", "rank_of_group"]].round(2).to_string(index=False))
