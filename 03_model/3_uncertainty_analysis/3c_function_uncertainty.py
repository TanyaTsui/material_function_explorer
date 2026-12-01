"""
Step 3c: from impacts per kg (step 3b) to impacts per function, with the material properties sampled as well.

Per draw: kg per function (Ashby sizing, function_sizing.py) with sampled properties × the impact per kg of that draw.
  - RAW properties: value × triangular(low_factor, 1, high_factor) (the bands in materials.csv);
  - baseline properties: uniform between low and high.
Only the materials that pass the function's screens (status 'ok' in step 2a) are compared.

Per function, case and impact category:
  value                      deterministic: kg of step 2a × unit impact of component 1
  value_lower_95 / _upper_95 2.5 and 97.5 percentiles of the draws
For the RAW case, also:
  best_baseline              the baseline with the lowest deterministic value
  share_beats_best_baseline  share of draws in which RAW is lower than that baseline in the same draw (paired)

Writes 01_data/02_processed/uncertainty_analysis/3c_function_draws_<scenario>.csv   (draw-level, for 3d and 4)
       04_results/tables/uncertainty_<scenario>.csv
Module B (maintenance and replacements) is not included yet: it waits for step 2b.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs

SEED = 43
SCENARIOS = ["today"]

functions, materials = fs.load_tables()
base_props = fs.material_properties(materials)
kg_table = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv")
material_of = materials.groupby("material_id").first()
material_of["case_id"] = material_of.lci_file.str.replace(".xlsx", "", regex=False)
material_by_case = dict(zip(material_of.case_id, material_of.index))


def property_draws(material_id, n, rng):
    """{property: n draws} for one material (screening fields stay fixed)."""
    rows = materials[materials.material_id == material_id]
    out = dict(base_props[material_id])
    for r in rows.itertuples():
        if pd.isna(r.low):
            continue
        if r.group == "raw":
            lo, hi = r.low_factor, r.high_factor
            out[r.property] = r.low * (rng.triangular(lo, 1, hi, n) if lo < hi else np.ones(n))
        else:
            out[r.property] = rng.uniform(r.low, r.high, n) if r.low < r.high else np.full(n, r.low)
    return out


s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
for scenario in SCENARIOS:
    unit = pd.read_csv(s.UNCERTAINTY_FOLDER / f"3b_unit_impact_draws_{scenario}.csv")
    n = unit.draw.nunique()
    cube = unit.pivot_table(index=["case_id", "draw"], columns="impact_category", values="value")
    categories = list(cube.columns)
    det_unit = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_total_{scenario}.csv").set_index("case_id")
    det_unit.columns = [c.split(" [")[0] for c in det_unit.columns]
    rng = np.random.default_rng(SEED)
    props = {m: property_draws(m, n, rng) for m in base_props}       # shared by all functions (paired)

    draw_rows, summary = [], []
    for fid, raw_case in s.ANALYSED_FUNCTIONS.items():
        frows = functions[functions.function_id == fid]
        ok = kg_table[(kg_table.function_id == fid) & (kg_table.status == "ok")]
        cases = [c for c in ok.case_id if c.startswith("baseline_")] + [raw_case]
        if raw_case not in set(ok.case_id):
            print(f"{fid}: {raw_case} does not pass the screens of this function; skipped")
            continue
        per_function = {}
        for case in cases:
            kg, _ = fs.kg_per_function(frows, props[material_by_case[case]])
            per_function[case] = kg[:, None] * cube.loc[case].to_numpy()          # draws × categories
            kg_det = ok.set_index("case_id").kg_per_fu[case]
            for k, cat in enumerate(categories):
                summary.append({"function_id": fid, "case_id": case,
                                "group": "RAW" if case == raw_case else "baseline", "impact_category": cat,
                                "kg_per_fu": kg_det, "value": kg_det * det_unit.loc[case, cat],
                                "value_lower_95": np.quantile(per_function[case][:, k], 0.025),
                                "value_upper_95": np.quantile(per_function[case][:, k], 0.975)})
            frame = pd.DataFrame(per_function[case], columns=categories)
            frame.insert(0, "draw", range(n))
            frame.insert(0, "case_id", case)
            frame.insert(0, "function_id", fid)
            frame.insert(3, "kg_per_fu", kg)
            draw_rows.append(frame)
        # RAW vs the best baseline (lowest deterministic value), paired draw by draw
        table = pd.DataFrame(summary)
        for k, cat in enumerate(categories):
            t = table[(table.function_id == fid) & (table.impact_category == cat) & (table.group == "baseline")]
            best = t.loc[t.value.idxmin(), "case_id"]
            share = np.mean(per_function[raw_case][:, k] < per_function[best][:, k])
            i = table[(table.function_id == fid) & (table.case_id == raw_case) & (table.impact_category == cat)].index
            for j in i:
                summary[j]["best_baseline"] = best
                summary[j]["share_beats_best_baseline"] = share

    draws = pd.concat(draw_rows)
    draws.to_csv(s.UNCERTAINTY_FOLDER / f"3c_function_draws_{scenario}.csv", index=False)
    table = pd.DataFrame(summary)
    out = s.TABLES_FOLDER / f"uncertainty_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"{scenario}: {len(s.ANALYSED_FUNCTIONS)} functions, {n} draws. Saved {out}")

    # %% Look at the result: the headline category
    h = table[table.impact_category == s.HEADLINE_CATEGORY]
    print(h[["function_id", "case_id", "kg_per_fu", "value", "value_lower_95", "value_upper_95",
             "share_beats_best_baseline"]].round(3).to_string(index=False))
