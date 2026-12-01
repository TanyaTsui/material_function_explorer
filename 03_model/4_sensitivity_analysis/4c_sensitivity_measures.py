"""
Step 4c: rank the lever groups by how much securing them changes where each RAW product can end up.

The measures themselves (area, median shift, KS distance; see sensitivity_measures.py) are calculated in step 4b, for
every function, RAW product, impact category and lever group, and for each material-property lever (group 'material
performance'). This step ranks, within each function, RAW product and category (1 = changes the outcome most, by
area):
  rank_of_group  the five lever groups (rows with level = group)
  rank_of_lever  the material properties among themselves (rows with level = lever): which property to test first
and writes the result table.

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
    if "level" not in table:                                                # measures written before 1 Dec 2026
        table["level"], table["lever"] = "group", ""
    keys = ["function_id", "case_id", "impact_category"]
    is_group = table.level == "group"
    table["rank_of_group"] = table[is_group].groupby(keys).area.rank(ascending=False, method="first").astype("Int64")
    table["rank_of_lever"] = table[~is_group].groupby(keys).area.rank(ascending=False, method="first").astype("Int64")
    s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
    out = s.TABLES_FOLDER / f"sensitivity_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"Saved {out}")

    # %% Look at the result: the most influential lever group per function and RAW product, headline category
    h = table[(table.impact_category == s.HEADLINE_CATEGORY) & (table.rank_of_group == 1)]
    print(h[["function_id", "case_id", "group", "area", "median_shift", "prototype", "all_secured"]]
          .round(2).to_string(index=False))
    # %% The material property that matters most per function and RAW product, headline category
    h = table[(table.impact_category == s.HEADLINE_CATEGORY) & (table.rank_of_lever == 1)]
    print(h[["function_id", "case_id", "lever", "area", "median_shift"]].round(2).to_string(index=False))
