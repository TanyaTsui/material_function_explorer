# Function–material map data

The two input tables of component 2, read by `03_model/function_sizing.py` and step 2a. They match the RAW
Function–Material Map artifact (version of 1 Dec 2026). The CSVs are UTF-8 with a byte-order mark so Excel shows ρ, σ, ≥
and ² correctly; pandas reads them with `encoding="utf-8-sig"`.

| File | One row per | Rows |
|---|---|---|
| `functions.csv` | function variant | 30 (10 functions) |
| `materials.csv` | material × property | 148 (22 baseline + 4 RAW materials) |

## functions.csv

The 10 functions the RAW products are meant for, each in variants:

| Role | Functions | Variants (suffix) |
|---|---|---|
| Structural | F01 beam, F02 joists, F03 column, F04 load-bearing wall | residential A (-A), office B (-B), public C3 (-C): loads from EN 1991-1-1 Table 6.2, spans and storey heights per use |
| Non-load-bearing | F05 interior partition | residential, office, public (-A, -B, -C): height, horizontal line load, sound class, service life |
| Decorative | F06 wall lining board, F07 ceiling panel, F08 acoustic absorber, F09 skirting | residential 25 yr, commercial 5 yr, temporary 1 yr (-25, -5, -1): same size, different required service life |
| Decorative | F10 interior membrane | commercial 5 yr, tensioned at 2 kN/m (-5); temporary 1 yr, decorative, holding only its own weight (-1) |

Columns:

- Identity: `function_id`, `base_function_id`, `name`, `role`, `building_use`, `element_type`, `functional_unit`,
  `required_service_life_yr` (the study period of the function).
- `archetype`: the structural case that sizes it (beam, beam_depth, column, panel, wall, membrane, fixed); the
  equations are in `function_sizing.py`.
- Inputs of the archetype (blank if not used): `load` and `load_unit` (kN/m for beams, walls and membranes, kN for
  columns, kN/m² for panels), `span_m` (span, or height for columns and walls), `sag_limit_n` (sag ≤ span ÷ n),
  `depth_to_width` (beam), `width_m` (fixed width of beam_depth), `per_fu` and `per_fu_unit` (metres of member or m² per
  functional unit), `slenderness_limit` (wall height ÷ thickness), `horizontal_load_kN_m` (partition, at 1.2 m height),
  `volume_per_fu_m3` (fixed geometry), `min_mass_kg_m2` (mass law for sound insulation), `safety_factor` (γ on
  strength: 1.5, membranes 5).
- Screens on the material: `form` (rigid or flexible), `min_length_m` (piece length; `stackable_ok` = yes lets bricks
  and blocks pass), `min_sigma_c_MPa` (0 means "must carry compression"), `min_alpha_w` (sound absorber).
- Where the values come from: `basis` (one line), `reference_class` (EC = Eurocode value, EC-P = Eurocode-based project
  choice, PS = other standard, NONE = no standard value), `references`, `reference_note` (the reasoning).

## materials.csv

One row per material and property, with the material fields repeated on every row so the file is self-contained.

- Material fields: `material_id`, `name`, `group` (baseline or raw), `family`, `kind` (bio or conventional),
  `used_for_F01` … `used_for_F10` (yes or no, one per function family: a baseline is only sized for the function
  families it is used for according to its product standard; RAW materials are tried everywhere), `used_for_basis`
  (the standard or documented use behind the ticks), `flexible` (1 or 0), `max_length_m`,
  `stackable`, `lci_file` (the LCI sheet of component 1),
  `material_note`.
- Technical service life (used in step 2b): `technical_life_yr` with `technical_life_low_yr` and
  `technical_life_high_yr` (range for the uncertainty analysis), and `technical_life_basis`. Blank means the material
  has no degradation mechanism that acts within the required service life indoors, so it is never replaced. Values come
  from literature only (cotton canvas 10 yr, and knit hemp by proxy); where there is none, a blanket 15 yr (biopol,
  mycelium).
- Property fields: `property` (`rho` kg/m³, `E` GPa, `sigma_f` / `sigma_c` / `sigma_t` MPa, `alpha_w`, the shape
  factors `phi_e`, `phi_f`, `phi_c` for steel and aluminium sections, which are sold as standard profiles; every other
  material, RAW included, is sized as a solid section). `solid_fraction` (the 3D-printed biopolymer): share of the outer volume that is material, the member is sized as solid, then its mass ×
  solid fraction for sag, bending, buckling and geometry-set sizes, not for crushing, tension or the mass law (function_sizing.py). `m_layer` (fabrics, kg/m²): areal mass of one layer; a membrane weighs at least one layer, whatever its load needs. A status ending in "(not used)" marks a value no function of that
  material uses (shown grey in the artifact), `low`, `high`, `unit`, `basis`, `status`, `sources`, `source_urls`, `property_note`.
  RAW rows have one value (low = high) and keep their uncertainty bands as `low_factor` / `high_factor`.

Baseline values are typical mean values: characteristic values from standards were converted (timber ÷ 0.7, glulam and
panels ÷ 0.8). Reinforced concrete σf and σt are derived for the whole section including rebar (see `property_note`).

## Changes on 1 Dec 2026

- Function library narrowed from 20 functions to the 10 the RAW products are meant for, in 30 variants; sizing changed
  from reference-product scaling (Ashby) to first principles, so `archetypes.csv` was removed (the old files are in git
  history, commit 59e382d).
- Dropped materials with no function left: PVC-U, ceramic tile, toughened glass, PTFE-coated glass fabric, and (1 Dec 2026) hemp fibre mat, which is flexible and so cannot be a rigid absorber panel (their LCIs
  stay in component 1). Aluminium is used for decorative interior functions only.
- Added: used-for yes/no columns per function family (F01–F10) with their basis, `stackable`, shape factors for steel and aluminium, technical service life.

## Partner-data coverage (RAW rows)

`partner_data` says whether the partner files in `02_docs/partner_data` cover a RAW property: `data`, `partial`, `none` or `not applicable`. `partner_data_note` says what the files give and where. Checked 1 Dec 2026 against: all_RAW_cases_partner_info.xlsx, biopol_fromElifteria.docx, knit_fromYuliya_261201.xlsx (+ explanation pdf), timber_fromAmin.xlsx; 3 Dec 2026 also biopol_fromCarl_May2026.xlsx and biopol_strengthTesting_fromGabriella_Feb2026.xlsx. The biopolymer's density, stiffness and strengths are material-level (the printed bead); its print pattern belongs in the shape factors. Empty for baseline materials.
