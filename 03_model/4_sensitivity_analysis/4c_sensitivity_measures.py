"""
Step 4c: rank the lever groups by how much securing them changes where each RAW product can end up.

The measures themselves (area, median shift, KS distance; see sensitivity_measures.py) are calculated in step 4b, for
every function, RAW product, impact category and lever group. This step ranks the groups within each function, RAW
product and category (1 = the group whose securing changes the outcome most, by area) and writes the result table.

Writes 04_results/tables/sensitivity_<scenario>.csv
Usage: python 4c_sensitivity_measures.py [scenario ...]     (default: settings.ANALYSIS_SCENARIOS)
"""
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s

SCENARIOS = sys.argv[1:] or s.ANALYSIS_SCENARIOS

for scenario in SCENARIOS:
    table = pd.read_csv(s.SENSITIVITY_FOLDER / f"4b_sensitivity_measures_{scenario}.csv")
    table["rank_of_group"] = (table.groupby(["function_id", "case_id", "impact_category"]).area
                              .rank(ascending=False, method="first").astype(int))
    s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
    out = s.TABLES_FOLDER / f"sensitivity_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"Saved {out}")

    # %% Look at the result: the most influential lever group per function and RAW product, headline category
    h = table[(table.impact_category == s.HEADLINE_CATEGORY) & (table.rank_of_group == 1)]
    print(h[["function_id", "case_id", "group", "area", "median_shift", "prototype", "all_secured"]]
          .round(2).to_string(index=False))
