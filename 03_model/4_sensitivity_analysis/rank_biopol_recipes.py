"""
One-off helper for the biopol recipe levers: impact per kg of 3D-printed biopolymer for every binder × filler
combination (one filler, as Elifteria's Recipe 1), with every other parameter at the prototype value. Used to choose
the scaled-up (best) recipe: binder_id and filler_a_id in sensitivity_ranges.csv.

Run after steps 1a and 1b (the raw_biopol database must hold the binder sheets of 3 Dec 2026 and the CFF activities):
    conda activate mfe_env
    python 03_model/4_sensitivity_analysis/rank_biopol_recipes.py            # today and 2050

Writes 01_data/02_processed/sensitivity_analysis/biopol_recipe_ranking_<scenario>.csv:
    one row per recipe: binder, filler, every impact category (modules A–C, and A–C + D), and the mean rank over the
    impact categories (1 = best in every category). Prints the ranking for climate change and for the mean rank.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import bw2data as bd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import fixed_background as fb

SCENARIOS = sys.argv[1:] or s.ANALYSIS_SCENARIOS
BINDERS = {1: "pea protein isolate", 2: "soy protein isolate", 3: "agar", 4: "bone glue"}
FILLERS = {1: "bark", 2: "wood flour", 3: "cellulose reject fibres", 4: "hemp dust", 5: "seagrass", 6: "cotton (virgin)"}

bd.projects.set_current(s.BRIGHTWAY_PROJECT)
combos = [(b, f) for b in BINDERS for f in FILLERS]
n = len(combos)
draws = {"binder_id": np.array([b for b, _ in combos], dtype=float),
         "filler_a_id": np.array([f for _, f in combos], dtype=float),
         "filler_b_id": np.zeros(n), "filler_a_share": np.ones(n)}

s.SENSITIVITY_FOLDER.mkdir(parents=True, exist_ok=True)
for scenario in SCENARIOS:
    fg = fb.Foreground(s.foreground_database("raw_biopol", scenario))
    missing = set(draws) - {p.name for p in fg.params}
    if missing:
        raise SystemExit(f"{fg.db} has no parameters {sorted(missing)}: it is an import from before the binder options "
                         "(3 Dec 2026). Run steps 1a and 1b first, then this script again.")
    h, categories = fb.background_unit_impacts([fg])
    ac = fg.impacts_per_kg(draws, n, h, include_D=False)                       # [recipe, category]
    net = fg.impacts_per_kg(draws, n, h, include_D=True)
    table = pd.DataFrame({"binder_id": draws["binder_id"].astype(int), "binder": [BINDERS[b] for b, _ in combos],
                          "filler_a_id": draws["filler_a_id"].astype(int), "filler": [FILLERS[f] for _, f in combos]})
    for k, cat in enumerate(categories):
        table[f"{cat} (A–C)"] = ac[:, k]
        table[f"{cat} (A–C + D)"] = net[:, k]
    if np.ptp(net, axis=0).max() == 0:
        raise SystemExit(f"{fg.db}: every recipe gives the same result, so the recipe parameters do not reach the "
                         "exchanges. Run steps 1a and 1b first, then this script again.")
    ranks = pd.DataFrame(net).rank(axis=0)                                      # per category, 1 = lowest
    table["mean rank over categories (A–C + D)"] = ranks.mean(axis=1).to_numpy()
    out = s.SENSITIVITY_FOLDER / f"biopol_recipe_ranking_{scenario}.csv"
    table.to_csv(out, index=False)

    cc = f"{s.HEADLINE_CATEGORY} (A–C + D)"
    show = ["binder", "filler", cc, "mean rank over categories (A–C + D)"]
    print(f"\n{scenario}: climate change per kg (A–C + D), lowest first")
    print(table.sort_values(cc)[show].head(10).to_string(index=False))
    print(f"\n{scenario}: mean rank over the {len(categories)} impact categories, best first")
    print(table.sort_values("mean rank over categories (A–C + D)")[show].head(10).to_string(index=False))
    proto = table[(table.binder_id == 1) & (table.filler_a_id == 4)][cc].iloc[0]
    print(f"\nPrototype (pea protein + hemp dust): {proto:.3g}. Saved {out}")
