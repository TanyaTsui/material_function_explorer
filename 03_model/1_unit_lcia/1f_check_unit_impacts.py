"""
Step 1f: check the unit impact tables, and draw one figure to look at them.

Check 1  all cases, all modules, all impact categories, no empty values
Check 2  the total table is the sum of the modules
Check 3  the same results as the old pipeline (01_data/02_processed/reference_old_pipeline/), apart from the expected
         differences listed in its README; a difference counts if it is more than 1e-4 x the largest module of that
         case and impact category (Brightway stores amounts as float32, which gives differences of ~1e-6)
Check 4  (information) GWP-fossil A1–A3 vs the values of the baseline LCI protocol run and EPDs

Input:  01_data/02_processed/unit_impacts_by_module_<scenario>.csv, unit_impacts_total_<scenario>.csv
        01_data/02_processed/reference_old_pipeline/unit_impacts_by_module_<scenario>.csv
        02_docs/lci_protocol/official_run/results/epd_check.csv
Output: 04_results/tables/check_vs_old_pipeline.csv
        04_results/tables/check_gwp_fossil_a1a3_vs_protocol_run.csv
        04_results/figures/unit_climate_change_by_module_today.png
"""
# %% Setup
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.append(str(HERE.parent))
import settings as s

categories = list(pd.read_csv(s.STEPS_FOLDER / "1c_impact_categories.csv").impact_category)
cases = s.all_cases()
(s.RESULTS_FOLDER / "tables").mkdir(parents=True, exist_ok=True)
(s.RESULTS_FOLDER / "figures").mkdir(parents=True, exist_ok=True)


# %% Check 1: all cases, all modules, no empty values
for scenario in s.SCENARIOS:
    by_module = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_by_module_{scenario}.csv")
    total = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_total_{scenario}.csv")
    assert sorted(total.case_id) == cases, f"{scenario}: the total table does not have all {len(cases)} cases"
    expected_rows = len(cases) * (len(s.ALL_MODULES) * len(categories) + 1)      # + 1: the stored CO2 row
    assert len(by_module) == expected_rows, f"{scenario}: {len(by_module)} rows in the by-module table, " \
                                            f"expected {expected_rows}"
    assert not by_module.value.isna().any(), f"{scenario}: empty values in the by-module table"
    assert not total.isna().any().any(), f"{scenario}: empty values in the total table"
print("Check 1 passed: all cases, modules and categories are there, no empty values.")


# %% Check 2: total = sum of the modules
for scenario in s.SCENARIOS:
    by_module = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_by_module_{scenario}.csv")
    total = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_total_{scenario}.csv").set_index("case_id")
    summed = (by_module[by_module.module != "in product"]
              .groupby(["case_id", "impact_category"]).value.sum().unstack())
    for category in categories:
        column = [c for c in total.columns if c.startswith(category + " [")][0]
        assert np.allclose(summed[category], total[column], rtol=1e-9, atol=1e-12), f"{scenario}: {category}"
print("Check 2 passed: the total table is the sum of the modules.")


# %% Check 3: the same results as the old pipeline, apart from the expected differences
EXPECTED = {("baseline_structural_steel", "A5")}          # see reference_old_pipeline/README.md
differences = []
for scenario in s.SCENARIOS:
    new = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_by_module_{scenario}.csv")
    old = pd.read_csv(s.PROCESSED_DATA / "reference_old_pipeline" / f"unit_impacts_by_module_{scenario}.csv")
    # the reference had a prototype and a scaled-up sheet per RAW product. Since 1 Dec 2026 the scaled-up case is the
    # prototype sheet with its manufacturing parameters at the scaled-up end: differences with the old scaled-up sheet
    # are reported (in the table, marked expected) but do not stop the check
    old["case_id"] = old.case_id.str.replace(r"_prototype$", "", regex=True)
    old = old[old.case_id.isin(cases)]
    both = new.merge(old, on=["case_id", "module", "impact_category"], suffixes=("", "_old"))
    assert len(both) == len(new) == len(old), f"{scenario}: the tables do not have the same rows"
    scale = both.groupby(["case_id", "impact_category"]).value_old.transform(lambda v: v.abs().max())
    both["difference"] = both.value - both.value_old
    both["relative to the case"] = both.difference.abs() / scale.where(scale > 0, 1)
    found = both[both["relative to the case"] > 1e-4].assign(scenario=scenario)
    # the RAW sheets have been edited since the reference (grid, recipe, workshop, knit pattern; 4 Dec 2026): their
    # differences are reported in the table, marked expected, but do not stop the check. The baselines must still agree.
    found["expected"] = [(c, m) in EXPECTED or c.startswith("raw_") for c, m in zip(found.case_id, found.module)]
    differences.append(found)
