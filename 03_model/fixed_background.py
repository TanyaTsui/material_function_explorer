"""
Fast exact recalculation of one case when only its foreground changes and the background stays fixed (component 4).

The impact per kg of a case = h · (B x), with
  x  the supply of each foreground activity: A x = d  (A: the foreground's own production and internal exchanges;
     d: one unit of the activity ending C3–C4 plus one unit of the module D activity);
  B  the amounts each foreground activity takes from the background (ecoinvent / premise);
  h  the cumulative impacts of one unit of each of those background inputs, calculated once with Brightway.
A and B depend on the parameters; h does not. So every draw is a small linear solve instead of a full LCA.
"""
import numpy as np
import bw2data as bd
import bw2calc as bc

import settings as s
import monte_carlo as mc


class Foreground:
    """The structure of one foreground database: activities, exchanges and their formulas."""

    def __init__(self, db_name):
        self.db = db_name
        self.acts = list(bd.Database(db_name))
        self.pos = {a.id: i for i, a in enumerate(self.acts)}
        self.exchanges = []          # (kind, input id, output position, formula or None, amount)
        self.background = []         # background input ids, in order of first use
        for a in self.acts:
            for e in a.exchanges():
                kind = "production" if e["type"] == "production" else (
                    "internal" if e.input.id in self.pos else "background")
                if kind == "background" and e.input.id not in self.background:
                    self.background.append(e.input.id)
                self.exchanges.append((kind, e.input.id, self.pos[a.id], e.get("formula"), float(e["amount"])))
        self.params = mc.database_parameters(db_name)
        ends = mc.case_demands([db_name.split("__")[0]], db_name.split("__")[1] if "__" in db_name else "today")
        self.demand = [self.pos[a.id] for a in ends[db_name.split("__")[0]]]     # [end of C3–C4, module D]

    def impacts_per_kg(self, draws, n, h, include_D=True):
        """[n, categories] impacts per kg for n draws of (some of) the database parameters: modules A–C, plus
        module D if include_D."""
        values, ae = mc.evaluate_parameters(self.params, draws, n)
        k, nb = len(self.acts), len(self.background)
        bpos = {b: j for j, b in enumerate(self.background)}
        A = np.zeros((n, k, k))
        B = np.zeros((n, nb, k))
        for kind, inp, out, formula, amount in self.exchanges:
            v = np.broadcast_to(ae.eval(formula), (n,)).astype(float) if formula else np.full(n, amount)
            if kind == "production":
                A[:, out, out] += v
            elif kind == "internal":
                A[:, self.pos[inp], out] -= v
            else:
                B[:, bpos[inp], out] += v
        d = np.zeros(k)
        d[self.demand if include_D else self.demand[:1]] = 1
        x = np.linalg.solve(A, np.broadcast_to(d, (n, k))[..., None])[..., 0]      # [n, k]
        background_demand = np.einsum("nbk,nk->nb", B, x)                          # [n, nb]
        return background_demand @ h[self.background_index]                       # [n, categories]


def background_unit_impacts(foregrounds):
    """Cumulative impacts of one unit of every background input of these foregrounds. Sets fg.background_index."""
    ids = sorted({b for fg in foregrounds for b in fg.background})
    methods, names = mc.impact_methods()
    lca = bc.LCA({bd.get_activity(i): 1 for i in ids}, methods[0])
    lca.lci(factorize=True)
    cb = []
    for m in methods:
        lca.switch_method(m)
        cb.append(lca.characterization_matrix.diagonal() @ lca.biosphere_matrix)
    cb = np.vstack(cb)
    h = np.zeros((len(ids), len(methods)))
    for j, i in enumerate(ids):
        lca.build_demand_array({i: 1})
        h[j] = cb @ lca.solve_linear_system()
    row = {i: j for j, i in enumerate(ids)}
    for fg in foregrounds:
        fg.background_index = [row[b] for b in fg.background]
    return h, names
