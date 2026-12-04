"""
Step 3c: from impacts per kg (step 3b) to impacts per function, with material properties and service life sampled too.

The result is the NET impact per functional unit (settings.RESULT_LABEL, as step 2b): modules A–C + module D + the
time-dependent credit for stored biogenic carbon (climate change only). Modules A–C alone are reported next to it.

Per draw:
  A–C per function      kg per function × life-cycle factor × A–C per kg
  D per function        kg per function × life-cycle factor × D per kg
  stored carbon         kg per function × Σ CO2 stored per kg × f(storage time)        (stored_carbon.py, step 2b's rules)
  net                   A–C + D (+ stored carbon for climate change)
  kg per function       first-principles sizing (function_sizing.py) with sampled properties:
                        RAW: value × triangular(low_factor, 1, high_factor); baselines: uniform between low and high
  life-cycle factor     1 + n × renewed share (service_life.py, the rules of step 2b). The technical life of the materials
                        that have one is triangular(low, typical, high) from materials.csv. A scaled-up RAW variant is
                        repaired, its repaired share triangular(5 %, 10 %, 25 %); everything else is replaced.
  impacts per kg        the draw of step 3b: modules A–C, and module D separately
  stored carbon         with the kg and technical life of the draw; for a RAW product with a recipe (raw_biopol) the
                        constituents follow the recipe of the same draw of step 3b (3b_recipe_draws_<scenario>.csv)
Compared per function (settings.analysed_pairs(): every function in which a RAW product passes the screens of step 2a):
the baselines and every RAW product (prototype and scaled-up) that pass. All draws are paired: the same background,
property, service-life and recipe draws.

Per function, case and impact category:
  value, value_lower_95, value_upper_95                       the net: deterministic value and 95 % interval of the draws
  value_A_to_C, value_A_to_C_lower_95, value_A_to_C_upper_95  modules A–C alone
  value_D, value_stored_carbon                                 the deterministic parts of the net (stored carbon: climate
                                                               change only, else 0)
For each RAW variant also:
  best_baseline               the baseline with the lowest deterministic net
  share_beats_best_baseline   share of the draws in which the RAW variant's net is lower than that baseline's (paired)

Check: the deterministic values (kg of step 2a × life-cycle factor × unit impacts of component 1, + stored carbon) must
equal the net and A–C tables of step 2b; the script stops if they don't.

Writes 01_data/02_processed/uncertainty_analysis/3c_function_draws_<scenario>.csv   (headline category, draw by draw:
                                                                                     net and A–C)
       04_results/tables/uncertainty_<scenario>.csv
Usage: python 3c_function_uncertainty.py [scenario ...]     (default: settings.ANALYSIS_SCENARIOS)
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs
import service_life as sl
import stored_carbon as sc

SEED = 43
SCENARIOS = sys.argv[1:] or s.ANALYSIS_SCENARIOS

functions, materials = fs.load_tables()
base_props = fs.material_properties(materials)
lives = sl.technical_lives(materials)
kg_table = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv")
material_of = materials.groupby("material_id").first()
material_of["case_id"] = material_of.lci_file.str.replace(".xlsx", "", regex=False)
material_by_case = dict(zip(material_of.case_id, material_of.index))


def property_draws(material_id, n, rng):
    """{property: n draws} for one material (screening fields stay fixed)."""
    rows = materials[materials.material_id == material_id]
    out = dict(base_props[material_id])
    for r in rows.itertuples():
        if pd.isna(r.low):
            continue
        if r.group == "raw":
            lo, hi = r.low_factor, r.high_factor
            out[r.property] = r.low * (rng.triangular(lo, 1, hi, n) if lo < hi else np.ones(n))
        else:
            out[r.property] = rng.uniform(r.low, r.high, n) if r.low < r.high else np.full(n, r.low)
    return out


def unit_parts(scenario):
    """Deterministic impacts per kg of component 1: (modules A–C, module D), each [case, category]."""
    u = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_by_module_{scenario}.csv")
    u = u[u.module != "in product"]
    is_d = u.module == s.MODULE_D
    ac = u[~is_d].groupby(["case_id", "impact_category"]).value.sum().unstack()
    d = u[is_d].groupby(["case_id", "impact_category"]).value.sum().unstack().reindex_like(ac).fillna(0.0)
    return ac, d


def step_2b(scenario, suffix):
    """Step 2b's totals table ('net' or 'A_to_C'), indexed by (function, case), with the units dropped from the
    column names."""
    t = pd.read_csv(s.FUNCTION_MAP_FOLDER / f"2b_function_impacts_total_{suffix}_{scenario}.csv")
    t.columns = [c.split(" [")[0] for c in t.columns]
    return t.set_index(["function_id", "case_id"])


def recipe_draws(scenario, n):
    """{case: {parameter: n draws}} of the RAW cases with a recipe, from step 3b; {} if step 3b did not write them."""
    path = s.UNCERTAINTY_FOLDER / f"3b_recipe_draws_{scenario}.csv"
    if not path.exists():
        print(f"{scenario}: no {path.name} (step 3b of an older version): the stored carbon of the recipe cases is "
              "calculated at their prototype composition")
        return {}
    out = {}
    for case, g in pd.read_csv(path).groupby("case_id"):
        out[case] = {p: gg.sort_values("draw").value.to_numpy() for p, gg in g.groupby("parameter")}
        if any(len(v) != n for v in out[case].values()):
            raise ValueError(f"{path.name}: {case} does not have {n} draws; run step 3b again")
    return out


def q(x, p):
    return np.quantile(x, p, axis=0)


s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
for scenario in SCENARIOS:
    unit = pd.read_csv(s.UNCERTAINTY_FOLDER / f"3b_unit_impact_draws_{scenario}.csv")
    n = unit.draw.nunique()
    cube_ac = unit.pivot_table(index=["case_id", "draw"], columns="impact_category", values="value")
    cube_d = unit.pivot_table(index=["case_id", "draw"], columns="impact_category", values="value_D")
    categories = list(cube_ac.columns)
    cc = categories.index(sc.CLIMATE)
    headline = categories.index(s.HEADLINE_CATEGORY)
    det_ac, det_d = unit_parts(scenario)
    ref_net, ref_ac = step_2b(scenario, "net"), step_2b(scenario, "A_to_C")
    recipe = recipe_draws(scenario, n)

    rng = np.random.default_rng(SEED)
    props = {m: property_draws(m, n, rng) for m in base_props}                   # shared by all functions (paired)
    life = {m: sl.technical_life_draws(lives, m, n, rng) for m in base_props}
    repair = sl.repair_share_draws(n, rng)

    draw_frames, summary, worst = [], [], 0.0
    pairs = s.analysed_pairs()
    for fid in dict.fromkeys(f for f, _ in pairs):                              # each function once, in order
        frows = functions[functions.function_id == fid]
        T = float(frows.required_service_life_yr.iloc[0])
        ok = kg_table[(kg_table.function_id == fid) & (kg_table.status == "ok")].set_index("case_id")
        raws = [v for c in (r for f, r in pairs if f == fid) for v in (c, c + s.SCALED_UP)]
        cases = [c for c in ok.index if c.startswith("baseline_")] + raws

        net_draws, rows = {}, []
        for case in cases:
            material = material_by_case[s.sheet_of(case)]
            up = s.scaled_up_product(case)            # neutral except for a scaled-up variant (settings.SCALED_UP)
            p_draw, p_det = props[material], base_props[material]
            if up["properties"]:                      # scaled-up properties: the same relative spread around the new value
                p_draw, p_det = dict(p_draw), dict(p_det)
                for k_, v_ in up["properties"].items():
                    p_draw[k_] = np.asarray(p_draw[k_], dtype=float) * (v_ / base_props[material][k_])
                    p_det[k_] = v_
            kg, _ = fs.kg_per_function(frows, p_draw)
            kg = np.broadcast_to(np.asarray(kg, dtype=float), (n,)) * up["material_use_factor"]
            t_draw = life[material] * up["service_life_factor"]
            factor = sl.life_cycle_factor(T, t_draw, case, repair)
            amount = (kg * factor)[:, None]                                         # renewed kg per function, per draw
            ac_draws = amount * cube_ac.loc[case, categories].to_numpy()
            net = ac_draws + amount * cube_d.loc[case, categories].to_numpy()
            # stored biogenic carbon: kg, technical life and (raw_biopol) recipe of the draw; climate change only
            net[:, cc] += sc.credit(kg, sc.constituents(case, recipe.get(case)), T, t_draw, case, repair)
            net_draws[case] = net

            kg_det = (float(ok.kg_per_fu[s.sheet_of(case)]) if not case.endswith(s.SCALED_UP)
                      else float(fs.kg_per_function(frows, p_det)[0]) * up["material_use_factor"])
            t_det = lives.get(material, (np.nan,) * 3)[1] * up["service_life_factor"]
            f_det = float(sl.life_cycle_factor(T, t_det, case))
            v_ac = kg_det * f_det * det_ac.loc[case, categories].to_numpy(float)
            v_d = kg_det * f_det * det_d.loc[case, categories].to_numpy(float)
            v_st = np.zeros(len(categories))
            v_st[cc] = float(sc.credit(kg_det, sc.constituents(case), T, t_det, case))
            v_net = v_ac + v_d + v_st
            for ref, mine in ((ref_net, v_net), (ref_ac, v_ac)):                    # check against step 2b
                r = ref.loc[(fid, case), categories].to_numpy(float)
                worst = max(worst, np.max(np.abs(mine - r) / np.maximum(np.abs(r), 1e-9 * np.abs(r).max())))

            group = "RAW" if case in raws else "baseline"
            variant = ("scaled-up" if case.endswith(s.SCALED_UP) else "prototype") if group == "RAW" else ""
            lo, hi = q(net, 0.025), q(net, 0.975)
            lo_ac, hi_ac = q(ac_draws, 0.025), q(ac_draws, 0.975)
            for k, cat in enumerate(categories):
                rows.append({"function_id": fid, "case_id": case, "group": group, "variant": variant,
                             "impact_category": cat, "kg_per_fu": kg_det, "life_cycle_factor": f_det,
                             "value": v_net[k], "value_lower_95": lo[k], "value_upper_95": hi[k],
                             "value_A_to_C": v_ac[k], "value_A_to_C_lower_95": lo_ac[k],
                             "value_A_to_C_upper_95": hi_ac[k], "value_D": v_d[k], "value_stored_carbon": v_st[k]})
            frame = pd.DataFrame({"function_id": fid, "case_id": case, "draw": range(n), "kg_per_fu": kg,
                                  "life_cycle_factor": factor, s.HEADLINE_CATEGORY: net[:, headline],
                                  f"{s.HEADLINE_CATEGORY} A–C": ac_draws[:, headline]})
            draw_frames.append(frame)

        # each RAW variant against the best baseline (lowest deterministic net), paired draw by draw
        rows = pd.DataFrame(rows)
        for k, cat in enumerate(categories):
            b = rows[(rows.impact_category == cat) & (rows.group == "baseline")]
            if b.empty:                                                      # no baseline passes this function
                continue
            best = b.loc[b.value.idxmin(), "case_id"]
            for case in raws:
                i = (rows.impact_category == cat) & (rows.case_id == case)
                rows.loc[i, "best_baseline"] = best
                rows.loc[i, "share_beats_best_baseline"] = np.mean(net_draws[case][:, k] < net_draws[best][:, k])
        summary.append(rows)

    print(f"{scenario}: deterministic values against step 2b (net and A–C), largest relative difference {worst:.1e}")
    if worst > 1e-6:
        raise ValueError("step 3c does not reproduce step 2b; stopping")
    pd.concat(draw_frames).to_csv(s.UNCERTAINTY_FOLDER / f"3c_function_draws_{scenario}.csv", index=False)
    table = pd.concat(summary, ignore_index=True)
    out = s.TABLES_FOLDER / f"uncertainty_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"{scenario}: {table.function_id.nunique()} functions, {n} draws. Saved {out}")

    # %% Look at the result: the headline category, net (and A–C for comparison)
    h = table[table.impact_category == s.HEADLINE_CATEGORY]
    print(h[["function_id", "case_id", "kg_per_fu", "life_cycle_factor", "value", "value_lower_95", "value_upper_95",
             "value_A_to_C", "share_beats_best_baseline"]].round(3).to_string(index=False))
