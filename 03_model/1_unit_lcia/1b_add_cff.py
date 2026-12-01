"""
Step 1b: add the circular footprint formula (CFF) of the EU Environmental Footprint method to every foreground
database, as Brightway activities whose amounts are formulas of parameters.

Why the CFF is added here, on both sides. The LCI sheets hold only physical flows. ecoinvent's cut-off datasets give
recycled material without the burden of the product it came from (as if A = 1), while the CFF shares the benefit of
recycling between the user (share A) and the supplier (share 1 - A). Applying it on one side only would count part of
the benefit twice, so it is applied on both sides, with the same parameters.

1. Parameters (database parameters of each case, one set per part of the case, prefix 'cff_<archetype>_'):
     A, Qsin_Qp, Qsout_Qp, B, LHV (MJ/kg), X_heat, X_el     from cff_archetypes.csv
     mass_share, recycling, reuse, incineration               from cff_inputs.csv; for the RAW cases the end-of-life
                                                               shares are formulas of the sheet's eol_pct_* parameters,
                                                               so module D follows module C3–C4 in a sensitivity run
2. Recycled content: for each recycled material of the case's archetype that the LCI uses (e.g. the reclaimed wood of
   RAW timber, the scrap-based steel of structural steel), an activity 'recycled content (CFF)' per unit of that
   material, with
     + (1 - A) x Qsin/Qp   of the virgin material it stands in for
     - (1 - A)             of the recycled material
   It is an input of the activity that uses the recycled material, with the same amount. The recycled input then
   costs A x E_recycled + (1 - A) x Qsin/Qp x E_virgin, as in the CFF. Step 1c reports it as its own row.
3. Module D, per kg of product: an activity 'module D (CFF)' (not part of the chain) with, per part,
     material credit  - mass_share x (1 - A) x (recycling + reuse) x Qsout/Qp   of the avoided product
     energy credit    - mass_share x (1 - B) x incineration x LHV x X_el / 3.6  of electricity (kWh)
                      - mass_share x (1 - B) x incineration x LHV x X_heat      of heat (MJ)
   Reuse is credited like recycling.

Datasets in other units than kg (virgin sawnwood, cubic meter) are converted with the 'kg per unit' of
cff_datasets.csv. Run this script right after step 1a (it adds to the databases that 1a has just made).

Input:  01_data/01_raw/cff_and_carbon_inputs/cff_inputs.csv       (archetype, mass share, end-of-life shares)
        01_data/01_raw/method_constants/cff_archetypes.csv         (A, Q, B, LHV, efficiencies, the datasets used)
        01_data/01_raw/method_constants/cff_datasets.csv           (the ecoinvent dataset behind each name)
        the foreground databases of step 1a
Output: the CFF parameters and activities in the foreground databases
        01_data/02_processed/unit_lcia_steps/1b_cff_parameters.csv  (the CFF parameters of every case, today)
"""
# %% Setup
import re
import sys
import warnings
from pathlib import Path

import bw2data as bd
import pandas as pd
from bw2data.parameters import DatabaseParameter, parameters

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.append(str(HERE.parent))
import settings as s

warnings.filterwarnings("ignore")
bd.projects.set_current(s.BRIGHTWAY_PROJECT)

cff_inputs = pd.read_csv(s.CFF_AND_CARBON_FOLDER / "cff_inputs.csv")
archetypes = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "cff_archetypes.csv").set_index("archetype")
datasets = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "cff_datasets.csv").set_index("item")
cases = s.all_cases()          # the scaled-up RAW variants use the rows of their prototype sheet
EOL_PCT = ["eol_pct_recycling", "eol_pct_reuse", "eol_pct_incineration", "eol_pct_landfill"]   # RAW sheets


# %% Checks on cff_inputs.csv: every case has one or more rows, mass shares and end-of-life shares add up to 1
missing = {s.sheet_of(c) for c in cases} - set(cff_inputs.case_id)
if missing:
    raise ValueError(f"No row in cff_inputs.csv for: {sorted(missing)}")
mass_shares = cff_inputs.groupby("case_id").mass_share.sum()
wrong = mass_shares[(mass_shares - 1).abs() > 1e-6]
if len(wrong):
    raise ValueError(f"Mass shares in cff_inputs.csv do not add up to 1 for: {wrong.to_dict()}")
