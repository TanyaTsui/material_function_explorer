"""
Step 3b: paired Monte Carlo of the impacts per kg of every case (data-quality uncertainty).

Sampled together in every draw:
  - the ecoinvent background (Brightway's own distributions);
  - every foreground exchange to the background: a lognormal pedigree factor from its TeR / GeR / TiR scores
    (RAW exchanges without scores: the dummy default 2 / 2 / 2);
  - every LCI parameter: ±20 % triangular (shares rescaled to their sum).
Fixed: the CFF constants and the grid choice. The material properties (kg per function) are sampled in step 3c.

First a check: with nothing sampled, the same calculation must give the unit impacts of component 1.

Writes 01_data/02_processed/uncertainty_analysis/3b_unit_impact_draws_<scenario>.csv
       long table: draw, case_id, impact_category, value (per kg)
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

N_DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 200   # test run: 200; more for the paper
SEED = 42
SCENARIOS = ["today"]  # test run; add "2050"

bd.projects.set_current(s.BRIGHTWAY_PROJECT)
cases = sorted(pd.read_csv(s.PROCESSED_DATA / "unit_impacts_total_today.csv").case_id)
s.UNCERTAINTY_FOLDER.mkdir(parents=True, exist_ok=True)

for scenario in SCENARIOS:
    dbs = [s.foreground_database(c, scenario) for c in cases]
    params = {db: mc.database_parameters(db) for db in dbs}

    # %% Check: nothing sampled -> the unit impacts of component 1
    fixed = {db: mc.evaluate_parameters(params[db], {}, 1) for db in dbs}
    check, names = mc.run(cases, scenario, mc.foreground_datapackage(dbs, fixed, 1), 1, use_distributions=False,
                          progress=0)
    reference = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_total_{scenario}.csv").set_index("case_id")
    reference.columns = [c.split(" [")[0] for c in reference.columns]
    ref = reference.loc[cases, names].to_numpy()
    worst = np.max(np.abs(check[0] - ref) / np.maximum(np.abs(ref).max(axis=0), 1e-30))
    print(f"{scenario}: check against component 1, largest difference {worst:.1e} (relative to the largest case)")
    if worst > 1e-4:
        raise ValueError("the Monte Carlo set-up does not reproduce component 1; stopping")

    # %% Draw and run
    rng = np.random.default_rng(SEED)
    values = {db: mc.evaluate_parameters(params[db], mc.blanket_parameter_draws(params[db], N_DRAWS, rng), N_DRAWS)
              for db in dbs}
    dp = mc.foreground_datapackage(dbs, values, N_DRAWS, rng=rng)
    start = time.time()
    print(f"{scenario}: {N_DRAWS} paired draws of {len(cases)} cases ...")
    draws, names = mc.run(cases, scenario, dp, N_DRAWS, use_distributions=True, seed=SEED)
    print(f"{scenario}: done in {(time.time() - start) / 60:.1f} min")

    idx = pd.MultiIndex.from_product([range(N_DRAWS), cases, names], names=["draw", "case_id", "impact_category"])
    table = pd.DataFrame({"value": draws.ravel()}, index=idx).reset_index()
    out = s.UNCERTAINTY_FOLDER / f"3b_unit_impact_draws_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"Saved {out}")

    # %% Look at the result: climate change per kg, median and 95 % interval
    cc = table[table.impact_category == "climate change"].groupby("case_id").value
    summary = pd.DataFrame({"deterministic": reference.loc[cases, "climate change"], "median": cc.median(),
                            "lower_95": cc.quantile(0.025), "upper_95": cc.quantile(0.975)})
    print(summary.round(3).to_string())
