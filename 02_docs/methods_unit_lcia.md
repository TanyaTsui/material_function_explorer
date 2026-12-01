# Methods: unit impacts of the baseline and RAW materials (component 1)

What component 1 calculates, and how. Code: `03_model/1_unit_lcia/` (one script per step below). Result: the four
tables in `01_data/02_processed/`.

## 1. What is assessed

**31 cases**, each 1 kg of a construction material:

- 27 **baseline** materials (conventional and bio-based), one LCI each, written with the baseline LCI protocol
  (`02_docs/lci_protocol/`).
- 4 **RAW** products, each in two variants: as built in the project (the **prototype**, one LCI sheet each) and
  **scaled-up** (case `<sheet>_scaled_up`, since 1 Dec 2026). The scaled-up variant is the prototype sheet with its
  manufacturing parameters at their scaled-up end ('improved' in `01_data/01_raw/sensitivity/sensitivity_ranges.csv`,
  group 'manufacturing'); design, circularity, location and material performance stay at prototype values, so the
  difference between the variants is the effect of scale alone. Step 1a imports it as its own Brightway database, so
  1b–1f treat it like any other case; it shares the prototype's rows of `cff_inputs.csv` and `bioc_inputs.csv`.
  Several manufacturing values are still placeholders (marked 'dummy' in the ranges), so the scaled-up results are
  provisional. (Until 27 Nov 2026 the variants were two separate sheets; step 1f compares the new scaled-up results
  with those, for information.)

**Functional unit of component 1:** 1 kg of the material, installed, over one life (cradle to grave plus module D). The
amount needed for a function, and how often it is repaired or replaced, come in component 2.

**Two scenarios:** *today* (ecoinvent 3.12 cut-off as it is) and *2050* (the same database rewritten by premise with the
IMAGE SSP2-L pathway for 2050). Only the background changes between them; the LCIs are the same.

**Impact method:** EF 3.1, all 25 categories as implemented in ecoinvent 3.12 (`ecoinvent-3.12 / EF v3.1` in Brightway).

**Brightway does all calculations.** The LCI sheets are imported into Brightway (bw2io), with their parameters, and
all LCI and LCIA calculations are done by Brightway (bw2calc). Versions are pinned in `environment.yml`.

**Deterministic:** each parameter is taken at its typical value. The parameters of the RAW sheets and of the CFF carry
ranges (stats_arrays columns), so that sensitivity and uncertainty analysis can be run on the same Brightway databases
later; they are not used here.

## 2. Life cycle modules (EN 15804)

| Module | Included | Where it comes from |
|---|---|---|
| A1–A3 product | yes | LCI sheet |
| A4 transport to site | yes | LCI sheet |
| A5 installation (incl. installation losses) | yes | LCI sheet |
| B1–B7 use | **no** | depends on the function: component 2 |
| C1 deconstruction | yes | LCI sheet |
| C2 transport to waste processing | yes | LCI sheet |
| C3–C4 waste processing and disposal | yes | LCI sheet |
| D benefits beyond the system boundary | yes | calculated (section 4) |
| CFF correction for recycled input (part of A1–A3) | yes, on its own row | calculated (section 4) |
| Biogenic carbon stored in the product | reported separately | calculated (section 5) |

The RAW workbooks originally also held B3 (repair) and B4 (replacement) blocks. They were removed when the workbooks
were split per variant (24 Nov 2026), so that module B is counted once, in component 2. At typical values both were 0.

## 3. Modules A and C (steps 1a and 1c)

Each LCI sheet is a chain of blocks: A1–A3 → A4 → A5 → C1 → C2 → C3–C4 (the `module` field of each activity). Each
block's first input is the output of the block before it, so the last activity of a block needs everything up to the
end of that block.

1. **Import** (step 1a): each sheet becomes one Brightway database per scenario: `<case id>`, linked to ecoinvent 3.12
   cut-off, and `<case id>__2050`, linked to the premise 2050 database. The sheet's parameters become database
   parameters, and Brightway recalculates the exchanges that have a formula. The import stops if an exchange cannot be
   linked to the scenario's database.
2. **Cumulative impact** (step 1c): for every case, Brightway calculates the impact of 1 unit of the last activity of
   each module, i.e. the impact cumulated from cradle to the end of that module, for the 25 EF 3.1 categories. Per
   scenario, one Brightway LCA holds all cases; its matrix is factorised once and solved for each module end in turn.
3. **Impact of a module** = cumulative(end of M) − cumulative(end of the module before M), with nothing before A1–A3.
   The modules therefore add up to the cradle-to-grave impact of 1 kg.

**Losses.** When A5 needs, for example, 1.03 kg delivered per kg installed, step 3 subtracts the cumulative impact of
1 kg (not 1.03 kg) delivered, so the production and transport of the lost 0.03 kg are counted in A5, as EN 15804 asks.

**Precision.** Brightway stores matrix values as 32-bit floats, so results can differ from a calculation in 64-bit
floats by about one in a million; differences between modules magnify this slightly.

**Check.** Step 1f compares the results with those of the first version of the model (26 Nov 2026), which did the same
calculation in its own scripts (`01_data/02_processed/reference_old_pipeline/`). They agree apart from Brightway's
rounding and one expected difference (section 4).

