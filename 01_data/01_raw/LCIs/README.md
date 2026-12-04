# LCI sheets

One Excel file per case, in the Brightway Excel format: one block per activity, chained A1–A3 → A4 → A5 → C1 → C2 →
C3–C4, per kg of product. The file name is the case id used everywhere in the model.

| Files | Cases | Made by |
|---|---|---|
| `baseline_<material>.xlsx` | 27 baseline materials | the baseline LCI protocol, official run of 19 Nov 2026 (`02_docs/lci_protocol/`), then checked by hand |
| `raw_<product>.xlsx` | 4 RAW products, the prototype as measured by the partners | Tanya, from the partners' data (`RAW_LCA_inputs_v19`), in the same format |

## Changes on 27 Nov 2026 (one LCI per RAW case)

- Each RAW case has one LCI, the prototype: `raw_<product>_prototype.xlsx` became `raw_<product>.xlsx` (database
  `raw_<product>`, activity names without "prototype", sheet `LCI`). The prototype and scaled-up sheets are in
  `archive/` (not to be confused with `archive/raw_<product>.xlsx`, the two-variant workbooks of 24 Nov). The
  scaled-up values are now the far ends of the manufacturing ranges in
  `01_data/01_raw/sensitivity/sensitivity_ranges.csv`: scaling up is a path in the sensitivity analysis, not a case.
- Parameters are only the intrinsic levers (machines, recipe, reuse rate, end-of-life shares, distances, grid).
  Extrinsic values became fixed numbers in the exchange amounts, with their derivation in the exchange's `comment`
  ("fixed (extrinsic data): <formula> with <name> = <value>"): the 22 pea protein supply parameters of biopol (GFI
  data) and `sawnwood_kg_per_m3` of timber. Their uncertainty is covered by the pedigree ranges of the exchange amounts.
- Grid switch: the processes take their electricity from `electricity, low voltage, chosen grid` (module
  `electricity (grid choice)`), which takes 1 kWh from one of five low-voltage markets, chosen by the parameter `grid`:
  1 NO, 2 FR, 3 NL, 4 DE, 5 PL (a dummy shortlist; the prototype is 3, NL). The pea protein steps keep the European
  medium-voltage grid (the supplier's process, extrinsic).
- The exchange tables got the header `comment` on their notes column.
- Check: component 1 gives the same results for the four RAW cases as the old `raw_<product>_prototype` rows.

## Changes on 4 Dec 2026 (later: grid, timber 3D scanning)

- Grid switch in all four RAW sheets: `grid` 1 = CH (the European low-voltage grid with the lowest climate change
  per kWh in ecoinvent 3.12, from rank_electricity_grids.py), 2 = European average (`market group for electricity,
  low voltage`, RER). Prototype 2 (was 3 = NL of a dummy five-grid shortlist). Check at import that the RER market
  group exists in the premise 2050 databases. Previous files: `archive/raw_<case>_before_grid_2026-12-04.xlsx`.
- raw_timber: 3D scanning step removed (Tanya); cutting now takes the CT scanning output.

## Changes on 4 Dec 2026 (raw_timber, Tallinn workshop)

Source: Johannes's submission "Wood, Professional assessment" (Tallinn workshop, 23 Oct 2026,
`02_docs/partner_data/all_TallinnWorkshop_LCIinputs.xlsx`); decisions by Tanya. Previous file:
`archive/raw_timber_before_workshop_2026-12-04.xlsx`.

- CT scanning (prototype): machine weight 500 kg (200–1000), throughput 8,000 kg/h (4,000–16,000), life 50,000 h
  (16,000–70,000), yield 100 %: Johannes. Power 50 kW (30–100): Johannes's own guess, within the rated power of CT
  scanners (50–100 kVA, NREL 2024).
