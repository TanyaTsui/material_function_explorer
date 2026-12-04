"""
Step 4b: where can each RAW product end up among its baselines, and which lever group gets it there?

Only the intrinsic levers of sensitivity_ranges.csv vary; extrinsic data and the background stay fixed (deterministic).
Every lever (a set of rows with the same 'lever' name) gets one position u between 0 (prototype) and 1 (improved):
  linear       prototype + u × (improved − prototype)
  log          prototype × (improved / prototype)^u          (scale-up: equal steps per order of magnitude)
  categorical  the options from the prototype's to the improved one, u picks one with equal probability
  fixed        not varied
Settings, all with the same random numbers for the groups that are not secured (paired):
  prototype         every u = 0 (one point)
  all paths open    every u uniform on [0, 1]   (the reference distribution)
  <group> secured   u = 1 for that group's levers, the others as in 'all paths open'
  <lever> secured   only for the levers of group 'material performance' (one per material property): u = 1 for
                    that lever alone, the others as in 'all paths open'. So the material properties are reported one
                    by one as well as together; the other groups are reported as groups only.
  all secured       every u = 1 (one point)
Product-level levers: material_use_factor × kg; property_<property> = the value of that RAW property used in sizing (one
lever per property the product uses: density, stiffness, strengths, sound absorption, shape factors; settings.
PROPERTY_LEVERS); service_life_factor × the RAW technical life, which sets the replacements within the function's required
service life (service_life.py, the rules of step 2b). The lever space runs from the prototype, so the product is
replaced when it wears out (not repaired, as the scaled-up variant of steps 2b and 3c is).

Impacts are the NET of step 2b (settings.RESULT_LABEL): impact per function = kg × life-cycle factor × (A–C + D) per
kg, plus for climate change the time-dependent credit for the carbon stored in the product (stored_carbon.py), with
the kg, technical life and (raw_biopol) recipe of the draw, so the recipe and end-of-life levers move it too. The
baselines are placed by their net of step 2b.
Output per draw: the RAW impact per functional unit and its scaled interpolated rank among the baselines
(deterministic, from step 2b): 0 = the best baseline, 1 = the worst; between two neighbours linear; outside the
baselines the nearest gap continues (below 0: better than every baseline), so one far-off baseline cannot squash the
scale.

Usage: python 4b_run_sensitivity.py [draws] [scenario ...]      (default: 500 draws, settings.ANALYSIS_SCENARIOS)

One analysis per (function, RAW product) pair of settings.analysed_pairs(): every function the product passes.
For every impact category the measures of sensitivity_measures.py compare each '<group> secured', and each
'<material-property lever> secured', with 'all paths open' (column 'level': group or lever). The draws themselves are kept for the headline category only (for the figures of 4d); keeping them for all
categories and all pairs would take about 1 GB per scenario.

Writes 01_data/02_processed/sensitivity_analysis/4b_sensitivity_draws_<scenario>.csv     (headline category)
       01_data/02_processed/sensitivity_analysis/4b_sensitivity_measures_<scenario>.csv  (every category)
       01_data/02_processed/sensitivity_analysis/4b_baselines_<scenario>.csv  (each baseline's value and position)
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import bw2data as bd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs
import fixed_background as fb
import service_life as sl
import sensitivity_measures as sm
import stored_carbon as sc

N_DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else 500
SEED = 44
SCENARIOS = sys.argv[2:] or s.ANALYSIS_SCENARIOS
GROUPS = ["design", "material performance", "manufacturing", "circularity", "location"]
PROPERTY_PREFIX = "property_"                                             # property_<property>, real value (4 Dec 2026)


def lever_values(rows, u):
    """Values of one lever's parameters for positions u (array). {parameter: array}"""
    out = {}
    for r in rows.itertuples():
        p, i = float(r.prototype), float(r.improved)
        if r.scale == "linear":
            out[r.parameter] = p + u * (i - p)
        elif r.scale == "log":
            out[r.parameter] = p * (i / p) ** u
        elif r.scale == "categorical":
            options = [float(o) for o in str(r.options).split(";")]
            lo, hi = sorted((options.index(p), options.index(i)))
            between = options[lo:hi + 1] if options.index(p) <= options.index(i) else options[lo:hi + 1][::-1]
            out[r.parameter] = np.array(between)[np.minimum((u * len(between)).astype(int), len(between) - 1)]
        else:
            out[r.parameter] = np.full(np.shape(u), p)
    return out


