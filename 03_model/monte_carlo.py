"""
Shared by components 3 (uncertainty) and 4 (sensitivity): draw values for the Database parameters of the foreground
databases, turn them into Brightway arrays, and run one paired Monte Carlo with every case in the same LCA.

How it works
  1. Every foreground exchange (all exchanges of the case databases except the production exchanges) goes into one
     array, one column per draw. Its value in a draw is its formula evaluated with that draw's parameters (or its
     fixed amount), times a pedigree factor if pedigree uncertainty is switched on.
  2. These arrays replace the values in the databases; Brightway samples the background (ecoinvent) itself when
     use_distributions=True, with the broken distributions found in step 3a replaced (background_corrections). Every case is in the same LCA, so all cases share the same background draw (paired).
  3. Per draw and case: impact per kg = cumulative impact at the end of C3–C4 + module D (the same sum as the
     unit_impacts_total table of component 1). With split_D=True, the two parts are returned separately.
"""
import numpy as np
import pandas as pd
import bw2data as bd
import bw2calc as bc
import bw_processing as bwp
from asteval import Interpreter
from bw2data.parameters import DatabaseParameter

import settings as s

# Pedigree matrix (Weidema et al. 2013, ecoinvent v3): variance of ln(amount) added by each score 1–5.
# The LCI sheets score TeR (technological), GeR (geographical) and TiR (time-related) representativeness.
PEDIGREE_VARIANCE = {
    "TeR": [0, 0.0006, 0.008, 0.04, 0.12],      # further technological correlation
    "GeR": [0, 0.000025, 0.0001, 0.0006, 0.002],  # geographical correlation
    "TiR": [0, 0.0002, 0.002, 0.008, 0.04],     # temporal correlation
}
BASIC_VARIANCE = 0.0006           # basic uncertainty, the same for every exchange (simplification)
DEFAULT_SCORES = {"TeR": 2, "GeR": 2, "TiR": 2}   # dummy: exchanges without scores (the RAW sheets so far)
PARAMETER_RANGE = 0.20            # blanket ±20 % triangular on every LCI parameter (a stated limitation)
NOT_SAMPLED = {"grid"}            # categorical: the electricity grid is a scenario choice, not a data-quality range
SHEET_DISTRIBUTIONS = {4, 7}      # parameters drawn from their own range in the LCI sheet instead of the blanket ±20 %:
                                  # 7 = discrete uniform (recipe choices of raw_biopol: binder_id, filler_a_id, filler_b_id),
                                  # 4 = uniform (filler_a_share). Values from minimum to maximum (7: maximum excluded).


def pedigree_sigma(exchange):
    """Standard deviation of ln(amount) for one exchange, from its TeR / GeR / TiR scores."""
    var = BASIC_VARIANCE
    for k, table in PEDIGREE_VARIANCE.items():
        score = exchange.get(k)
        score = DEFAULT_SCORES[k] if score is None or pd.isna(score) else float(score)
        var += np.interp(score, [1, 2, 3, 4, 5], table)
    return np.sqrt(var)


def database_parameters(db_name):
    return list(DatabaseParameter.select().where(DatabaseParameter.database == db_name))


def evaluate_parameters(params, draws, n):
    """All parameter values of one database for n draws: 'draws' holds arrays for some independent parameters,
    the other independent parameters keep their amount, and parameters with a formula are evaluated."""
    ae = Interpreter()
    values = {}
    for p in params:
        if not p.formula:
            values[p.name] = np.asarray(draws.get(p.name, np.full(n, float(p.amount))), dtype=float)
    ae.symtable.update(values)
    pending = [p for p in params if p.formula]
    while pending:
        left = []
        for p in pending:
            v = ae.eval(p.formula, show_errors=False)
            if ae.error:
                ae.error = []
                left.append(p)
            else:
                ae.symtable[p.name] = values[p.name] = np.broadcast_to(v, (n,)).astype(float)
        if len(left) == len(pending):
            raise ValueError(f"cannot evaluate parameters {[p.name for p in left]}")
        pending = left
    return values, ae


