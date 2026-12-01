# RAW material function explorer

Model behind the paper *(reference to be added)*: environmental impacts of conventional and RAW bio-based construction
materials, compared per building function instead of per kg. Part of Work Package 4 of the RAW project (Horizon Europe).

The repository is written to be read: one script per step, each script reads files and writes files, every
intermediate result is a CSV you can open in Excel. It runs once to produce the results; speed does not matter.

## The model in three components

| | Component | Question | Status |
|---|---|---|---|
| 1 | **Unit impacts** | What is the impact of 1 kg of each material (27 baselines, 4 RAW products as prototype), today and in 2050? | built |
| 2 | **Function–material map** | How many kg of each material does each function need, and what is its impact per function? | 2a done (kg per function); 2b to do |
| 3 | **Function explorer** | How do the materials compare, function by function? (interactive page) | to do |

```
 LCI sheets ──► 1. unit impacts ──────────────┐
 (per kg)       per kg, per module, 2 scenarios │
                                                ▼
 material properties ──► 2. kg per function ──► impact per function ──► 5. function explorer
 function requirements    (first principles)     (+ replacement or repair)
```

## Folders

```
01_data/
  01_raw/
    LCIs/                      one LCI sheet per case (Brightway Excel format); see its README
    cff_and_carbon_inputs/     per case: CFF archetype and end-of-life shares; constituents and carbon archetypes
    method_constants/          CFF and carbon archetype tables, the ecoinvent datasets of the CFF, GWP_bio and Bern tables
    function_material_map/     [component 2] functions (30 variants) and material properties
  02_processed/
    unit_impacts_by_module_<today|2050>.csv   ◀ result of component 1
    unit_impacts_total_<today|2050>.csv       ◀ result of component 1
    unit_lcia_steps/                          intermediate tables, one per script
02_docs/
  methods_unit_lcia.md         what component 1 calculates (equations, choices, limitations)
  lci_protocol/                how the 27 baseline LCIs were made with AI agents: protocol, pilot tests, official run
03_model/
  settings.py                  paths, Brightway project, scenarios, impact method
  1_unit_lcia/                 component 1, scripts 1a to 1f
  function_sizing.py           sizing equations, one function per archetype (components 2, 3, 4)
  2_function_material_map/     component 2, scripts 2a and 2c (2b to do)
  3_uncertainty_analysis/      test run (27 Nov 2026)
  4_sensitivity_analysis/      test run (27 Nov 2026)
  5_function_explorer/         to do
04_results/
  tables/, figures/            for the paper
```

## Run component 1

```bash
conda env create -f environment.yml      # once
conda activate mfe_env
cd 03_model/1_unit_lcia
python 1a_import_lcis.py                  # LCI sheets -> Brightway databases, with their parameters (today, 2050)
python 1b_add_cff.py                      # circular footprint formula: recycled content and module D, as parameters
python 1c_calculate_lcia.py               # Brightway LCA: impact per module, all cases (today, 2050)
python 1d_calculate_biogenic_carbon.py    # CO2 stored in the product
python 1e_combine_unit_impacts.py         # -> 01_data/02_processed/unit_impacts_*.csv
python 1f_check_unit_impacts.py           # checks and one figure
```

Each script is split into cells (`# %%`): in VS Code, click "Run Cell" to run one cell at a time and see its table
under it, or run the whole file as above. Steps 1a to 1c need Brightway with ecoinvent 3.12 cut-off and the premise
2050 database (an ecoinvent licence), in the Brightway project named in `03_model/settings.py`; 1b must follow 1a.
To change a path, the Brightway project or a database name, edit `03_model/settings.py`.

## Changing an input

| To change | Edit | Then run |
|---|---|---|
| an LCI (physical flows only; recycling allocation is applied by the model) | the sheet in `01_data/01_raw/LCIs/` | 1a to 1f |
| end-of-life shares or CFF archetype of a case | `cff_and_carbon_inputs/cff_inputs.csv` | 1a to 1f |
| a CFF parameter or dataset | `method_constants/cff_archetypes.csv`, `cff_datasets.csv` | 1a to 1f |
| the constituents of a case, or a carbon parameter | `cff_and_carbon_inputs/bioc_inputs.csv`, `method_constants/carbon_archetypes.csv` | 1d to 1f |

## Origin

Component 1 replaces the per-kg part of the earlier repository `biobased_construction_impact_calculator` (bcic), whose
comparative LCA of the four RAW prototypes stays there. Moved on 24 Nov 2026: the LCI sheets, the protocol
documentation, the function–material map data and the carbon tables. The CFF and carbon-storage equations follow
the bcic methods; the code is new.

## Citation and licence

*(to be added)*
