"""
Step 2a: the kg of each material needed for each function (Ashby sizing, the largest requirement governs).

Reads   01_data/01_raw/function_material_map/{functions,archetypes,materials}.csv
Writes  01_data/02_processed/function_material_map/2a_kg_per_function.csv
        one row per function × material: case_id (the LCI), status ('ok', 'fails screen', 'missing property'),
        kg per functional unit, the governing requirement and, if it fails, the screen it fails.

Candidate baselines for a function are the baselines whose element types include the function's element type; the
four RAW materials are tried on every function. Property values are the mid of low and high (RAW: the single value).
"""
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs

functions, materials = fs.load_tables()
props = fs.material_properties(materials)
info = materials.groupby("material_id").first()

rows = []
for fid, frows in functions.groupby("function_id"):
    first = frows.iloc[0]
    element = first.element_type.split()[0]                    # 'Structural elements' -> 'Structural'
    for mat, m in info.iterrows():
        is_raw = m.group == "raw"
        types = [t.strip().split()[0] for t in str(m.element_types).split("·")]
        if not is_raw and element not in types:
            continue
        failed = fs.screen(frows, props[mat])
        kg, governing = fs.kg_per_function(frows, props[mat])
        if failed.startswith("?") or governing.startswith("?"):
            status = "missing property"
        elif failed:
            status = "fails screen"
        else:
            status = "ok"
        rows.append({"function_id": fid, "function": first["name"], "service_life_yr": first.service_life_yr,
                     "material_id": mat, "case_id": Path(m.lci_file).stem, "group": m.group, "status": status,
                     "kg_per_fu": float(kg) if pd.notna(kg) else None, "governing_requirement": governing,
                     "failed_screen": failed})

table = pd.DataFrame(rows)
s.FUNCTION_MAP_FOLDER.mkdir(parents=True, exist_ok=True)
out = s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv"
table.to_csv(out, index=False)
print(f"{table.function_id.nunique()} functions, {len(table)} function × material rows "
      f"({(table.status == 'ok').sum()} ok). Saved {out}")

# %% Look at the result: the four test functions
test = {"F01": "raw_timber", "F03": "raw_cfw", "F06": "raw_biopol", "F19": "raw_knit"}
for fid, raw in test.items():
    t = table[(table.function_id == fid) & ((table.group == "baseline") | (table.case_id == raw))]
    print(f"\n{fid} {t.function.iloc[0]}")
    print(t[["case_id", "status", "kg_per_fu", "governing_requirement", "failed_screen"]].to_string(index=False))