def blanket_parameter_draws(params, n, rng):
    """±20 % triangular draws for the independent parameters (no formula), except the CFF constants and the grid.
    Parameters whose sheet gives uncertainty type 7 or 4 (the recipe choices) are drawn from that range instead,
    so every draw is a valid recipe: one binder, one or two fillers.
    Shares that must add up (end-of-life shares, recipe shares with the same unit) are rescaled to their original sum;
    percentages that are yields stay ≤ 100."""
    draws = {}
    for p in params:
        if p.formula or p.name in NOT_SAMPLED or p.name.startswith("cff_"):
            continue
        kind = p.data.get("uncertainty type", p.data.get("uncertainty_type"))
        if kind is not None and not pd.isna(kind) and int(kind) in SHEET_DISTRIBUTIONS:
            lo, hi = float(p.data["minimum"]), float(p.data["maximum"])
            draws[p.name] = (rng.integers(int(lo), int(hi), n).astype(float) if int(kind) == 7
                             else rng.uniform(lo, hi, n))
            continue
        a = float(p.amount)
        draws[p.name] = rng.triangular((1 - PARAMETER_RANGE) * a, a, (1 + PARAMETER_RANGE) * a, n) if a else np.zeros(n)
        if p.name.endswith("yield_pct"):
            draws[p.name] = np.minimum(draws[p.name], 100)
    groups = {}
    for p in params:
        if p.name in draws and p.name.startswith("eol_pct_"):
            groups.setdefault("eol", []).append(p)
        elif p.name in draws and str(p.data.get("unit", "")).startswith("% of") and p.name.endswith("_pct"):
            groups.setdefault(p.data["unit"], []).append(p)
    for members in groups.values():
        total = sum(float(p.amount) for p in members)
        drawn = sum(draws[p.name] for p in members)
        for p in members:
            draws[p.name] = draws[p.name] * np.divide(total, drawn, out=np.ones(n), where=drawn > 0)
    return draws


def foreground_datapackage(db_names, values_per_db, n, rng=None):
    """One datapackage with every foreground exchange as an array (n columns). values_per_db: {db: (values, ae)} as
    returned by evaluate_parameters. With rng, exchanges to the background get a lognormal pedigree factor; links
    between modules of the same case, CFF exchanges and the grid switch do not."""
    rows, data, flip = [], [], []
    for db in db_names:
        _, ae = values_per_db[db]
        for act in bd.Database(db):
            pedigree_ok = not act["code"].startswith("cff_") and act.get("module") != "electricity (grid choice)"
            for e in act.exchanges():
                if e["type"] == "production":
                    continue
                if e.get("formula"):
                    v = np.broadcast_to(ae.eval(e["formula"]), (n,)).astype(float)
                else:
                    v = np.full(n, float(e["amount"]))
                if rng is not None and pedigree_ok and e.input["database"] != db:
                    v = v * rng.lognormal(0, pedigree_sigma(e), n)
                rows.append((e.input.id, act.id))
                data.append(v)
                flip.append(e["type"] == "technosphere")
    dp = bwp.create_datapackage(sequential=True)
    dp.add_persistent_array(matrix="technosphere_matrix", name="foreground",
                            indices_array=np.array(rows, dtype=bwp.INDICES_DTYPE),
                            data_array=np.vstack(data), flip_array=np.array(flip))
    return dp


def impact_methods():
    methods = sorted(m for m in bd.methods if m[:2] == s.METHOD_FAMILY)
    return methods, [m[2] for m in methods]


def case_demands(case_ids, scenario):
    """{case: (end of C3–C4 activity, module D activity)}"""
    out = {}
    for case in case_ids:
        db = bd.Database(s.foreground_database(case, scenario))
        acts = [a for a in db if a.get("module") in s.MODULES]
        used = {e.input.id for a in acts for e in a.technosphere()}
        end = [a for a in acts if a["module"] == s.MODULES[-1] and a.id not in used]
        if len(end) != 1:
            raise ValueError(f"{case}: expected one activity ending {s.MODULES[-1]}, found {len(end)}")
        out[case] = (end[0], db.get(code="cff_module_d"))
    return out


