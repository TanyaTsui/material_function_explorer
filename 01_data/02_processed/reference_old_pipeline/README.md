# Reference: unit impacts of the old pipeline (26 Nov 2026)

The four unit impact tables as made by the first version of component 1 (commit `1e3d213`), which did the LCI and
LCIA calculations in its own scripts (Brightway only gave the impact of one unit of each background dataset).
Component 1 now does all calculations in Brightway; step 1f compares its tables with these.

Expected differences (everything else agrees to Brightway's float32 rounding, about 1 in a million):

- `baseline_structural_steel`, module A5: the circular footprint formula is now also applied to the recycled steel
  of the 3 % lost during installation (A5 takes 1.03 kg of product per kg installed). The old pipeline applied it
  only to the steel at the factory gate.

Since 27 Nov 2026 there is one LCI per RAW case. Step 1f compares `raw_<product>` with the reference's
`raw_<product>_prototype` rows and leaves out the reference's `_scaled_up` rows.

Since 4 Dec 2026 the RAW sheets differ from the reference (grid choice, biopol recipe, timber workshop, knit
pattern, CFW scale-up): step 1f reports their differences as expected. Only the baselines must still agree.