## 4. Circular footprint formula: recycled input and module D (step 1b)

**Principle.** The LCI sheets hold only physical flows: what goes in and out, in what amounts. The allocation of
recycling between the user and the supplier of recycled material is a method choice, applied by the model on both
sides with the circular footprint formula (CFF) of the EU Environmental Footprint method and one set of parameters.

Why both sides: ecoinvent's cut-off datasets give recycled material without the burden of the product it came from
(the user keeps the whole benefit, as if A = 1). The CFF gives the user the share A of the benefit and the supplier at
end of life the share 1 − A. Crediting the supplier in module D while the user also keeps the whole benefit in A1–A3
would count the share 1 − A twice (for metals, A = 0.2: 80 % of the benefit twice).

Each case belongs to one CFF archetype, or to one per part (`cff_inputs.csv`). The archetype gives the parameters and
the datasets (`method_constants/cff_archetypes.csv`; values and sources from the protocol workbook), the case gives
its end-of-life shares (the same shares as its C3–C4 block). Per kg of product:

```
recycled content (added to A1–A3) = m_recycled × (1 − A) × (Qsin/Qp × E_virgin − E_recycled)
material credit (D)               = −(1 − A) × (R_recycling + R_reuse) × (Qsout/Qp) × E_avoided product
energy credit (D)                 = −(1 − B) × R_incineration × LHV × (X_heat × E_heat + X_el × E_el / 3.6)
```

**In Brightway** (step 1b). The parameters (A, Qsin/Qp, Qsout/Qp, B, LHV, X_heat, X_el, mass share, end-of-life
shares) become database parameters of each case, named `cff_<archetype>_<parameter>`
(`unit_lcia_steps/1b_cff_parameters.csv` lists them). For the RAW cases, the end-of-life shares are formulas of the
sheet's `eol_pct_*` parameters, so modules C3–C4 and D move together in a sensitivity run. Two kinds of activity are
added to each case, with amounts that are formulas of these parameters:

- **recycled content (CFF)**, per unit of recycled material: `+(1 − A) × Qsin/Qp` of the virgin material and
  `−(1 − A)` of the recycled material. It is an input of the activity that uses the recycled material, with the same
  amount, so Brightway scales it with the recycled input.
- **module D (CFF)**, per kg of product: the material and energy credits below, as negative inputs of the avoided
  product, electricity and heat. It is calculated on its own (it is not part of the chain).

Datasets in other units than kg (virgin sawnwood, in cubic meter) are converted with the `kg per unit` column of
`cff_datasets.csv`.

**Recycled content.** `m_recycled` is the amount of the archetype's recycled material that the LCI uses, so the
recycled content is read from the LCI itself, losses in production included. Step 1c reports
`(amount of the CFF activity used by the A1–A3 chain) × (its impact per unit)` as the CFF row, and A1–A3 without it.
The CFF for recycled material lost during installation (A5 losses) is counted in A5, like the rest of the lost
material. (The first version of the model applied the CFF only at the factory gate; for structural steel, with 3 %
installation losses, its A5 differs by 3 % of the CFF row.) With the correction,
each kg of recycled input costs `A × E_recycled + (1 − A) × Qsin/Qp × E_virgin`, as the CFF asks. The correction is
reported on its own row, "A1–A3 recycled content (CFF)", next to A1–A3. Two cases have one:

| Case | Recycled material in the LCI | Virgin material it stands in for | A, Qsin/Qp |
|---|---|---|---|
| RAW timber | reclaimed wood (waste wood market, as in v19), 1.25 kg per kg of product | virgin sawnwood | 0.8, 1 |
| Structural steel | steel, structural, 100 % scrap, 1 kg per kg | converter steel (to check) | 0.2, 1 |

Until 24 Nov 2026 the RAW timber LCI applied this correction in its own sheet (with Qsin/Qp = 0.9); it now holds the
plain flows (0.99 kg reclaimed wood and 0.01 kg virgin sawnwood per kg entering the first step) and the model applies the
correction with the archetype's values.

**Module D.** Material credit + energy credit. A case whose parts belong to different archetypes has one row per part,
each with its mass share, and module D is `Σ mass share × (material credit + energy credit)` over its parts. Only
reinforced concrete has two parts so far: concrete (95.5 %, mineral archetype) and reinforcing steel (4.5 %, steel
archetype), both with the shares of its C3–C4 block (99 % to reinforced concrete recycling, where the rebar is recovered,
1 % landfill).

