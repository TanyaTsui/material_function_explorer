"""
Step 2a: the kg of each material that each function needs.

Reads   01_data/01_raw/function_material_map/functions.csv   one row per function variant (30)
        01_data/01_raw/function_material_map/materials.csv   one row per material × property (27 materials)
Writes  01_data/02_processed/function_material_map/2a_kg_per_function.csv
        one row per function × material, with:
          status            'ok' (passes the screens and is sized), 'fails screen' or 'missing property'
          kg_per_fu         kg per functional unit, from the mid values of the property ranges
          kg_low, kg_high   the same with every property at the light or the heavy end of its range
          governing         the check that decides the size (e.g. 'sag', 'buckling', 'sound insulation (mass law)')
          failed_screen     why it fails, or which property is missing
          condition         a pass that depends on something (e.g. 'stackable units')

The equations are in 03_model/function_sizing.py (one function per archetype, explained there).
Every RAW material is tried in every function. A baseline is only tried in functions of an element type it is marked
'yes' for in materials.csv; it is still listed for the others, with status 'fails screen'.
"""
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs

# %% Read the inputs
functions, materials = fs.load_tables()
mid = fs.material_properties(materials)
light = fs.material_property_ends(materials, "light")
heavy = fs.material_property_ends(materials, "heavy")
info = materials.groupby("material_id", sort=False).first()
print(f"{len(functions)} functions, {len(info)} materials ({(info.group == 'raw').sum()} RAW)")

# %% Screen and size every function × material
rows = []
for f in functions.itertuples(index=False):
    for mat, m in info.iterrows():
        failed, missing, conditions = fs.screen(f, mid[mat])
        row = {"function_id": f.function_id, "function": f.name, "role": f.role, "building_use": f.building_use,
               "archetype": f.archetype, "required_service_life_yr": f.required_service_life_yr,
               "material_id": mat, "case_id": Path(m.lci_file).stem, "group": m.group,
               "kg_per_fu": None, "kg_low": None, "kg_high": None, "governing": "",
               "failed_screen": "; ".join(failed) if failed else ("missing " + ", ".join(missing) if missing else ""),
               "condition": "; ".join(conditions)}
        if failed:
            row["status"] = "fails screen"
        elif missing:
            row["status"] = "missing property"
        else:
            row["status"] = "ok"
            row["kg_per_fu"], row["governing"] = fs.kg_per_function(f, mid[mat])
            row["kg_low"], _ = fs.kg_per_function(f, light[mat])
            row["kg_high"], _ = fs.kg_per_function(f, heavy[mat])
        rows.append(row)

table = pd.DataFrame(rows)
cols = ["function_id", "function", "role", "building_use", "archetype", "required_service_life_yr", "material_id",
        "case_id", "group", "status", "kg_per_fu", "kg_low", "kg_high", "governing", "failed_screen", "condition"]
table = table[cols]
s.FUNCTION_MAP_FOLDER.mkdir(parents=True, exist_ok=True)
out = s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv"
table.to_csv(out, index=False)
print(f"{len(table)} function × material rows: {(table.status == 'ok').sum()} ok, "
      f"{(table.status == 'fails screen').sum()} fail a screen, {(table.status == 'missing property').sum()} miss a property")
print(f"Saved {out}")

# %% Overview: how many baselines pass each function, and the kg of the RAW materials
ok = table[table.status == "ok"]
overview = (ok[ok.group == "baseline"].groupby("function_id").size().rename("baselines that pass")
            .reindex(functions.function_id, fill_value=0).to_frame())
raw = ok[ok.group == "raw"].pivot(index="function_id", columns="material_id", values="kg_per_fu")
overview = overview.join(raw.round(2)).fillna("✗")
print(overview.to_string())

# %% Look at one function: every material that passes, lightest first
fid = "F01-A"
print(table[(table.function_id == fid) & (table.status == "ok")]
      .sort_values("kg_per_fu")[["material_id", "kg_per_fu", "kg_low", "kg_high", "governing", "condition"]]
      .round(2).to_string(index=False))