- New step `raw_timber, cutting` between 3D scanning and planing: 100 kg, 3 kW, 170 kg/h, 30,000 h (Johannes);
  yield 80 % (70–90 %) from Amin, who does the timber allocation (Johannes's 66 % not used).
- Dowels: virgin hardwood (`market for sawnwood, hardwood, raw, dried (u=10%)`, RER, 675.84 kg/m3 as in
  baseline_sawn_hardwood_oak) instead of virgin softwood; parameter `soft_wood_virgin_share_pct` renamed
  `hard_wood_virgin_share_pct`.
- Scaled-up ends (sensitivity_ranges.csv): CT as an industrial log CT scanner (MiCROTEC CT Log: 60–160 m/min, 24/7),
  throughput 16,200 kg/h, life 87,600 h; weight 10,000 kg and power 50 kW stay v19 assumptions (no public source).
  End of life (landfill / incineration / recycling / reuse) 5 / 10 / 35 / 50 % from Johannes. Technical life 50 yr
  (40–60) in materials.csv, same in both scenarios.

## Changes on 24 Nov 2026 (move to this repository)

- Each RAW workbook (`raw_<product>.xlsx`, with a prototype and a scaled-up sheet) was split into two files, one per
  variant, so that every case has its own LCI. Shared sheets (the pea protein isolate of biopol) are in both files.
- Module B (the B3 repair and B4 replacement blocks) was removed from the RAW files: it depends on the function and is
  added in component 2. C1 now takes the A5 output directly. At typical values both blocks were 0, so modules A and C do
  not change.
- Each split file got its own database name (`raw_<product>_<variant>`). A note at the bottom of its README sheet says
  what was done.
- The original workbooks are in `archive/`, with `baseline_straw_bale` and `baseline_soft_wood_fibre_board` (dropped
  from the material list) and the commented biopol workbook of 19 Nov.

- RAW timber (both files): the recycled-content CFF rows were taken out of the first step (the allocation factor A,
  the quality ratios, and the (1 − A) × Qs/Qp virgin sawnwood row). The reclaimed wood is now one physical flow
  (0.99 kg per kg entering the first step, plus 0.01 kg virgin sawnwood); the model applies the CFF to it (step 1b).

**Rule for all LCI sheets:** they hold physical flows only. How the benefit of recycling is shared between the user and
the supplier of recycled material is applied by the model (`03_model/1_unit_lcia/1b_add_cff.py`).

## Changes on 26 Nov 2026 (clean-up for import with bw2io)

Every file now imports with `bw2io.ExcelImporter` and `write_database(activate_parameters=True)`. Checked on 26 Nov 2026
in a test Brightway project: all 35 files import, all exchanges link, and the 805 technosphere amounts recalculated from
the parameters equal the amounts of the 24 Nov version (except the sawnwood, below).

- One database per file, named after the file (the baselines all used `raw_baselines`, and two of them have an
  activity of the same name).
- Unit spellings as in ecoinvent: `kg` → `kilogram`, `m3` → `cubic meter` (7 exchanges, 4 baselines).
- RAW files: the per-activity `Parameters` blocks are merged into one `Database parameters` block at the top of the
  first LCI sheet. Before, each file used one group name for all its activities, equal to the database name, which
  Brightway does not allow, and some formulas used parameters of another activity (e.g. `eol_pct_*` in C2). The
  second sheet of biopol lost its own `Database` row (bw2io allows one per file).
- RAW timber: the virgin sawnwood is in cubic meter, as in ecoinvent (was kilogram, which made it ~430 times too
  large). New parameter `sawnwood_kg_per_m3` = 434.643 (ecoinvent dry mass 388.074 kg/m3 × 1.12 for 12 % moisture).
- Baselines: README sheets start with `skip` (else bw2io reads them as data); a README sheet was added where missing.
  The note rows in the exchange tables (`(no row) ...`, cut-off routes without a dataset, and `DQR note`) were moved to
  the README sheet.

Parameters (RAW files only; the baselines have fixed amounts) carry their ranges in the stats_arrays columns, for
sensitivity and uncertainty analysis in Brightway.
