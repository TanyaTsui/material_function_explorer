# Component 2: function–material map

How many kg of each material each function needs, and (step 2b) the impact per function.

| Script | Status | What it does |
|---|---|---|
| `2a_calculate_kg_per_function.py` | done (1 Dec 2026) | Screens every material for every function and sizes those that pass, from first principles: kg per functional unit, the governing check, and a light–heavy range from the property ranges. The equations are in `03_model/function_sizing.py` (one function per archetype, shared with components 3 and 4). |
| `2b_calculate_function_impacts.py` | to do | kg per function × unit impacts of component 1, for the RAW products as prototype and as scaled-up; replacements (prototype, baselines) or repairs (scaled-up RAW) when the required service life is longer than the material's technical life; stored biogenic carbon. |
| `2c_check_function_material_map.py` | done for 2a | Hand calculations (glulam and steel beam, timber column, knit membrane, brick partition) and consistency checks; writes `04_results/tables/check_kg_per_function.csv`. |

Inputs: `01_data/01_raw/function_material_map/` (see its README). Output of 2a:
`01_data/02_processed/function_material_map/2a_kg_per_function.csv`.

## Decisions for step 2b (1 Dec 2026)

- Replacements: n = ceil(required service life ÷ technical life) − 1 (round-up count, as EN 15978).
- Prototype RAW variants and all baselines are replaced; scaled-up RAW variants are repaired instead: the same n, each
  renewing `REPAIR_SHARE` = 10 % of the mass (range 5–25 %, in `settings.py`), after the partial replacements in the
  facade scenarios of Francart et al. 2021.
- The scaled-up variant is the same Brightway database as the prototype with the manufacturing parameters at their
  scaled-up end (`01_data/01_raw/sensitivity/sensitivity_ranges.csv`).

Reference: the "RAW Function–Material Map" artifact.
