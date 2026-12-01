# Component 2: function–material map

How many kg of each material each function needs, and (step 2b) the impact per function.

| Script | Status | What it does |
|---|---|---|
| `2a_calculate_kg_per_function.py` | done (1 Dec 2026) | Screens every material for every function and sizes those that pass, from first principles: kg per functional unit, the governing check, and a light–heavy range from the property ranges. The equations are in `03_model/function_sizing.py` (one function per archetype, shared with components 3 and 4). |
| `2b_calculate_function_impacts.py` | done (1 Dec 2026) | kg per function × unit impacts of component 1, module by module, for every material that passes, with the RAW products as prototype and scaled-up; B4 replacement (prototype RAW, baselines) or B3 repair (scaled-up RAW) when the required service life is longer than the material's technical life, with the module D of the renewed pieces; and the extra indicator 'climate change incl. stored biogenic carbon' (time-dependent credit: Guest et al. GWP_bio for virgin biomass, Bern-model delay for recycled biomass and co-products). Both scenarios. |
| `2c_check_function_material_map.py` | done | Hand calculations for 2a (beams, column, membrane, partition) and 2b (a replacement, a repair, the stored-carbon credit for virgin and reclaimed timber) and consistency checks; writes `04_results/tables/check_kg_per_function.csv`. |

Inputs: `01_data/01_raw/function_material_map/` (see its README) and the unit impacts of component 1. Outputs in
`01_data/02_processed/function_material_map/`: `2a_kg_per_function.csv`, and per scenario
`2b_function_impacts_by_module_<scenario>.csv` (function × case × module × impact category) and
two totals tables (function × case: kg, service lives, replacements or repairs, one column per impact category):
`2b_function_impacts_total_excl_D_<scenario>.csv` (modules A–C, the headline result, as EN 15804 reports it) and
`2b_function_impacts_total_incl_D_<scenario>.csv` (A–C plus module D, the credits beyond the system boundary).
A technical life of "n/a" means the material outlasts every function: it is never replaced or repaired.

## Decisions in step 2b (1 Dec 2026)

- Replacements: n = ceil(required service life ÷ technical life) − 1 (round-up count, as EN 15978).
- Prototype RAW variants and all baselines are replaced; scaled-up RAW variants are repaired instead: the same n, each
  renewing `REPAIR_SHARE` = 10 % of the mass (range 5–25 %, in `settings.py`), after the partial replacements in the
  facade scenarios of Francart et al. 2021.
- Stored biogenic carbon: storage time = how long each piece stays in use (required life, or technical life for replaced
  pieces); storage ends at end of use whatever the end-of-life route; reported as a separate indicator, so EF climate
  change keeps biogenic CO2 at 0. Origin of each biogenic constituent (virgin or secondary) in
  `cff_and_carbon_inputs/bioc_inputs.csv`; rotation period per carbon archetype in
  `method_constants/carbon_archetypes.csv` (estimates: wood 80, bamboo 5, cork 9, annual crops 1 year).
- The scaled-up variant is the same Brightway database as the prototype with the manufacturing parameters at their
  scaled-up end (`01_data/01_raw/sensitivity/sensitivity_ranges.csv`).

Reference: the "RAW Function–Material Map" artifact.
