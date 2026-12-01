"""
Diagnostic (not part of the pipeline): which individual ecoinvent exchanges make a Monte Carlo result jump?

For one background dataset (default: market for aluminium, wrought alloy | GLO), climate change:
  1. Deterministic LCA: supply x of every activity, and h = the impact of one more unit of every product.
  2. n Monte Carlo draws (Brightway samples all of ecoinvent). For every technosphere matrix entry, its effect on the
     score in a draw is estimated to first order as  −h[product] × (sampled − deterministic value) × x[activity].
     Entries are ranked by their average absolute effect; the table shows each entry's deterministic value, the
     spread of its sampled values, sign flips, and the distribution stored in the database.
  3. Check: the same draws again with the top 5 / 10 / 20 entries held at their deterministic value. If the spread
     collapses, those few exchanges are the problem.

Usage (from 03_model):
  python 3_uncertainty_analysis/diagnose_exchanges.py [n_draws] ["activity name" "location"]
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import scipy.sparse.linalg as spla
import bw2data as bd
import bw2calc as bc
import bw_processing as bwp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import monte_carlo as mc

n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
name = sys.argv[2] if len(sys.argv) > 2 else "market for aluminium, wrought alloy"
location = sys.argv[3] if len(sys.argv) > 3 else "GLO"
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 60)
bd.projects.set_current(s.BRIGHTWAY_PROJECT)
methods, names = mc.impact_methods()
method = methods[names.index(s.HEADLINE_CATEGORY)]
act = next(a for a in bd.Database(s.SCENARIOS["today"]) if a["name"] == name and a["location"] == location)
print(f"{act['name']} | {act['location']}, {s.HEADLINE_CATEGORY}, {n} draws")

# %% 1. deterministic
det = bc.LCA({act: 1}, method)
det.lci()
det.lcia()
A0 = det.technosphere_matrix.tocsr()
x = det.supply_array
cB = np.asarray(det.characterization_matrix.diagonal() @ det.biosphere_matrix).ravel()
h = spla.spsolve(A0.T.tocsc(), cB)                     # impact of one more unit of each product
print(f"deterministic score: {det.score:.4g}")

# %% 2. sampled draws, first-order effect of every matrix entry
fu, objs, _ = bd.prepare_lca_inputs({act: 1}, method=method)
lca = bc.LCA(fu, data_objs=objs, use_distributions=True, seed_override=1)
lca.lci()
lca.lcia()
assert dict(lca.dicts.activity) == dict(det.dicts.activity), "matrix indices differ between the two LCAs"
coo = A0.tocoo()
rows, cols, a0 = coo.row, coo.col, coo.data
effect = np.zeros(len(a0))
samples = np.zeros((n, len(a0)))
scores = []
for i in range(n):
    if i:
        next(lca)
    scores.append(lca.score)
    Ai = lca.technosphere_matrix.tocsr()
    ai = np.asarray(Ai[rows, cols]).ravel()
    samples[i] = ai
    effect += np.abs(-h[rows] * (ai - a0) * x[cols])
effect /= n
scores = np.array(scores)
print(f"all of ecoinvent sampled: p2.5 {np.quantile(scores, .025):.4g}, median {np.median(scores):.4g}, "
      f"p97.5 {np.quantile(scores, .975):.4g}")

prod_ids = {v: k for k, v in lca.dicts.product.items()}
act_ids = {v: k for k, v in lca.dicts.activity.items()}
top = [k for k in np.argsort(effect)[::-1][:20] if effect[k] > 0]
table = []
for k in top:
    inp, out = bd.get_activity(prod_ids[rows[k]]), bd.get_activity(act_ids[cols[k]])
    stored = [e for e in out.exchanges() if e.input.id == inp.id]
    e = stored[0] if stored else {}
    table.append({
        "input": f"{inp['name']} | {inp['location']}"[:60],
        "used by": f"{out['name']} | {out['location']}"[:60],
        "diagonal": rows[k] == cols[k] and inp.id == out.id,
        "matrix value": a0[k],
        "sampled p2.5": np.quantile(samples[:, k], .025), "sampled p97.5": np.quantile(samples[:, k], .975),
        "sign flips": int(np.sum(np.sign(samples[:, k]) != np.sign(a0[k]))),
        "avg effect on score": effect[k],
        "uncertainty type": e.get("uncertainty type"), "loc": e.get("loc"), "scale": e.get("scale"),
        "min": e.get("minimum"), "max": e.get("maximum"), "exchanges stored": len(stored)})
table = pd.DataFrame(table)
print("\nmatrix entries with the largest average effect on the score:")
print(table.round(4).to_string(index=False))

# %% 3. hold the top entries fixed and sample again (same seed, same draws otherwise)
for k_fixed in (5, 10, 20):
    idx = top[:k_fixed]
    if not idx:
        break
    indices = np.array([(prod_ids[rows[k]], act_ids[cols[k]]) for k in idx], dtype=bwp.INDICES_DTYPE)
    dp = bwp.create_datapackage(sum_inter_duplicates=False)
    dp.add_persistent_vector(matrix="technosphere_matrix", name="held fixed", indices_array=indices,
                             data_array=a0[idx], flip_array=np.zeros(len(idx), dtype=bool))
    l2 = bc.LCA(fu, data_objs=objs + [dp], use_distributions=True, seed_override=1)
    l2.lci()
    l2.lcia()
    sc = [l2.score]
    for i in range(n - 1):
        next(l2)
        sc.append(l2.score)
    sc = np.array(sc)
    print(f"top {k_fixed:>2} held fixed: p2.5 {np.quantile(sc, .025):.4g}, median {np.median(sc):.4g}, "
          f"p97.5 {np.quantile(sc, .975):.4g}")