def scaled_rank(values, baselines):
    """0 = best (lowest) baseline, 1 = worst; linear between neighbours: rank = k + (v - b_k) / (b_k+1 - b_k).
    Outside the baselines the nearest gap continues: below the best, (v - b_1) / (b_2 - b_1); above the worst,
    the gap between the worst two. Then scaled with (rank - 1) / (N - 1) (ranks counted from 1)."""
    b = np.sort(np.asarray(baselines, dtype=float))
    n = len(b)
    rank = np.interp(values, b, np.arange(n))
    rank = np.where(values < b[0], (values - b[0]) / (b[1] - b[0]), rank)
    rank = np.where(values > b[-1], (n - 1) + (values - b[-1]) / (b[-1] - b[-2]), rank)
    return rank / (n - 1)


bd.projects.set_current(s.BRIGHTWAY_PROJECT)
ranges = pd.read_csv(s.SENSITIVITY_RANGES)
functions, materials = fs.load_tables()
base_props = fs.material_properties(materials)
lives = sl.technical_lives(materials)
kg_table = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv")
s.SENSITIVITY_FOLDER.mkdir(parents=True, exist_ok=True)

for scenario in SCENARIOS:
    unit = pd.read_csv(s.PROCESSED_DATA / f"unit_impacts_total_{scenario}.csv").set_index("case_id")
    unit.columns = [c.split(" [")[0] for c in unit.columns]
    per_function = pd.read_csv(s.FUNCTION_MAP_FOLDER / f"2b_function_impacts_total_net_{scenario}.csv")
    per_function.columns = [c.split(" [")[0] for c in per_function.columns]
    per_function = per_function.set_index(["function_id", "case_id"])            # step 2b, the net
    pairs = s.analysed_pairs()
    foregrounds = {c: fb.Foreground(s.foreground_database(c, scenario)) for c in dict.fromkeys(c for _, c in pairs)}
    h, categories = fb.background_unit_impacts(list(foregrounds.values()))
    headline = categories.index(s.HEADLINE_CATEGORY)
    cats = categories                                   # per function: every category, as the net
    cc = categories.index(sc.CLIMATE)
    rows_out, baseline_rows, measure_rows, done_baselines = [], [], [], set()
    for fid, case in pairs:
        fg = foregrounds[case]
        frows = functions[functions.function_id == fid]
        T = float(frows.required_service_life_yr.iloc[0])
        ok = kg_table[(kg_table.function_id == fid) & (kg_table.status == "ok")].set_index("case_id")
        baselines = [c for c in ok.index if c.startswith("baseline_")]
        base_values = {c: per_function.loc[(fid, c), cats].to_numpy(float) for c in baselines}
        if len(baselines) < 2:
            print(f"{scenario} {fid} {case}: fewer than two baselines pass this function, so no scaled rank; skipped")
            continue
        for k, cat in enumerate(cats if fid not in done_baselines else []):         # baseline positions, for 4d
            vals = np.array([base_values[c][k] for c in baselines])
            for c, v in zip(baselines, vals):
                baseline_rows.append({"function_id": fid, "impact_category": cat, "case_id": c, "value": v,
                                      "scaled_rank": float(scaled_rank(np.array([v]), vals)[0])})
        done_baselines.add(fid)
        material = materials[materials.lci_file == f"{case}.xlsx"].material_id.iloc[0]

        r = ranges[(ranges.case == case) & (ranges.scale != "fixed")]
        levers = r.groupby("lever").group.first()
        rng = np.random.default_rng(SEED)
        U = rng.uniform(0, 1, (N_DRAWS, len(levers)))
        settings = {"prototype": np.zeros((1, len(levers))), "all paths open": U}
        for g in GROUPS:
            Ug = U.copy()
            Ug[:, (levers == g).to_numpy()] = 1
            settings[f"{g} secured"] = Ug
        property_levers = [lv for lv in levers.index if levers[lv] == s.PROPERTY_GROUP]
        for lv in property_levers:                                            # material properties one by one
            Ul = U.copy()
            Ul[:, levers.index.get_loc(lv)] = 1
            settings[f"{lv} secured"] = Ul
        settings["all secured"] = np.ones((1, len(levers)))

        ranks = {}                                                               # setting -> [n, categories]
        for name, Us in settings.items():
            n = len(Us)
            values = {}
            for j, lever in enumerate(levers.index):
                values.update(lever_values(r[r.lever == lever], Us[:, j]))
            lci_draws = {p: v for p, v in values.items() if p in {q.name for q in fg.params}}
            per_kg = fg.impacts_per_kg(lci_draws, n, h, include_D=True)           # [n, categories], A–C + D
            props = dict(base_props[material])
            for name_, v_ in values.items():
                if name_.startswith(PROPERTY_PREFIX) and name_[len(PROPERTY_PREFIX):] in props:
                    props[name_[len(PROPERTY_PREFIX):]] = v_
            for target, (source, factor) in s.LINKED_PROPERTIES.get(case, {}).items():    # e.g. knit layer mass
                if PROPERTY_PREFIX + source in values:
                    props[target] = np.asarray(values[PROPERTY_PREFIX + source], dtype=float) * factor
            kg, _ = fs.kg_per_function(frows, props)
            kg = np.broadcast_to(kg, (n,)) * values.get("material_use_factor", np.ones(n))
            t = lives.get(material, (np.nan,) * 3)[1] * values.get("service_life_factor", np.ones(n))
            factor = np.broadcast_to(sl.life_cycle_factor(T, t, case), (n,))
            per_fu = (kg * factor)[:, None] * per_kg
            # stored biogenic carbon, with the recipe of the draw (levers; the other recipe parameters at their value)
            recipe = ({p.name: values.get(p.name, np.full(n, float(p.amount))) for p in fg.params
                       if p.name in sc.recipe_parameters(case)} if sc.has_recipe(case) else None)
            credit = sc.credit(kg, sc.constituents(case, recipe), T, t, case)
            per_fu[:, cc] = per_fu[:, cc] + credit                                # the net of climate change
            if name == "prototype":
                prototype_point = per_fu[0]
            ranks[name] = np.column_stack([scaled_rank(per_fu[:, k], [base_values[c][k] for c in baselines])
                                           for k in range(len(cats))])
            rows_out.append(pd.DataFrame({"function_id": fid, "case_id": case, "setting": name, "draw": range(n),
                                          "impact_category": s.HEADLINE_CATEGORY, "kg_per_fu": kg,
                                          "life_cycle_factor": factor, "value": per_fu[:, headline],
                                          "scaled_rank": ranks[name][:, headline]}))
        for k, cat in enumerate(cats):                                           # the measures, every category
            ref = ranks["all paths open"][:, k]
            ends = {"prototype": ranks["prototype"][0, k], "all_secured": ranks["all secured"][0, k]}
            for g in GROUPS:
                measure_rows.append({"function_id": fid, "case_id": case, "impact_category": cat, "level": "group",
                                     "group": g, "lever": "", **sm.measures(ref, ranks[f"{g} secured"][:, k]), **ends})
            for lv in property_levers:
                measure_rows.append({"function_id": fid, "case_id": case, "impact_category": cat, "level": "lever",
                                     "group": s.PROPERTY_GROUP, "lever": lv,
                                     **sm.measures(ref, ranks[f"{lv} secured"][:, k]), **ends})
        # checks: the prototype per kg equals component 1 (A–C + D), and per function step 2b (the net)
        proto = fg.impacts_per_kg({}, 1, h)[0]
        ref = unit.loc[case, categories].to_numpy(float)
        worst = np.max(np.abs(proto - ref) / np.maximum(np.abs(ref), 1e-12 * np.abs(ref).max()))
        ref_fu = per_function.loc[(fid, case), cats].to_numpy(float)
        worst_fu = np.max(np.abs(prototype_point - ref_fu) / np.maximum(np.abs(ref_fu), 1e-12 * np.abs(ref_fu).max()))
        print(f"{scenario} {fid} {case}: {len(levers)} levers, {len(baselines)} baselines; prototype vs component 1: "
              f"largest relative difference {worst:.1e}; vs step 2b: {worst_fu:.1e}", flush=True)

    table = pd.concat(rows_out)
    pd.DataFrame(baseline_rows).to_csv(s.SENSITIVITY_FOLDER / f"4b_baselines_{scenario}.csv", index=False)
    pd.DataFrame(measure_rows).to_csv(s.SENSITIVITY_FOLDER / f"4b_sensitivity_measures_{scenario}.csv", index=False)
    out = s.SENSITIVITY_FOLDER / f"4b_sensitivity_draws_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"Saved {out}")

    # %% Look at the result: median scaled rank per setting, headline category
    h_ = table[table.impact_category == s.HEADLINE_CATEGORY]
    print(h_.groupby(["function_id", "case_id", "setting"], sort=False).scaled_rank.median().unstack().round(2).to_string())
