"""
Step 4a: check that sensitivity_ranges.csv and the parameters of the RAW LCI sheets match exactly.

  1. every Database parameter of every raw_*.xlsx sheet has a row in the CSV (lives_in = LCI), and vice versa;
  2. the CSV's 'prototype' value equals the parameter's amount in the sheet;
  3. every row has an improved end and a valid scale (linear, log, categorical with options, or fixed = not varied);
  4. every RAW case has the product-level rows (lives_in = function-material map);
  5. the material-property levers match materials.csv: one row property_<property> for every property the
     product uses (status without "(not used)"), none for the others; prototype = the value in materials.csv (mid of
     low and high, as in sizing); improved = that value × the favourable end of its band (low_factor for density,
     solid fraction and one layer's mass, high_factor for the rest); lever name from settings.PROPERTY_LEVERS.
Stops with an error listing every mismatch, so the analysis never runs on a lever that does not exist.
"""
import sys
from pathlib import Path
import openpyxl
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s

PRODUCT_LEVEL = {"material_use_factor", "service_life_factor"}


def sheet_parameters(path):
    """{name: amount} of the Database parameters block of one LCI sheet."""
    rows = list(openpyxl.load_workbook(path, read_only=True, data_only=True)["LCI"].iter_rows(values_only=True))
    start = next(i for i, r in enumerate(rows) if r[0] == "Database parameters") + 2
    params = {}
    for r in rows[start:]:
        if r[0] is None:
            break
        params[r[0]] = r[1]
    return params


ranges = pd.read_csv(s.SENSITIVITY_RANGES)
materials = pd.read_csv(s.FUNCTION_MAP_INPUTS / "materials.csv", encoding="utf-8-sig")
problems = []
for case in s.RAW_CASES:
    lci = sheet_parameters(s.LCI_FOLDER / f"{case}.xlsx")
    rows = ranges[ranges.case == case]
    in_csv = rows[rows.lives_in == "LCI"].set_index("parameter")
    for p in sorted(set(lci) - set(in_csv.index)):
        problems.append(f"{case}: LCI parameter '{p}' has no row in the CSV")
    for p in sorted(set(in_csv.index) - set(lci)):
        problems.append(f"{case}: CSV row '{p}' is not a parameter of the LCI sheet")
    for p in sorted(set(lci) & set(in_csv.index)):
        if abs(float(in_csv.loc[p, "prototype"]) - float(lci[p])) > 1e-9 * max(1, abs(float(lci[p]))):
            problems.append(f"{case}: '{p}' prototype {in_csv.loc[p, 'prototype']} in the CSV, {lci[p]} in the sheet")
    for p in sorted(PRODUCT_LEVEL - set(rows[rows.lives_in == "function-material map"].parameter)):
        problems.append(f"{case}: product-level row '{p}' missing")

for case in s.RAW_CASES:                                                       # 5. material-property levers
    mat = materials[materials.lci_file == f"{case}.xlsx"]
    used = mat[~mat.status.astype(str).str.contains("not used")].set_index("property")
    rows = ranges[(ranges.case == case) & ranges.parameter.str.startswith("property_")]
    rows = rows.set_index(rows.parameter.str.replace("property_", "", regex=False))
    linked = set(s.LINKED_PROPERTIES.get(case, {}))                            # calculated from another property
    for p in sorted(set(used.index) - set(rows.index) - linked):
        problems.append(f"{case}: property '{p}' is used but has no lever row property_{p}")
    for p in sorted(set(rows.index) - set(used.index)):
        problems.append(f"{case}: lever row property_{p}, but '{p}' is not used (or not a property) in materials.csv")
    for p in sorted(set(rows.index) & linked):
        problems.append(f"{case}: property_{p} is calculated from another property (settings.LINKED_PROPERTIES); no lever row")
    for p in sorted(set(used.index) & set(rows.index)):
        r, b = rows.loc[p], used.loc[p]
        value = (float(b.low) + float(b.high)) / 2
        favourable = value * float(b.low_factor if p in s.LOWER_IS_BETTER else b.high_factor)
        design = s.PROPERTY_DESIGN_LEVERS.get((case, p))     # a design option sets the scaled-up end (settings)
        if abs(float(r.prototype) - value) > 1e-6 * max(1, abs(value)):
            problems.append(f"{case}: property_{p} prototype is {r.prototype}; materials.csv gives {value}")
        if design:
            if not float(r.improved) > 0:
                problems.append(f"{case}: property_{p} improved is {r.improved}; must be positive")
            if r.group != "design" or r.lever != design:
                problems.append(f"{case}: property_{p} should be group 'design', lever '{design}'")
            continue
        if abs(float(r.improved) - favourable) > 1e-6 * max(1, abs(favourable)):
            problems.append(f"{case}: property_{p} improved is {r.improved}; the band in materials.csv gives {favourable}")
        if r.group != s.PROPERTY_GROUP or r.lever != s.PROPERTY_LEVERS.get(p):
            problems.append(f"{case}: property_{p} should be group '{s.PROPERTY_GROUP}', lever '{s.PROPERTY_LEVERS.get(p)}'")

for r in ranges.itertuples():
    if pd.isna(r.improved):
        problems.append(f"{r.case}: '{r.parameter}' has no improved end")
    if r.scale not in ("linear", "log", "categorical", "fixed"):
        problems.append(f"{r.case}: '{r.parameter}' has scale '{r.scale}'")
    if r.scale == "categorical" and pd.isna(r.options):
        problems.append(f"{r.case}: '{r.parameter}' is categorical but has no options")
    if r.scale == "log" and (r.prototype <= 0 or r.improved <= 0):
        problems.append(f"{r.case}: '{r.parameter}' is on a log scale but has a value ≤ 0")

if problems:
    raise ValueError(f"{len(problems)} problem(s) in {s.SENSITIVITY_RANGES.name}:\n  " + "\n  ".join(problems))
n_dummy = ranges.source.astype(str).str.contains("dummy").sum()
print(f"OK: {len(ranges)} rows match the {len(s.RAW_CASES)} RAW LCI sheets. {n_dummy} rows still have dummy values.")