route_total = cff_inputs[["recycling_share", "reuse_share", "incineration_share", "landfill_share"]].sum(axis=1)
wrong = cff_inputs[(route_total - 1).abs() > 1e-6]
if len(wrong):
    raise ValueError(f"End-of-life shares in cff_inputs.csv do not add up to 1 for: {list(wrong.case_id)}")


# %% Functions
def is_empty(value):
    return not isinstance(value, str) or value.strip() == ""


def slug(archetype):
    """Short name of an archetype for parameter names: 'Mineral, crushed to aggregate' -> 'mineral_crushed_to_aggregate'."""
    return re.sub(r"[^a-z0-9]+", "_", archetype.lower()).strip("_")


def find_dataset(item, background):
    """The Brightway activity behind a name of cff_datasets.csv, in one background database."""
    d = datasets.loc[item]
    found = [a for a in background.get((d["name"], d["reference product"], d["location"]), []) if a["unit"] == d["unit"]]
    if len(found) != 1:
        raise ValueError(f"'{item}': {len(found)} datasets found for {d['name']} | {d['reference product']} | "
                         f"{d['location']} | {d['unit']}")
    return found[0]


def cff_parameters(case_id, existing):
    """The CFF parameters of one case: a list of dicts as Brightway wants them."""
    params = []
    for _, part in cff_inputs[cff_inputs.case_id == s.sheet_of(case_id)].iterrows():
        a, p = archetypes.loc[part.cff_archetype], f"cff_{slug(part.cff_archetype)}_"
        note = f"archetype '{part.cff_archetype}' ({a['status']}): {a['basis']}"
        for name, column in [("A", "A"), ("Qsin_Qp", "Qsin/Qp"), ("Qsout_Qp", "Qsout/Qp"), ("B", "B"),
                             ("LHV", "LHV (MJ/kg)"), ("X_heat", "X heat"), ("X_el", "X electricity")]:
            params.append({"name": p + name, "amount": float(a[column]), "comment": note})
        params.append({"name": p + "mass_share", "amount": float(part.mass_share), "comment": "cff_inputs.csv"})
        for route in ["recycling", "reuse", "incineration"]:
            value = float(part[f"{route}_share"])
            if set(EOL_PCT) <= existing:      # RAW sheet: the same shares as module C3–C4
                formula = f"eol_pct_{route}/({'+'.join(EOL_PCT)})"
                params.append({"name": p + route, "amount": value, "formula": formula,
                               "comment": "the end-of-life parameters of the LCI sheet"})
            else:
                params.append({"name": p + route, "amount": value, "comment": f"cff_inputs.csv ({part.source})"})
    return params


def new_activity(db, code, name, module, exchanges):
    """A foreground activity producing 1 unit, with the given (input, amount, formula) exchanges."""
    act = db.new_activity(code=code, name=name, unit="kilogram", location="GLO", module=module,
                          **{"reference product": name})
    act.save()
    act.new_exchange(input=act, amount=1, type="production").save()
    for inp, amount, formula in exchanges:
        act.new_exchange(input=inp, amount=amount, formula=formula, type="technosphere").save()
    parameters.add_exchanges_to_group(f"{db.name}::{code}", act)
    return act


