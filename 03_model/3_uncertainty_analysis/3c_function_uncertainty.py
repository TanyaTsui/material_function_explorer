"""
Step 3c: from impacts per kg (step 3b) to impacts per function, with material properties and service life sampled too.

Per draw:  impact per function = kg per function × life-cycle factor × impact per kg
  kg per function     first-principles sizing (function_sizing.py) with sampled properties:
                      RAW: value × triangular(low_factor, 1, high_factor); baselines: uniform between low and high
  life-cycle factor   1 + n × renewed share (service_life.py, the rules of step 2b). The technical life of the materials
                      that have one is triangular(low, typical, high) from materials.csv. A scaled-up RAW variant is
                      repaired, its repaired share triangular(5 %, 10 %, 25 %); everything else is replaced.
  impact per kg       the draw of step 3b: modules A–C, and module D separately
Compared per function (settings.analysed_pairs(): every function in which a RAW product passes the screens of step 2a):
the baselines and every RAW product (prototype and scaled-up) that pass. All draws are paired: the same background,
property and service-life draws.

Per function, case and impact category:
  value, value_lower_95, value_upper_95                          modules A–C (the headline, as in step 2b):
                                                                 deterministic value and 95 % interval of the draws
  value_incl_D, value_incl_D_lower_95, value_incl_D_upper_95     the same with module D
For each RAW variant also:
  best_baseline               the baseline with the lowest deterministic value (A–C)
  share_beats_best_baseline   share of the draws in which the RAW variant is lower than that baseline (paired)
The stored-carbon indicator of step 2b is not sampled.

Check: the deterministic values (kg of step 2a × life-cycle factor × unit impacts of component 1) must equal the tables
of step 2b; the script stops if they don't.

Writes 01_data/02_processed/uncertainty_analysis/3c_function_draws_<scenario>.csv   (headline category, A–C, draw by draw)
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
    """Step 2b's totals table, indexed by (function, case), with the units dropped from the column names."""
    t = pd.read_csv(s.FUNCTION_MAP_FOLDER / f"2b_function_impacts_total_{suffix}_{scenario}.csv")
    t.columns = [c.split(" [")[0] for c in t.columns]
    return t.set_index(["function_id", "case_id"])


def q(x, p):
    return np.quantile(x, p, axis=0)


s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
for scenario in SCENARIOS:
    unit = pd.read_csv(s.UNCERTAINTY_FOLDER / f"3b_unit_impact_draws_{scenario}.csv")
    n = unit.draw.nunique()
    cube_ac = unit.pivot_table(index=["case_id", "draw"], columns="impact_category", values="value")
    cube_d = unit.pivot_table(index=["case_id", "draw"], columns="impact_category", values="value_D")
    categories = list(cube_ac.columns)
    det_ac, det_d = unit_parts(scenario)
    ref_excl, ref_incl = step_2b(scenario, "excl_D"), step_2b(scenario, "incl_D")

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

        ac_draws, incl_draws, rows = {}, {}, []
        for case in cases:
            material = material_by_case[s.sheet_of(case)]
            kg, _ = fs.kg_per_function(frows, props[material])
            kg = np.broadcast_to(np.asarray(kg, dtype=float), (n,))
            factor = sl.life_cycle_factor(T, life[material], case, repair)
            amount = (kg * factor)[:, None]                                         # renewed kg per function, per draw
            ac_draws[case] = amount * cube_ac.loc[case, categories].to_numpy()
            incl_draws[case] = amount * (cube_ac.loc[case, categories].to_numpy() + cube_d.loc[case, categories].to_numpy())

            kg_det = float(ok.kg_per_fu[s.sheet_of(case)])
            t_det = lives.get(material, (np.nan,) * 3)[1]
            f_det = float(sl.life_cycle_factor(T, t_det, case))
            v_ac = kg_det * f_det * det_ac.loc[case, categories].to_numpy(float)
            v_incl = v_ac + kg_det * f_det * det_d.loc[case, categories].to_numpy(float)
            for ref, mine in ((ref_excl, v_ac), (ref_incl, v_incl)):                # check against step 2b
                r = ref.loc[(fid, case), categories].to_numpy(float)
                worst = max(worst, np.max(np.abs(mine - r) / np.maximum(np.abs(r), 1e-9 * np.abs(r).max())))

            group = "RAW" if case in raws else "baseline"
            variant = ("scaled-up" if case.endswith(s.SCALED_UP) else "prototype") if group == "RAW" else ""
            lo, hi = q(ac_draws[case], 0.025), q(ac_draws[case], 0.975)
            lo_d, hi_d = q(incl_draws[case], 0.025), q(incl_draws[case], 0.975)
            for k, cat in enumerate(categories):
                rows.append({"function_id": fid, "case_id": case, "group": group, "variant": variant,
                             "impact_category": cat, "kg_per_fu": kg_det, "life_cycle_factor": f_det,
                             "value": v_ac[k], "value_lower_95": lo[k], "value_upper_95": hi[k],
                             "value_incl_D": v_incl[k], "value_incl_D_lower_95": lo_d[k],
                             "value_incl_D_upper_95": hi_d[k]})
            frame = pd.DataFrame({s.HEADLINE_CATEGORY: ac_draws[case][:, categories.index(s.HEADLINE_CATEGORY)]})
            frame.insert(0, "life_cycle_factor", factor)
            frame.insert(0, "kg_per_fu", kg)
            frame.insert(0, "draw", range(n))
            frame.insert(0, "case_id", case)
            frame.insert(0, "function_id", fid)
            draw_frames.append(frame)

        # each RAW variant against the best baseline (lowest deterministic A–C value), paired draw by draw
        rows = pd.DataFrame(rows)
        for k, cat in enumerate(categories):
            b = rows[(rows.impact_category == cat) & (rows.group == "baseline")]
            if b.empty:                                                      # no baseline passes this function
                continue
            best = b.loc[b.value.idxmin(), "case_id"]
            for case in raws:
                i = (rows.impact_category == cat) & (rows.case_id == case)
                rows.loc[i, "best_baseline"] = best
                rows.loc[i, "share_beats_best_baseline"] = np.mean(ac_draws[case][:, k] < ac_draws[best][:, k])
        summary.append(rows)

    print(f"{scenario}: deterministic values against step 2b, largest relative difference {worst:.1e}")
    if worst > 1e-6:
        raise ValueError("step 3c does not reproduce step 2b; stopping")
    pd.concat(draw_frames).to_csv(s.UNCERTAINTY_FOLDER / f"3c_function_draws_{scenario}.csv", index=False)
    table = pd.concat(summary, ignore_index=True)
    out = s.TABLES_FOLDER / f"uncertainty_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"{scenario}: {table.function_id.nunique()} functions, {n} draws. Saved {out}")

    # %% Look at the result: the headline category (modules A–C)
    h = table[table.impact_category == s.HEADLINE_CATEGORY]
    print(h[["function_id", "case_id", "kg_per_fu", "life_cycle_factor", "value", "value_lower_95", "value_upper_95",
             "share_beats_best_baseline"]].round(3).to_string(index=False))
