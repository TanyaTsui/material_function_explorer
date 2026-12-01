"""
Diagnostic (not part of the pipeline): where does the spread of a case's Monte Carlo result come from?

  A. background only: ecoinvent sampled (Brightway's distributions), foreground fixed at its deterministic values.
     For every input the case takes from ecoinvent: the spread of (amount used per kg of product × impact of one
     unit of that input), so the dataset that blows up can be named.
  B. foreground only: pedigree factors and ±20 % parameters, ecoinvent fixed.

Usage (from 03_model):  python 3_uncertainty_analysis/diagnose_spread.py baseline_aluminium_extrusion [n_draws]
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import bw2data as bd
import bw2calc as bc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import monte_carlo as mc
import fixed_background as fb

case = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 50
category = s.HEADLINE_CATEGORY
pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 70)
bd.projects.set_current(s.BRIGHTWAY_PROJECT)
methods, names = mc.impact_methods()
method = methods[names.index(category)]

fg = fb.Foreground(case)
values, ae = mc.evaluate_parameters(fg.params, {}, 1)
# deterministic background demand per kg of product (B x)
k = len(fg.acts)
A, B = np.zeros((k, k)), np.zeros((len(fg.background), k))
bpos = {b: j for j, b in enumerate(fg.background)}
for kind, inp, out, formula, amount in fg.exchanges:
    v = float(ae.eval(formula)) if formula else amount
    if kind == "production":
        A[out, out] += v
    elif kind == "internal":
        A[fg.pos[inp], out] -= v
    else:
        B[bpos[inp], out] += v
d = np.zeros(k)
d[fg.demand] = 1
demand = B @ np.linalg.solve(A, d)                      # amount of each background input per kg of product

# A. background only
lca = bc.LCA({bd.get_activity(i): 1 for i in fg.background}, method, use_distributions=True, seed_override=1)
lca.lci()
lca.lcia()
contrib = np.zeros((n, len(fg.background)))
for i in range(n):
    if i:
        next(lca)
    lca.decompose_technosphere()
    cb = lca.characterization_matrix.diagonal() @ lca.biosphere_matrix
    for j, b in enumerate(fg.background):
        lca.build_demand_array({b: 1})
        contrib[i, j] = demand[j] * (cb @ lca.solve_linear_system())
det = bc.LCA({bd.get_activity(fg.background[0]): 1}, method)
det.lci(factorize=True)
det.lcia()
cb0 = det.characterization_matrix.diagonal() @ det.biosphere_matrix
rows = []
for j, b in enumerate(fg.background):
    det.build_demand_array({b: 1})
    a = bd.get_activity(b)
    c = contrib[:, j]
    rows.append({"input": f"{a['name']} | {a['location']}", "amount per kg": demand[j],
                 "deterministic": demand[j] * (cb0 @ det.solve_linear_system()),
                 "p2.5": np.quantile(c, 0.025), "median": np.median(c), "p97.5": np.quantile(c, 0.975),
                 "width": np.quantile(c, 0.975) - np.quantile(c, 0.025)})
t = pd.DataFrame(rows).sort_values("width", ascending=False)
total = contrib.sum(axis=1)
print(f"\n{case}, {category}, {n} draws")
print(f"A. background only: total p2.5 {np.quantile(total, .025):.3g}, median {np.median(total):.3g}, "
      f"p97.5 {np.quantile(total, .975):.3g}  (deterministic {t.deterministic.sum():.3g})")
print("   inputs with the widest spread:")
print(t.head(8).round(4).to_string(index=False))

# B. foreground only
rng = np.random.default_rng(2)
params = mc.database_parameters(case)
vals = {case: mc.evaluate_parameters(params, mc.blanket_parameter_draws(params, n, rng), n)}
dp = mc.foreground_datapackage([case], vals, n, rng=rng)
out, nm = mc.run([case], "today", dp, n, use_distributions=False, progress=0)
fgt = out[:, 0, nm.index(category)]
print(f"\nB. foreground only (pedigree + parameters): p2.5 {np.quantile(fgt, .025):.3g}, median {np.median(fgt):.3g}, "
      f"p97.5 {np.quantile(fgt, .975):.3g}")
