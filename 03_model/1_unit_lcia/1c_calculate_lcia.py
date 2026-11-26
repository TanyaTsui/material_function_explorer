"""
Step 1c: calculate the impacts per module with Brightway (MultiLCA), for every case, both scenarios.

Each LCI is a chain A1–A3 -> A4 -> A5 -> C1 -> C2 -> C3–C4 (the 'module' field of each activity). For every case
Brightway calculates the cradle-to-grave impact of 1 unit of the LAST activity of each module, i.e. the impact
cumulated up to the end of that module. The impact of a module is the difference with the previous module:

    module M = cumulative(end of M) - cumulative(end of the module before M)

So losses in A5 (more product delivered than installed) are counted in A5, as the extra production they cause.

Two rows come from the CFF activities of step 1b:
    'A1–A3 recycled content (CFF)'  = how much of the CFF activity the A1–A3 chain uses x its impact per unit
                                      (and A1–A3 is reported without it)
    'D'                             = the impact of the module D activity

How. Per scenario, one Brightway LCA (bw2calc.LCA) holds all cases. Its technosphere matrix is factorised once, then
solved for 1 unit of each module end in turn (the supply array s). The 25 scores of a solution are c^T B s, with the
row c^T B (characterisation factors x biosphere matrix) prepared once per impact category. This gives the same scores
as lca.lcia() for each demand, without keeping a characterised inventory per demand and category (bw2calc.MultiLCA
does keep them, which needs too much memory for 25 categories x ~250 demands with ecoinvent).

Input:  the foreground databases of steps 1a and 1b
Output: 01_data/02_processed/unit_lcia_steps/1c_impact_categories.csv
        01_data/02_processed/unit_lcia_steps/1c_lcia_modules_<scenario>.csv  (8 rows per case, one column per category)
"""
# %% Setup
import sys
import warnings
from pathlib import Path

import bw2calc as bc
import bw2data as bd
import numpy as np
import pandas as pd

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.append(str(HERE.parent))
import settings as s

warnings.filterwarnings("ignore")
bd.projects.set_current(s.BRIGHTWAY_PROJECT)
cases = sorted(p.stem for p in s.LCI_FOLDER.glob("*.xlsx"))


# %% The impact categories: all EF 3.1 methods of ecoinvent 3.12
methods = sorted(m for m in bd.methods if m[:2] == s.METHOD_FAMILY)
categories = pd.DataFrame({
    "impact_category": [m[2] for m in methods],
    "unit": [bd.Method(m).metadata.get("unit", "") for m in methods],
})
categories.to_csv(s.STEPS_FOLDER / "1c_impact_categories.csv", index=False)
print(len(methods), "impact categories")


# %% Check: how EF 3.1 characterises biogenic CO2 (the model reports stored biogenic carbon separately, in step 1d)
# If 'carbon dioxide, in air' (uptake) or 'carbon dioxide, non-fossil' (release) had a factor other than 0 in
# 'climate change', the stored carbon of step 1d would be counted twice. Expected: both 0.
climate_change = [m for m in methods if m[2] == "climate change"][0]
for flow_key, factor in bd.Method(climate_change).load():
    flow = bd.get_activity(flow_key)
    if flow["name"].lower() in ("carbon dioxide, in air", "carbon dioxide, non-fossil") and factor != 0:
        raise ValueError(f"'{flow['name']}' {flow.get('categories')} has factor {factor} in climate change")
print("Check passed: biogenic CO2 uptake and release have factor 0 in climate change.")