differences = pd.concat(differences)
differences.to_csv(s.RESULTS_FOLDER / "tables" / "check_vs_old_pipeline.csv", index=False)
unexpected = differences[~differences.expected]
if len(unexpected):
    print(unexpected[["scenario", "case_id", "module", "impact_category", "value", "value_old"]].to_string(index=False))
    raise AssertionError(f"Check 3 failed: {len(unexpected)} unexpected differences with the old pipeline (above)")
print(f"Check 3 passed: the same as the old pipeline, apart from {len(differences)} expected differences "
      f"({sorted(set(zip(differences.case_id, differences.module)))}).")


# %% Check 4 (information): GWP-fossil A1–A3 today vs the value of the protocol run
fossil = [c for c in categories if c.startswith("climate change") and "fossil" in c][0]
modules_today = pd.read_csv(s.STEPS_FOLDER / "1c_lcia_modules_today.csv")
ours = modules_today[modules_today.module == "A1–A3"].set_index("case_id")[fossil]     # without the CFF row

protocol = pd.read_csv(s.REPO / "02_docs/lci_protocol/official_run/results/epd_check.csv")
for column in ["our_gwp_fossil_a1a3", "epd_median"]:                    # a few cells hold text, e.g. "n/a"
    protocol[column] = pd.to_numeric(protocol[column], errors="coerce")
protocol = protocol.dropna(subset=["our_gwp_fossil_a1a3"]).groupby("material_id").last()   # last check of each material
protocol.index = "baseline_" + protocol.index

comparison = pd.DataFrame({
    "this model (today)": ours,
    "protocol run": protocol["our_gwp_fossil_a1a3"],
    "EPD median (ÖKOBAUDAT)": protocol["epd_median"],
}).loc[lambda d: d.index.str.startswith("baseline_")]
comparison["ratio model / protocol run"] = comparison["this model (today)"] / comparison["protocol run"]
comparison.to_csv(s.RESULTS_FOLDER / "tables" / "check_gwp_fossil_a1a3_vs_protocol_run.csv")
print(f"Check 4: GWP-fossil A1–A3 ({fossil}), kg CO2-eq per kg")
comparison.round(3)


# %% Figure: climate change per module, today
by_module = pd.read_csv(s.PROCESSED_DATA / "unit_impacts_by_module_today.csv")
cc = by_module[by_module.impact_category == "climate change"].pivot(index="case_id", columns="module", values="value")
cc = cc[s.ALL_MODULES]
cc = cc.loc[cc.sum(axis=1).sort_values().index]

fig, ax = plt.subplots(figsize=(8, 10))
left_pos = np.zeros(len(cc))
left_neg = np.zeros(len(cc))
colors = plt.cm.tab10.colors
for i, module in enumerate(cc.columns):
    values = cc[module].values
    left = np.where(values >= 0, left_pos, left_neg)
    ax.barh(cc.index, values, left=left, color=colors[i], label=module)
    left_pos += np.where(values >= 0, values, 0)
    left_neg += np.where(values < 0, values, 0)
ax.plot(cc.sum(axis=1).values, range(len(cc)), "k|", markersize=10, label="net")
ax.axvline(0, color="grey", linewidth=0.5)
ax.set_xlabel("climate change, kg CO2-eq per kg of product (today)")
ax.legend(loc="lower right", fontsize=8)
ax.set_title("Unit impact per module (biogenic CO2 stored not included)")
fig.tight_layout()
fig.savefig(s.RESULTS_FOLDER / "figures" / "unit_climate_change_by_module_today.png", dpi=200)
plt.show()