# %% Add the CFF, scenario by scenario
recycled_items = {i for i in archetypes["recycled material"] if not is_empty(i)}
log = []
for scenario, background_name in s.SCENARIOS.items():
    background = {}
    for a in bd.Database(background_name):
        background.setdefault((a["name"], a.get("reference product"), a["location"]), []).append(a)

    for case_id in cases:
        db = bd.Database(s.foreground_database(case_id, scenario))
        if any(a["code"].startswith("cff_") for a in db):
            raise ValueError(f"{db.name} already has CFF activities: run step 1a again first")

        # 1. parameters: keep the sheet's parameters, add the CFF ones
        existing = [{"name": p.name, "amount": p.amount, **({"formula": p.formula} if p.formula else {}), **p.data}
                    for p in DatabaseParameter.select().where(DatabaseParameter.database == db.name)]
        new = cff_parameters(case_id, {p["name"] for p in existing})
        parameters.new_database_parameters(existing + new, db.name)
        DatabaseParameter.recalculate(db.name)
        values = {p.name: p.amount for p in DatabaseParameter.select().where(DatabaseParameter.database == db.name)}
        for p in new:                       # RAW: the sheet's end-of-life shares should equal cff_inputs.csv
            if "formula" in p and abs(values[p["name"]] - p["amount"]) > 1e-6 and scenario == "today":
                log.append(f"WARNING {case_id}: {p['name']} = {values[p['name']]:.4g} from the sheet's eol_pct_* "
                           f"parameters, {p['amount']:.4g} in cff_inputs.csv (the sheet's value is used)")

        parts = cff_inputs[cff_inputs.case_id == s.sheet_of(case_id)]

        # 2. recycled content: where the LCI uses a recycled material
        recycled_datasets = {find_dataset(i, background).id: i for i in recycled_items}
        for act in list(db):
            for exc in list(act.technosphere()):
                item = recycled_datasets.get(exc.input.id)
                if item is None:
                    continue
                part = parts[parts.cff_archetype.map(lambda x: archetypes.loc[x, "recycled material"]) == item]
                if part.empty:
                    log.append(f"WARNING {db.name}: uses '{item}', not a recycled material of its archetype(s): "
                               "no CFF correction")
                    continue
                arch = part.cff_archetype.iloc[0]
                a, p = archetypes.loc[arch], f"cff_{slug(arch)}_"
                kg_r = datasets.loc[item, "kg per unit"]
                kg_v = datasets.loc[a["virgin material"], "kg per unit"]
                virgin_formula = f"(1-{p}A)*{p}Qsin_Qp*{kg_r}/{kg_v}"
                recycled_formula = f"-(1-{p}A)"
                cff_act = new_activity(
                    db, f"cff_recycled_content_{slug(arch)}", f"recycled content (CFF): {item}",
                    s.CFF_RECYCLED_CONTENT,
                    [(find_dataset(a["virgin material"], background), eval(virgin_formula, {}, values), virgin_formula),
                     (find_dataset(item, background), eval(recycled_formula, {}, values), recycled_formula)])
                act.new_exchange(input=cff_act, amount=exc["amount"], type="technosphere",
                                 **({"formula": exc["formula"]} if "formula" in exc else {})).save()
                if "formula" in exc:
                    parameters.add_exchanges_to_group(f"{db.name}::{act['code']}", act)
                if scenario == "today":
                    log.append(f"{case_id}: '{act['name']}' uses {exc['amount']:.4g} {exc.input['unit']} of "
                               f"'{item}' -> recycled content (CFF) added")

        # 3. module D
        exchanges = []
        for _, part in parts.iterrows():
            a, p = archetypes.loc[part.cff_archetype], f"cff_{slug(part.cff_archetype)}_"
            if not is_empty(a["avoided primary material"]):
                kg = datasets.loc[a["avoided primary material"], "kg per unit"]
                f = f"-{p}mass_share*(1-{p}A)*({p}recycling+{p}reuse)*{p}Qsout_Qp/{kg}"
                exchanges.append((find_dataset(a["avoided primary material"], background), eval(f, {}, values), f))
            if not is_empty(a["avoided energy"]):
                for item in [i.strip() for i in a["avoided energy"].split(";")]:
                    x = {"avoided electricity": f"{p}X_el/3.6", "avoided heat": f"{p}X_heat"}[item]
                    f = f"-{p}mass_share*(1-{p}B)*{p}incineration*{p}LHV*{x}"
                    exchanges.append((find_dataset(item, background), eval(f, {}, values), f))
        new_activity(db, "cff_module_d", f"module D (CFF): {case_id}", s.MODULE_D, exchanges)

    print(f"{scenario}: CFF added to {len(cases)} databases")

parameters.recalculate()
print("\n".join(log))


# %% Save the CFF parameters of every case (today), to read them without opening Brightway
rows = [{"case_id": case_id, "name": p.name, "amount": p.amount, "formula": p.formula or "",
         "comment": p.data.get("comment", "")}
        for case_id in cases for p in DatabaseParameter.select().where(DatabaseParameter.database == case_id)
        if p.name.startswith("cff_")]
out = s.STEPS_FOLDER / "1b_cff_parameters.csv"
pd.DataFrame(rows).to_csv(out, index=False)
print(f"{len(rows)} CFF parameters. Saved {out}")