def run(case_ids, scenario, dp, n, use_distributions, seed=None, progress=50, split_D=False):
    """Paired Monte Carlo. Returns an array [draw, case, impact category] of impacts per kg, and the category names.
    With split_D=True: two arrays, modules A–C and module D, and the names.
    seed=None keeps the array columns in order (draw i = column i); a seed makes Brightway pick columns at random."""
    methods, names = impact_methods()
    demands = case_demands(case_ids, scenario)
    fu = {a: 1 for pair in demands.values() for a in pair}
    fu_ids, objs, _ = bd.prepare_lca_inputs(fu, method=methods[0])
    if use_distributions:
        fix = background_corrections(scenario)
        objs = objs + ([fix] if fix is not None else [])
    lca = bc.LCA(fu_ids, data_objs=objs + [dp], use_distributions=use_distributions, use_arrays=True,
                 **({"seed_override": seed} if seed is not None else {}))
    lca.lci()
    out = np.zeros((2, n, len(case_ids), len(methods)))       # [A–C or D, draw, case, category]
    for i in range(n):
        if i:
            next(lca)
        lca.decompose_technosphere()
        cb = []
        for m in methods:
            lca.switch_method(m)
            cb.append(lca.characterization_matrix.diagonal() @ lca.biosphere_matrix)
        cb = np.vstack(cb)
        for j, case in enumerate(case_ids):
            for part, act in enumerate(demands[case]):            # (end of C3–C4, module D)
                lca.build_demand_array({act.id: 1})
                out[part, i, j] = cb @ lca.solve_linear_system()
        if progress and (i + 1) % progress == 0:
            print(f"  {i + 1} of {n} draws done", flush=True)
    if split_D:
        return out[0], out[1], names
    return out[0] + out[1], names


def background_corrections(scenario):
    """A datapackage that replaces the distributions flagged by step 3a in the background database of a scenario:
      normal_wide     (ecoinvent: a lognormal σ stored on a normal distribution) -> lognormal, σ = the stored scale,
                      centred on the amount
      lognormal_off   (premise: amount rescaled, distribution left behind)       -> re-centred on the new amount
      range_excludes  (premise: uniform/triangular range no longer contains the amount) -> held at the amount
    Other exchanges between the same two nodes are copied unchanged, so the replacement is complete.
    Returns None if nothing is flagged for this scenario."""
    flagged = pd.read_csv(s.UNCERTAINTY_FOLDER / "3a_broken_distributions.csv")
    flagged = flagged[flagged.database == s.SCENARIOS[scenario]]
    if flagged.empty:
        return None
    flag_of = {(r.input_id, r.output_id): r.flag for r in flagged.itertuples()}
    by_matrix = {"technosphere_matrix": ([], [], [], []), "biosphere_matrix": ([], [], [], [])}
    for out_id in flagged.output_id.unique():
        for e in bd.get_activity(int(out_id)).exchanges():
            key = (e.input.id, out_id)
            if key not in flag_of:
                continue
            amount = float(e["amount"])
            dist = (e.get("uncertainty type", 0), e.get("loc", np.nan), e.get("scale", np.nan), e.get("shape", np.nan),
                    e.get("minimum", np.nan), e.get("maximum", np.nan), amount < 0)
            flag = flag_of[key]
            if amount == 0:
                dist = (0, 0.0, np.nan, np.nan, np.nan, np.nan, False)
            elif flag == "normal_wide" and dist[0] == 3:
                dist = (2, np.log(abs(amount)), float(e["scale"]), np.nan, np.nan, np.nan, amount < 0)
            elif flag == "lognormal_off" and dist[0] == 2:
                dist = (2, np.log(abs(amount)), float(e["scale"]), np.nan, np.nan, np.nan, amount < 0)
            elif flag == "range_excludes":
                dist = (0, amount, np.nan, np.nan, np.nan, np.nan, False)
            matrix = "biosphere_matrix" if e["type"] == "biosphere" else "technosphere_matrix"
            idx, data, dists, flip = by_matrix[matrix]
            idx.append((e.input.id, out_id))
            data.append(amount)
            dists.append(tuple(np.nan if v is None else v for v in dist))
            flip.append(e["type"] == "technosphere")
    dp = bwp.create_datapackage(sum_inter_duplicates=False)
    for matrix, (idx, data, dists, flip) in by_matrix.items():
        if not idx:
            continue
        dp.add_persistent_vector(matrix=matrix, name=f"corrected distributions ({matrix})",
                                 indices_array=np.array(idx, dtype=bwp.INDICES_DTYPE), data_array=np.array(data),
                                 distributions_array=np.array(dists, dtype=bwp.UNCERTAINTY_DTYPE),
                                 flip_array=np.array(flip))
    return dp
