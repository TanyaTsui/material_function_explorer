"""
Step 2b: the environmental impact of each material in each function.

The result the model stands by is the NET impact per functional unit (settings.RESULT_LABEL, decided 3 Dec 2026):
modules A–C + module D + stored biogenic carbon (climate change only), for RAW products and baselines alike.
Modules A–C alone (as EPDs report it) are written too.

For every function variant, every material that passes it (status 'ok' in step 2a) and both scenarios (today, 2050).
RAW materials appear twice: as prototype (case 'raw_<product>') and scaled-up (case 'raw_<product>_scaled_up').

1. Modules A, C and D: kg per functional unit × the impact per kg of component 1, module by module.

2. Module B, when the function must last longer than the material (required service life T > technical life t):
       n = ceil(T / t) − 1                         times (round-up count, as EN 15978)
   prototype RAW and baselines: B4 replacement = n × kg × (A1–A3 + A4 + A5 + C1 + C2 + C3–C4)
   scaled-up RAW:               B3 repair      = n × r × kg × (the same),  r = settings.REPAIR_SHARE (10 %)
   Each replaced or repaired piece also goes through end of life, so its module D credit is added to D.
   A material without a technical life (blank in materials.csv) is never replaced or repaired.

3. Stored biogenic carbon: a time-dependent credit for the carbon stored in the product, a module of climate change
   of its own ('stored biogenic carbon (time-dependent)'; EF 3.1 counts biogenic CO2 uptake and release as 0):
       credit = kg × Σ over biogenic constituents: CO2 stored per kg × f(storage time)
   - virgin biomass:     f = GWP_bio of Guest et al. (2012), by rotation period and storage time, calculated with
                         their method (gwp_bio.py), so that rotations beyond their 100-year table can be used; can be
                         positive for short storage of slow-growing biomass: the carbon is released before the forest
                         has grown it back
   - recycled biomass and co-products ('secondary' in bioc_inputs.csv): f = −(1 − AGWP(H − s) / AGWP(H)), the
                         benefit of delaying a CO2 emission by s years within the 100-year horizon H (Bern carbon cycle,
                         Levasseur et al. 2010; method_constants/dcf_bern.csv)
   Storage time = how long each piece stays in use: T without replacement; t for each replaced piece and the rest of
   T for the last one. Repair: the (1 − r) of the mass that is never renewed stays T, the renewed r as replaced pieces.
   Storage ends at the end of use, whatever the end-of-life route.

Reads   01_data/02_processed/function_material_map/2a_kg_per_function.csv
        01_data/02_processed/unit_impacts_by_module_<scenario>.csv           (component 1)
        01_data/02_processed/unit_lcia_steps/1d_biogenic_carbon_by_constituent.csv
        01_data/01_raw/function_material_map/{functions,materials}.csv
        01_data/01_raw/cff_and_carbon_inputs/bioc_inputs.csv, method_constants/{carbon_archetypes,dcf_bern}.csv
Writes  01_data/02_processed/function_material_map/2b_function_impacts_by_module_<scenario>.csv
            one row per function × case × module × impact category
        01_data/02_processed/function_material_map/2b_function_impacts_total_net_<scenario>.csv     (the headline:
            A–C + D + stored biogenic carbon)
        01_data/02_processed/function_material_map/2b_function_impacts_total_A_to_C_<scenario>.csv  (A–C only)
            one row per function × case: kg, service lives, replacements or repairs, one column per impact category
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import gwp_bio as gwp
import function_sizing as fs

CLIMATE = "climate change"
STORAGE_MODULE = "stored biogenic carbon (time-dependent)"
MADE_AND_DISPOSED = ["A1–A3", s.CFF_RECYCLED_CONTENT, "A4", "A5", "C1", "C2", "C3–C4"]   # renewed by B3 and B4
HORIZON_YR = 100

# %% Read the inputs
kg = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv")
kg = kg[kg.status == "ok"].copy()
functions = pd.read_csv(s.FUNCTION_MAP_INPUTS / "functions.csv", encoding="utf-8-sig").set_index("function_id")
materials = pd.read_csv(s.FUNCTION_MAP_INPUTS / "materials.csv", encoding="utf-8-sig")
technical_life = materials.groupby("material_id").technical_life_yr.first()

# every RAW row becomes two cases: prototype and scaled-up
raw = kg[kg.group == "raw"]
cases = pd.concat([kg[kg.group == "baseline"].assign(variant=""),
                   raw.assign(variant="prototype"),
                   raw.assign(variant="scaled-up", case_id=raw.case_id + s.SCALED_UP)], ignore_index=True)
cases["technical_life_yr"] = cases.material_id.map(technical_life)

# the scaled-up variant is the best-case future (settings.SCALED_UP): its material properties, material use and service
# life are at their scaled-up ends, so its kg per function and technical life differ from the prototype's
function_rows = fs.load_tables()[0]
mid_props = fs.material_properties(materials)
for i in cases.index[cases.variant == "scaled-up"]:
    up = s.scaled_up_product(cases.at[i, "case_id"])
    props = {**mid_props[cases.at[i, "material_id"]], **up["properties"]}
    kg_up, _ = fs.kg_per_function(function_rows[function_rows.function_id == cases.at[i, "function_id"]], props)
    cases.at[i, "kg_per_fu"] = float(kg_up) * up["material_use_factor"]
    cases.at[i, "technical_life_yr"] = cases.at[i, "technical_life_yr"] * up["service_life_factor"]


# %% Replacements and repairs
def replacements(T, t):
    """n = ceil(T / t) − 1, or 0 if the material lasts at least T (or has no technical life)."""
    return 0 if pd.isna(t) or t >= T else int(np.ceil(T / t - 1e-9)) - 1


cases["n"] = [replacements(T, t) for T, t in zip(cases.required_service_life_yr, cases.technical_life_yr)]
cases["intervention"] = np.where(cases.n == 0, "none", np.where(cases.variant == "scaled-up", "repair", "replacement"))
# share of a new product made and disposed of per intervention: 1 for a replacement, r for a repair
cases["renewed_share"] = np.where(cases.intervention == "repair", s.REPAIR_SHARE, 1.0)
print(cases[cases.n > 0].groupby(["material_id", "intervention"]).function_id.apply(list).to_string())


# %% Time-dependent factor of stored biogenic carbon (gwp_bio.py: Guest et al. GWP_bio, calculated; Bern delay)
guest_factor, delay_factor = gwp.gwp_bio, gwp.delay_factor


constituents = pd.read_csv(s.STEPS_FOLDER / "1d_biogenic_carbon_by_constituent.csv")
constituents = constituents[constituents["kg CO2 stored"] > 0].rename(columns={"kg CO2 stored": "co2_stored_per_kg"})
origin = pd.read_csv(s.CFF_AND_CARBON_FOLDER / "bioc_inputs.csv").set_index(["case_id", "constituent"]).carbon_origin
rotation = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "carbon_archetypes.csv").set_index("archetype").rotation_period_yr
# a case's own rows first (a scaled-up variant with its own composition, e.g. raw_biopol_scaled_up), else its sheet's
constituents["origin"] = [origin[(c, k)] if (c, k) in origin.index else origin[(s.sheet_of(c), k)]
                          for c, k in zip(constituents.case_id, constituents.constituent)]
constituents["rotation_yr"] = constituents.carbon_archetype.map(rotation)


def storage_times(T, t, n):
    """How long each piece stays in use: [T] without replacement, else n pieces of t and the rest of T."""
    return [T] if n == 0 else [t] * n + [T - n * t]


def storage_credit(case_id, kg_per_fu, T, t, n, intervention):
    """kg CO2-eq per functional unit (negative = credit) for the biogenic carbon stored in the product."""
    credit = 0.0
    for c in constituents[constituents.case_id == case_id].itertuples():
        f = (lambda yr: guest_factor(c.rotation_yr, yr)) if c.origin == "virgin" else delay_factor
        pieces = sum(f(yr) for yr in storage_times(T, t, n))
        if intervention == "repair":           # the part never renewed stays the whole time, the renewed share is replaced
            factor = (1 - s.REPAIR_SHARE) * f(T) + s.REPAIR_SHARE * pieces
        else:
            factor = pieces
        credit += c.co2_stored_per_kg * factor
    return kg_per_fu * credit


cases["stored_carbon_credit"] = [storage_credit(c, m, T, t, n, i) for c, m, T, t, n, i in
                                 zip(cases.case_id, cases.kg_per_fu, cases.required_service_life_yr,
                                     cases.technical_life_yr, cases.n, cases.intervention)]


# %% Impacts per function, scenario by scenario
ID_COLS = ["function_id", "function", "role", "building_use", "material_id", "case_id", "group", "variant"]
for scenario in s.SCENARIOS:
    unit = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_by_module_{scenario}.csv")
    unit = unit[unit.module != "in product"]
    units = unit.groupby("impact_category").unit.first()
    per_kg = unit.pivot_table(index=["case_id", "impact_category"], columns="module", values="value")
    per_kg = per_kg.reindex(columns=s.ALL_MODULES).fillna(0.0)
    renewable = per_kg[MADE_AND_DISPOSED].sum(axis=1)               # one kg made, delivered, installed and disposed of

    rows = []
    for c in cases.itertuples(index=False):
        u = per_kg.loc[c.case_id]                                   # [category, module]
        modules = u.mul(c.kg_per_fu)                                 # kg × per kg, module by module
        renewed = c.n * c.renewed_share * c.kg_per_fu
        modules["B3"] = renewable.loc[c.case_id] * renewed if c.intervention == "repair" else 0.0
        modules["B4"] = renewable.loc[c.case_id] * renewed if c.intervention == "replacement" else 0.0
        modules[s.MODULE_D] = modules[s.MODULE_D] + u[s.MODULE_D] * renewed
        modules = modules[["A1–A3", s.CFF_RECYCLED_CONTENT, "A4", "A5", "B3", "B4", "C1", "C2", "C3–C4", s.MODULE_D]]
        long = modules.reset_index().melt(id_vars="impact_category", var_name="module", value_name="value")
        # stored biogenic carbon: a module of climate change (the time-dependent credit), part of the net
        long = pd.concat([long, pd.DataFrame([{"impact_category": CLIMATE, "module": STORAGE_MODULE,
                                               "value": c.stored_carbon_credit}])], ignore_index=True)
        for col in ID_COLS:
            long[col] = getattr(c, col)
        rows.append(long)

    by_module = pd.concat(rows, ignore_index=True)
    by_module["unit"] = by_module.impact_category.map(units).fillna(units[CLIMATE])
    by_module = by_module[ID_COLS + ["module", "impact_category", "unit", "value"]]
    by_module.to_csv(s.FUNCTION_MAP_FOLDER / f"2b_function_impacts_by_module_{scenario}.csv", index=False)

    # two totals tables: the net (the headline: A–C + D + stored carbon) and A–C alone (as EPDs report it)
    info = cases.set_index(ID_COLS)[["kg_per_fu", "required_service_life_yr", "technical_life_yr", "n", "intervention"]]
    info = info.rename(columns={"n": "replacements_or_repairs"})
    # an empty technical life means the material outlasts every function: write "n/a" so it doesn't look missing
    info["technical_life_yr"] = info.technical_life_yr.astype(object).where(info.technical_life_yr.notna(), "n/a")
    for suffix, rows_in in [("net", by_module.module == by_module.module),
                            ("A_to_C", ~by_module.module.isin([s.MODULE_D, STORAGE_MODULE]))]:
        totals = (by_module[rows_in].groupby(ID_COLS + ["impact_category"], sort=False).value.sum()
                  .unstack("impact_category"))
        totals.columns = [f"{c} [{units.get(c, units[CLIMATE])}]" for c in totals.columns]
        total = info.join(totals).reset_index()
        total.to_csv(s.FUNCTION_MAP_FOLDER / f"2b_function_impacts_total_{suffix}_{scenario}.csv", index=False)
    print(f"{scenario}: {len(total)} function × case rows, {len(by_module)} rows by module. Saved 2b_function_impacts_*")


# %% Look at one function: climate change per functional unit, lowest first
f = "F06-25"
show = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2b_function_impacts_total_net_today.csv")
cols = [c for c in show.columns if c.startswith(CLIMATE + " [")]
print(show[show.function_id == f].sort_values(cols[0])[["case_id", "kg_per_fu", "intervention", *cols]]
      .round(3).to_string(index=False))
