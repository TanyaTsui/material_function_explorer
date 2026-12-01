"""
Diagnostic (not part of the pipeline): does the Monte Carlo blow-up come from emissions (biosphere matrix) or from
characterisation factors? (diagnose_exchanges.py showed it is not the technosphere.)

For one background dataset, climate change, n draws:
  1. Are the characterisation factors sampled? (spread of the characterisation matrix over the draws)
  2. For every biosphere matrix entry (emission e of activity j): its effect on the score in a draw is
     CF[e] × (sampled − deterministic amount) × x[j]  (exact, the score is linear in each emission).
     The 20 entries with the largest average effect, with their stored distribution.
  3. Check: the same draws with those 5 / 20 entries held at their deterministic amount.

Usage (from 03_model):
  python 3_uncertainty_analysis/diagnose_biosphere.py [n_draws] ["activity name" "location"]
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import bw2data as bd
import bw2calc as bc
import bw_processing as bwp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import monte_carlo as mc

n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
name = sys.argv[2] if len(sys.argv) > 2 else "market for aluminium hydroxide"
location = sys.argv[3] if len(sys.argv) > 3 else "GLO"
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 55)
bd.projects.set_current(s.BRIGHTWAY_PROJECT)
methods, names = mc.impact_methods()
method = methods[names.index(s.HEADLINE_CATEGORY)]
act = next(a for a in bd.Database(s.SCENARIOS["today"]) if a["name"] == name and a["location"] == location)
print(f"{act['name']} | {act['location']}, {s.HEADLINE_CATEGORY}, {n} draws")

det = bc.LCA({act: 1}, method)
det.lci()
det.lcia()
x = det.supply_array
cf0 = np.asarray(det.characterization_matrix.diagonal()).ravel()
B0 = det.biosphere_matrix.tocoo()
rows, cols, b0 = B0.row, B0.col, B0.data
print(f"deterministic score: {det.score:.4g}")

fu, objs, _ = bd.prepare_lca_inputs({act: 1}, method=method)
lca = bc.LCA(fu, data_objs=objs, use_distributions=True, seed_override=1)
lca.lci()
lca.lcia()
effect = np.zeros(len(b0))
samples = np.zeros((n, len(b0)))
cf_spread, scores = [], []
for i in range(n):
    if i:
        next(lca)
    scores.append(lca.score)
    cf = np.asarray(lca.characterization_matrix.diagonal()).ravel()
    cf_spread.append(np.max(np.abs(cf - cf0)))
    bi = np.asarray(lca.biosphere_matrix.tocsr()[rows, cols]).ravel()
    samples[i] = bi
    effect += np.abs(cf0[rows] * (bi - b0) * x[cols])
effect /= n
scores = np.array(scores)
print(f"all sampled: p2.5 {np.quantile(scores, .025):.4g}, median {np.median(scores):.4g}, "
      f"p97.5 {np.quantile(scores, .975):.4g}")
print(f"characterisation factors sampled? largest change of any factor over the draws: {max(cf_spread):.3g}")

flow_ids = {v: k for k, v in lca.dicts.biosphere.items()}
act_ids = {v: k for k, v in lca.dicts.activity.items()}
top = [k for k in np.argsort(effect)[::-1][:20] if effect[k] > 0]
table = []
for k in top:
    flow, out = bd.get_activity(flow_ids[rows[k]]), bd.get_activity(act_ids[cols[k]])
    stored = [e for e in out.biosphere() if e.input.id == flow.id]
    e = stored[0] if stored else {}
    table.append({
        "emission": f"{flow['name']} | {'/'.join(flow.get('categories', ()))}"[:55],
        "by activity": f"{out['name']} | {out['location']}"[:55],
        "CF": cf0[rows[k]], "amount": b0[k], "x (supply)": x[cols[k]],
        "sampled p2.5": np.quantile(samples[:, k], .025), "sampled p97.5": np.quantile(samples[:, k], .975),
        "sign flips": int(np.sum(np.sign(samples[:, k]) != np.sign(b0[k]))),
        "avg effect on score": effect[k],
        "uncertainty type": e.get("uncertainty type"), "loc": e.get("loc"), "scale": e.get("scale"),
        "min": e.get("minimum"), "max": e.get("maximum"), "exchanges stored": len(stored)})
print("\nemissions with the largest average effect on the score:")
print(pd.DataFrame(table).to_string(index=False, float_format=lambda v: f"{v:.4g}"))

for k_fixed in (5, 20):
    idx = top[:k_fixed]
    if not idx:
        break
    indices = np.array([(flow_ids[rows[k]], act_ids[cols[k]]) for k in idx], dtype=bwp.INDICES_DTYPE)
    dp = bwp.create_datapackage(sum_inter_duplicates=False)
    dp.add_persistent_vector(matrix="biosphere_matrix", name="held fixed", indices_array=indices,
                             data_array=b0[idx])
    l2 = bc.LCA(fu, data_objs=objs + [dp], use_distributions=True, seed_override=1)
    l2.lci()
    l2.lcia()
    sc = [l2.score]
    for i in range(n - 1):
        next(l2)
        sc.append(l2.score)
    sc = np.array(sc)
    print(f"top {k_fixed:>2} emissions held fixed: p2.5 {np.quantile(sc, .025):.4g}, median {np.median(sc):.4g}, "
          f"p97.5 {np.quantile(sc, .975):.4g}")

# %% 4. the same draws with the corrections of step 3a (if it has run)
if (s.UNCERTAINTY_FOLDER / "3a_broken_distributions.csv").exists():
    fix = mc.background_corrections("today")
    l3 = bc.LCA(fu, data_objs=objs + ([fix] if fix is not None else []), use_distributions=True, seed_override=1)
    l3.lci()
    l3.lcia()
    sc = [l3.score]
    for i in range(n - 1):
        next(l3)
        sc.append(l3.score)
    sc = np.array(sc)
    print(f"with the step 3a corrections: p2.5 {np.quantile(sc, .025):.4g}, median {np.median(sc):.4g}, "
          f"p97.5 {np.quantile(sc, .975):.4g}")