| Symbol | Meaning | Source |
|---|---|---|
| A | allocation of the benefit of recycling between the user (A) and the supplier (1 − A) of recycled material | archetype (JRC Annex C defaults where available) |
| m_recycled | kg of recycled input per kg of product (the CFF's R1, as an amount) | the LCI (the exchange of the recycled material) |
| Qsin/Qp, Qsout/Qp | quality of the recycled input / output relative to the primary material | archetype (JRC defaults for glass and metals; otherwise assumptions) |
| E_virgin, E_recycled | impact of 1 kg of the virgin material and of the recycled material as the LCI uses it | Brightway; datasets in `method_constants/cff_datasets.csv` |
| mass share | share of the case's mass that belongs to this archetype (1 unless the case has parts) | `cff_inputs.csv` |
| R_recycling, R_reuse, R_incineration | end-of-life shares | `cff_inputs.csv` (NMD end-of-life defaults, as in C3–C4); RAW cases: the sheet's `eol_pct_*` parameters |
| B | allocation factor of energy recovery; 0 in the EF method | archetype |
| LHV | lower heating value, MJ per kg | archetype |
| X_heat, X_el | heat and electricity efficiency of the incinerator | archetype |
| E_avoided product, E_heat (per MJ), E_el (per kWh) | impact of the avoided product and energy | Brightway; datasets in `cff_datasets.csv` |

**Choices and limitations**

- **Recycled content is only corrected where the LCI shows it as its own flow** (the archetype's recycled material).
  Datasets that mix primary and recycled material inside ecoinvent are not corrected, because the model cannot see their
  recycled share: the aluminium market used for aluminium extrusion, the reinforcing steel of reinforced concrete, flat
  glass (cullet), and possibly wood panels and gypsum board. For aluminium this matters most (module D credits 94 %
  recycling). The fix, in the spirit of the principle above, is to write such an LCI as explicit primary and recycled
  flows, as for RAW timber. Open point.
- **Reuse is credited like recycling.** The RAW LCI sheets treat reuse as recycling under cut-off; module D does the same.
- **The recycling process at end of life is counted in full in C3–C4** (as in the LCI sheet), not multiplied by (1 − A).
- **The datasets of `cff_datasets.csv`** were matched by name; those marked "check" (e.g. converter steel as the virgin
  counterpart of scrap-based structural steel, at a different processing stage) need confirming.
- EN 15804+A2 (behind the ÖKOBAUDAT EPDs used in the protocol check) uses a different module D rule; the CFF is used here
  because the impact method is the EF method.

## 5. Biogenic carbon stored in the product (step 1d)

Per constituent of the product (`bioc_inputs.csv`, losses excluded: only what ends up in the product):

```
CO2 stored = kg per kg of product ÷ (1 + u) × carbon fraction of dry mass × 44/12
```

with `u` the moisture content on a dry basis (from `bioc_inputs.csv` if given, otherwise the default of the carbon
archetype) and the carbon fraction from the constituent's carbon archetype (`method_constants/carbon_archetypes.csv`;
0 for mineral, metal and fossil constituents).

The result, in kg CO2 per kg of product, is the same in both scenarios and is **reported next to the impact categories,
not inside "climate change"**. How much credit the stored carbon deserves depends on how long it stays stored (the
service life), which depends on the function. Component 2 therefore applies the time-dependent credit: GWP_bio of
Guest et al. (2012) for virgin biomass and the dynamic characterisation factor of Levasseur et al. (2010) for
co-products and recycled biomass (tables in `method_constants/gwpbio_table.csv` and `dcf_bern.csv`), as in the bcic model.

**No double counting with EF 3.1.** The EF method's simplified approach to biogenic carbon gives biogenic CO2 uptake
and emission a factor of 0 in "climate change", so that only biogenic methane counts. Step 1c checks this for
`carbon dioxide, in air` and `carbon dioxide, non-fossil` and stops if a factor is not 0 (in which case stored carbon
would be counted twice and this section has to change).

Not included: CO2 taken up by lime binders as they carbonate (relevant for hempcrete).

## 6. The output tables

| File | Shape | Content |
|---|---|---|
| `unit_impacts_by_module_<scenario>.csv` | long: one row per case × module × impact category | A1–A3, A1–A3 recycled content (CFF), A4, A5, C1, C2, C3–C4, D; plus one row per case with module `in product`, category `biogenic CO2 stored`, unit kg CO2 |
| `unit_impacts_total_<scenario>.csv` | wide: one row per case | one column per impact category (unit in the column name) = sum of all these rows; last column: biogenic CO2 stored (kg CO2) |

`case_type` is `baseline` or `RAW`. All values are per kg of product.

Intermediate tables of each step are in `01_data/02_processed/unit_lcia_steps/`, named after the step that writes them.

## 7. Inputs written by hand (to check)

- **RAW rows of `cff_inputs.csv` and `bioc_inputs.csv`** (source column: "written by hand from the RAW LCI"). Archetypes
  and constituents were read from the RAW LCI sheets. Where no archetype fits (seagrass, pea protein, glycerol,
  xanthan gum) the closest or the conservative one was taken (lower stored carbon for RAW) and flagged.
- **The two concrete baselines** (non-structural and reinforced structural) both use the `concrete` rows of the official
  protocol run, which had one (unreinforced) concrete. Reinforced concrete has an extra steel row in `cff_inputs.csv`
  (4.5 % of the mass, from its A1–A3); its constituent list in `bioc_inputs.csv` lacks the steel, which holds no
  biogenic carbon, so the stored CO2 (0) is unaffected.
- **The datasets of `cff_datasets.csv`** marked "check" (locations, and the virgin counterpart of scrap steel).