# %% Function: the activity at the end of each module of one case
def module_ends(db_name):
    """{module: activity} - the activity of each module whose output goes to another module (or nowhere: the last)."""
    acts = [a for a in bd.Database(db_name) if a.get("module") in s.MODULES]
    used_by = {a.id: set() for a in acts}
    for a in acts:
        for e in a.technosphere():
            if e.input.id in used_by:
                used_by[e.input.id].add(a["module"])
    ends = {}
    for a in acts:
        goes_on = used_by[a.id] - {a["module"]}
        if goes_on or (a["module"] == s.MODULES[-1] and not used_by[a.id]):
            if a["module"] in ends:
                raise ValueError(f"{db_name}: two activities end module {a['module']}: "
                                 f"'{ends[a['module']]['name']}' and '{a['name']}'")
            ends[a["module"]] = a
    missing = set(s.MODULES) - set(ends)
    if missing:
        raise ValueError(f"{db_name}: no end found for module(s) {sorted(missing)}")
    return ends


# %% Calculate, scenario by scenario
for scenario in s.SCENARIOS:
    demands, ends, recycled, module_d = {}, {}, {}, {}
    for case_id in cases:
        db_name = s.foreground_database(case_id, scenario)
        ends[case_id] = module_ends(db_name)
        for module, act in ends[case_id].items():
            demands[f"{case_id}|{module}"] = {act.id: 1}
        module_d[case_id] = bd.Database(db_name).get(code="cff_module_d")
        demands[f"{case_id}|{s.MODULE_D}"] = {module_d[case_id].id: 1}
        recycled[case_id] = [a for a in bd.Database(db_name) if a["code"].startswith("cff_recycled_content_")]
        for a in recycled[case_id]:
            demands[f"{case_id}|{a['code']}"] = {a.id: 1}

    # one LCA with every demand of this scenario, so that all foreground databases are in its matrices
    lca = bc.LCA({bd.get_activity(i): 1 for d in demands.values() for i in d}, methods[0])
    print(f"{scenario}: building and factorising the matrices ...")
    lca.lci(factorize=True)
    lca.lcia()
    rows_cb = []                                     # per impact category: the row c^T B (impact per unit of supply)
    for m in methods:
        lca.switch_method(m)
        rows_cb.append(lca.characterization_matrix.diagonal() @ lca.biosphere_matrix)
    cb = np.vstack(rows_cb)

    supply, scores = {}, {}
    for i, (name, demand) in enumerate(demands.items(), 1):
        if i % 50 == 0:
            print(f"  {i} of {len(demands)} calculations done")
        lca.build_demand_array(demand)
        supply[name] = lca.solve_linear_system()
        scores[name] = pd.Series(cb @ supply[name], index=[m[2] for m in methods])
    score = lambda name: scores[name]

    rows = []
    for case_id in cases:
        cumulative = {m: score(f"{case_id}|{m}") for m in s.MODULES}
        result = {m: cumulative[m] - (cumulative[s.MODULES[i - 1]] if i else 0) for i, m in enumerate(s.MODULES)}
        # recycled content (CFF): the amount of each CFF activity in the A1–A3 chain x its impact per unit
        a1_a3 = supply[f"{case_id}|{s.MODULES[0]}"]
        cff = sum((a1_a3[lca.dicts.activity[a.id]] * score(f"{case_id}|{a['code']}") for a in recycled[case_id]),
                  pd.Series(0.0, index=categories.impact_category))
        result[s.MODULES[0]] = result[s.MODULES[0]] - cff
        result[s.CFF_RECYCLED_CONTENT] = cff
        result[s.MODULE_D] = score(f"{case_id}|{s.MODULE_D}")
        for module in s.ALL_MODULES:
            rows.append({"case_id": case_id, "module": module, **result[module].to_dict()})

    table = pd.DataFrame(rows)
    out = s.STEPS_FOLDER / f"1c_lcia_modules_{scenario}.csv"
    table.to_csv(out, index=False)
    print(f"{scenario}: {len(demands)} calculations, {len(cases)} cases x {len(s.ALL_MODULES)} rows. Saved {out}")


# %% Look at the result: climate change, today
today = pd.read_csv(s.STEPS_FOLDER / "1c_lcia_modules_today.csv")
today.pivot(index="case_id", columns="module", values="climate change")[s.ALL_MODULES].round(3)
