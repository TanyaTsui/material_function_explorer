# Component 2: function–material map

How many kg of each material each function needs, and (step 2b) the impact per function.

| Script | Status | What it does |
|---|---|---|
| `2a_calculate_kg_per_function.py` | done (1 Dec 2026) | Screens every material for every function and sizes those that pass, from first principles: kg per functional unit, the governing check, and a light–heavy range from the property ranges. The equations are in `03_model/function_sizing.py` (one function per archetype, shared with components 3 and 4). |
| `2b_calculate_function_impacts.py` | done (1 Dec 2026) | kg per function × unit impacts of component 1, module by module, for every material that passes, with the RAW products as prototype and scaled-up; B4 replacement (prototype RAW, baselines) or B3 repair (scaled-up RAW) when the required service life is longer than the material's technical life, with the module D of the renewed pieces; and the stored biogenic carbon as a module of climate change (time-dependent credit: Guest et al. GWP_bio for virgin biomass, Bern-model delay for recycled biomass and co-products). The headline is the net: A–C + D + stored carbon (3 Dec 2026). Both scenarios. |
| `2c_check_function_material_map.py` | done | Hand calculations for 2a (beams, column, membrane, partition) and 2b (a replacement, a repair, the stored-carbon credit for virgin and reclaimed timber) and consistency checks; writes `04_results/tables/check_kg_per_function.csv`. |

Inputs: `01_data/01_raw/function_material_map/` (see its README) and the unit impacts of component 1. Outputs in
`01_data/02_processed/function_material_map/`: `2a_kg_per_function.csv`, and per scenario
`2b_function_impacts_by_module_<scenario>.csv` (function × case × module × impact category) and
two totals tables (function × case: kg, service lives, replacements or repairs, one column per impact category):
`2b_function_impacts_total_net_<scenario>.csv` (the headline result: modules A–C + module D + stored biogenic carbon,
the last for climate change only) and `2b_function_impacts_total_A_to_C_<scenario>.csv` (modules A–C alone, as EPDs
and EN 15804 report it). The parts (each module, D and the stored carbon) are in the by-module table.
Until 3 Dec 2026 the tables were `..._excl_D_...` (A–C, then the headline) and `..._incl_D_...`; those files are no
longer written and can be deleted.
A technical life of "n/a" means the material outlasts every function: it is never replaced or repaired.

## Decisions in step 2b (1 Dec 2026)

- Replacements: n = ceil(required service life ÷ technical life) − 1 (round-up count, as EN 15978).
- Prototype RAW variants and all baselines are replaced; scaled-up RAW variants are repaired instead: the same n, each
  renewing `REPAIR_SHARE` = 10 % of the mass (range 5–25 %, in `settings.py`), after the partial replacements in the
  facade scenarios of Francart et al. 2021.
- Stored biogenic carbon: storage time = how long each piece stays in use (required life, or technical life for replaced
  pieces); storage ends at end of use whatever the end-of-life route; a module of climate change of its own (EF
  3.1 itself keeps biogenic CO2 at 0), counted in the net. Origin of each biogenic constituent (virgin or secondary) in
  `cff_and_carbon_inputs/bioc_inputs.csv`; rotation period per carbon archetype in
  `method_constants/carbon_archetypes.csv`, with sources in its `rotation_basis` column: softwood 80 yr (usual
  spruce and pine rotations 60–120 yr; Pretzsch 2020, Roberge et al. 2016), hardwood 100 yr (oak and beech are
  150–250 yr, but Guest et al. 2012 tabulate up to 100 yr, so the penalty for short storage is understated), bamboo
  5 yr (Wi et al. 2017), cork 9 yr (bark stripped every 9 years), annual crops 1 yr.
- Technical life (`materials.csv`): from literature where a degradation study exists (cotton canvas 10 yr, Yang &
  Song 2022; the same study as proxy for the knitted hemp membrane); no replacement for materials without an indoor
  degradation mechanism; a blanket 15 yr (range 5–25 in the uncertainty analysis) for 3D-printed biopolymer and
  mycelium, because no durability literature exists for them. Partner estimates are not used.
- The scaled-up variant is the same Brightway database as the prototype with the manufacturing parameters at their
  scaled-up end (`01_data/01_raw/sensitivity/sensitivity_ranges.csv`).

## Decisions on the function library (1 Dec 2026)

- Partition horizontal line loads: the recommended values of EN 1991-1-1 Table 6.12 (0.5 / 0.5 / 1.0 kN/m), so that
  the model is not tied to one country. The Dutch national annex gives 0.3 kN/m inside a dwelling, so 0.5 kN/m is on
  the safe side for residential partitions.
- Partition sound insulation: the minimum mass follows Rw = 30.9·lg(m′) − 22.2 dB for single-leaf heavy walls
  (E DIN 4109 / EN 12354-1, as given in Wienerberger's technical information), used as a proxy for every material:
  Rw 35 / 40 / 45 dB → 71 / 103 / 150 kg/m². (Until 1 Dec 2026 a rule of thumb, 100 kg/m² = 40 dB with +6 dB per
  doubling, gave 56 / 100 / 178 kg/m².)

## Known issues (documented, not fixed)

- RAW timber prototype: A1–A3 climate change is slightly negative (−0.04 kg CO2-eq/kg, from its biogenic and fossil
  sub-indicators); the scaled-up variant is not. Something in the prototype LCI sheet gives a small credit.
- Negative non-carcinogenic human toxicity for CFW, hempcrete and the knit, probably the EF 3.1 / ecoinvent artefact of
  heavy-metal uptake by crops counted as negative emissions to soil. Not traced.
- Module D comes from the circular footprint formula and includes the energy-recovery credit (substitution logic). It
  is reported separately (A–C is the headline) and not adjusted.

Reference: the "RAW Function–Material Map" artifact.

## Scaled-up variant = best case (4 Dec 2026)

The scaled-up variant of each RAW product now moves every lever of sensitivity_ranges.csv to its scaled-up end, in
all groups (settings.SCALED_UP): the LCI parameters at import (step 1a), and in steps 2b and 3c its material properties
(property_<p>), material use (× material_use_factor) and technical life (× service_life_factor). Its kg per function
is therefore resized in 2b; the prototype keeps the kg of step 2a. The biopol recipe levers stay at the prototype
(settings.SCALED_UP_KEEP_PROTOTYPE). Screens are not re-run for the scaled-up properties: it competes in the same
functions as its prototype.
