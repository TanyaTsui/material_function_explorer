"""
Step 3b: paired Monte Carlo of the impacts per kg of every case (data-quality uncertainty).

Sampled together in every draw:
  - the ecoinvent background (Brightway's own distributions);
  - every foreground exchange to the background: a lognormal pedigree factor from its TeR / GeR / TiR scores
    (RAW exchanges without scores: the dummy default 2 / 2 / 2);
  - every LCI parameter: ±20 % triangular (shares rescaled to their sum).
Fixed: the CFF constants and the grid choice. The material properties (kg per function) are sampled in step 3c.

First a check: with nothing sampled, the same calculation must give the unit impacts of component 1.

Every case of component 1 is sampled, so also the scaled-up RAW variants (their own databases since 1 Dec 2026).

Writes 01_data/02_processed/uncertainty_analysis/3b_unit_impact_draws_<scenario>.csv
       long table: draw, case_id, impact_category, value (modules A–C per kg), value_D (module D per kg)
       01_data/02_processed/uncertainty_analysis/3b_recipe_draws_<scenario>.csv
       the recipe parameters of each draw for the RAW cases with a recipe (raw_biopol): draw, case_id, parameter,
       value. Step 3c works out the stored biogenic carbon of the same draws from them (stored_carbon.py).

Usage: python 3b_sample_unit_impacts.py [draws] [scenario ...]      e.g.  python 3b_sample_unit_impacts.py 1000 today
       (default: 200 draws, the scenarios of settings.ANALYSIS_SCENARIOS)
"""
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
import bw2data as bd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import monte_carlo as mc
import stored_carbon as sc

N_DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 200   # test run: 200; more for the paper
SEED = 42
SCENARIOS = sys.argv[2:] or s.ANALYSIS_SCENARIOS

bd.projects.set_current(s.BRIGHTWAY_PROJECT)
cases = sorted(pd.read_csv(s.PROCESSED_DATA / "unit_impacts_total_today.csv").case_id)
s.UNCERTAINTY_FOLDER.mkdir(parents=True, exist_ok=True)

for scenario in SCENARIOS:
    dbs = [s.foreground_database(c, scenario) for c in cases]
    params = {db: mc.database_parameters(db) for db in dbs}

    # %% Check: nothing sampled -> the unit impacts of component 1
    fixed = {db: mc.evaluate_parameters(params[db], {}, 1) for db in dbs}
    check_ac, check_d, names = mc.run(cases, scenario, mc.foreground_datapackage(dbs, fixed, 1), 1,
                                      use_distributions=False, progress=0, split_D=True)
    check = check_ac + check_d
    reference = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_total_{scenario}.csv").set_index("case_id")
    reference.columns = [c.split(" [")[0] for c in reference.columns]
    ref = reference.loc[cases, names].to_numpy()
    worst = np.max(np.abs(check[0] - ref) / np.maximum(np.abs(ref).max(axis=0), 1e-30))
    print(f"{scenario}: check against component 1, largest difference {worst:.1e} (relative to the largest case)",
          flush=True)
    if worst > 1e-4:
        raise ValueError("the Monte Carlo set-up does not reproduce component 1; stopping")

    # %% Draw and run
    rng = np.random.default_rng(SEED)
    values = {db: mc.evaluate_parameters(params[db], mc.blanket_parameter_draws(params[db], N_DRAWS, rng), N_DRAWS)
              for db in dbs}
    dp = mc.foreground_datapackage(dbs, values, N_DRAWS, rng=rng)
    # the recipe of each draw (raw_biopol: binder, fillers, glycerol ...), so step 3c can give the same draw its stored carbon
    recipe_rows = [pd.DataFrame({"draw": range(N_DRAWS), "case_id": case, "parameter": p,
                                 "value": np.broadcast_to(values[db][0][p], (N_DRAWS,))})
                   for case, db in zip(cases, dbs) if sc.has_recipe(case) for p in sc.recipe_parameters(case)]
    if recipe_rows:
        pd.concat(recipe_rows).to_csv(s.UNCERTAINTY_FOLDER / f"3b_recipe_draws_{scenario}.csv", index=False)
    start = time.time()
    print(f"{scenario}: {N_DRAWS} paired draws of {len(cases)} cases ...", flush=True)
    draws, draws_d, names = mc.run(cases, scenario, dp, N_DRAWS, use_distributions=True, seed=SEED, split_D=True)
    print(f"{scenario}: done in {(time.time() - start) / 60:.1f} min")

    idx = pd.MultiIndex.from_product([range(N_DRAWS), cases, names], names=["draw", "case_id", "impact_category"])
    table = pd.DataFrame({"value": draws.ravel(), "value_D": draws_d.ravel()}, index=idx).reset_index()
    out = s.UNCERTAINTY_FOLDER / f"3b_unit_impact_draws_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"Saved {out}")

    # %% Look at the result: climate change per kg (A–C + D, as component 1's total), median and 95 % interval
    cc_rows = table[table.impact_category == "climate change"]
    cc = (cc_rows.value + cc_rows.value_D).groupby(cc_rows.case_id)
    summary = pd.DataFrame({"deterministic": reference.loc[cases, "climate change"], "median": cc.median(),
                            "lower_95": cc.quantile(0.025), "upper_95": cc.quantile(0.975)})
    print(summary.round(3).to_string())
