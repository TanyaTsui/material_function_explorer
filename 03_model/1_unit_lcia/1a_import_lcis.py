"""
Step 1a: import the LCI sheets into Brightway, once per scenario.

Each LCI sheet (01_data/01_raw/LCIs/<case id>.xlsx) becomes one Brightway database, linked to the background database
of the scenario. Each RAW sheet is imported a second time as '<case id>_scaled_up', with its manufacturing parameters
set to their scaled-up end (settings.scaled_up_parameters, from sensitivity_ranges.csv):

    today   database '<case id>'        linked to ecoinvent 3.12 cut-off
    2050    database '<case id>__2050'  linked to premise IMAGE SSP2-L 2050

The sheets are read with Brightway's own Excel importer (bw2io.ExcelImporter), with their parameters. The parameters
are 'database parameters' (one block at the top of a sheet), and the exchanges with a formula are recalculated from
them by Brightway. That is what makes sensitivity and uncertainty analysis on the parameters possible later.

Re-running this script replaces the foreground databases (the background databases are only read).

Input:  01_data/01_raw/LCIs/*.xlsx
Output: the foreground databases in the Brightway project (settings.BRIGHTWAY_PROJECT)
        01_data/02_processed/unit_lcia_steps/1a_lci_exchanges.csv   (all exchanges as imported, today, for reading)
"""
# %% Setup
import contextlib
import io
import sys
import warnings
from pathlib import Path

import bw2data as bd
import bw2io as bi
import pandas as pd
from bw2data.parameters import (ActivityParameter, DatabaseParameter, Group, ParameterizedExchange,
                                parameters)

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path.cwd()
sys.path.append(str(HERE.parent))
import settings as s

warnings.filterwarnings("ignore")
bd.projects.set_current(s.BRIGHTWAY_PROJECT)
print("Brightway project:", s.BRIGHTWAY_PROJECT, "| background databases:", list(s.SCENARIOS.values()))

FIELDS = ("name", "reference product", "location", "unit")          # how an exchange is matched to a dataset
cases = s.all_cases()
print(len(s.sheet_cases()), "LCI sheets,", len(cases), "cases (scaled-up RAW variants included)")


def quietly():
    """Hide bw2io's long progress messages (errors are still shown)."""
    return contextlib.redirect_stdout(io.StringIO())


# %% Function: remove a foreground database and its parameters (so that the script can be run again)
def remove_database(db_name):
    groups = [g.name for g in Group.select() if g.name.startswith(db_name + "::")]
    ParameterizedExchange.delete().where(ParameterizedExchange.group << groups).execute()
    ActivityParameter.delete().where(ActivityParameter.database == db_name).execute()
    DatabaseParameter.delete().where(DatabaseParameter.database == db_name).execute()
    Group.delete().where(Group.name << groups + [db_name]).execute()
    if db_name in bd.databases:
        del bd.databases[db_name]


# %% Function: import one LCI sheet into one database, linked to one background database
def import_lci(path, db_name, background_name, background_datasets, overrides):
    with quietly():
        imp = bi.ExcelImporter(path)
    sheet_db = imp.db_name

    # scaled-up variant: new values for the manufacturing parameters; their uncertainty range moves with them
    if overrides:
        found = set()
        for p in imp.database_parameters:
            if p["name"] in overrides:
                old, new = p["amount"], overrides[p["name"]]
                p["amount"] = new
                for key in ("loc", "minimum", "maximum"):
                    if p.get(key) is not None and old:
                        p[key] = p[key] * new / old
                found.add(p["name"])
        if found != set(overrides):
            raise ValueError(f"{db_name}: not in the sheet's parameters: {sorted(set(overrides) - found)}")

    # give the database its name for this scenario, and point the background exchanges to the scenario's database
    imp.db_name = db_name
    for ds in imp.data:
        ds["database"] = db_name
        for exc in ds.get("exchanges", []):
            if exc.get("database") == sheet_db:
                exc["database"] = db_name
            elif exc.get("database") == s.LCI_BACKGROUND_DATABASE:
                exc["database"] = background_name

    with quietly():
        imp.apply_strategies()
        imp.match_database(fields=FIELDS)                                    # exchanges within the sheet
        bi.strategies.link_iterable_by_fields(imp.data, other=background_datasets, fields=FIELDS,
                                              edge_kinds=["technosphere"])  # exchanges to the background

    unlinked = {(e["name"], e.get("reference product"), e.get("location"), e.get("unit")) for e in imp.unlinked}
    if unlinked:
        raise ValueError(f"{path.name} ({db_name}): not found in {background_name}:\n" +
                         "\n".join(" | ".join(map(str, u)) for u in sorted(unlinked)))

    remove_database(db_name)
    with quietly():
        imp.write_database(activate_parameters=True)

    # exchanges with a formula: attach them to a parameter group, so Brightway recalculates them from the parameters
    for act in bd.Database(db_name):
        if any("formula" in e for e in act.exchanges()):
            parameters.add_exchanges_to_group(f"{db_name}::{act['code']}", act)


# %% Import, scenario by scenario
for scenario, background_name in s.SCENARIOS.items():
    # the datasets of the background database, read once (matching against them is then fast)
    background_datasets = [{**{f: a.get(f) for f in FIELDS}, "database": background_name, "code": a["code"]}
                           for a in bd.Database(background_name)]
    for case_id in cases:
        import_lci(s.LCI_FOLDER / f"{s.sheet_of(case_id)}.xlsx", s.foreground_database(case_id, scenario),
                   background_name, background_datasets, s.scaled_up_parameters(case_id))
    print(f"{scenario}: {len(cases)} databases imported, linked to {background_name}")

with quietly():
    parameters.recalculate()                                             # all formulas, all databases


# %% Check: every case has an activity in each of the six modules
for case_id in cases:
    for scenario in s.SCENARIOS:
        modules = {a.get("module") for a in bd.Database(s.foreground_database(case_id, scenario))}
        missing = set(s.MODULES) - modules
        if missing:
            raise ValueError(f"{case_id} ({scenario}): no activity for module(s) {sorted(missing)}")
print("Check passed: every case has the six modules in both scenarios.")


# %% Save all exchanges (today) as one table, to read the LCIs without opening Brightway
rows = []
for case_id in cases:
    for act in bd.Database(s.foreground_database(case_id, "today")):
        for e in act.exchanges():
            rows.append({"case_id": case_id, "activity": act["name"], "activity_module": act.get("module"),
                         "exchange_type": e["type"], "input_name": e.input["name"],
                         "input_reference_product": e.input.get("reference product"),
                         "input_location": e.input.get("location"), "input_unit": e.input.get("unit"),
                         "input_database": e.input["database"], "amount": e["amount"],
                         "formula": e.get("formula", "")})
exchanges = pd.DataFrame(rows)
out = s.STEPS_FOLDER / "1a_lci_exchanges.csv"
exchanges.to_csv(out, index=False)
print(f"{len(exchanges)} exchanges ({(exchanges.formula != '').sum()} with a formula). Saved {out}")
