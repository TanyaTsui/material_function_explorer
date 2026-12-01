"""
One-off helper for the location lever: rank the European low-voltage electricity markets in ecoinvent (today) by
climate change per kWh, and show where each grid sits in a few other impact categories.

The sensitivity analysis switches the RAW cases' electricity between five real grids, from cleanest to dirtiest
(the 'grid' parameter, 1 = cleanest; the prototype's own grid is the Netherlands). This script gives the candidates;
pick five that span the range and put them in the 'electricity, low voltage, chosen grid' activity of each RAW LCI
sheet and in the options of the grid row of sensitivity_ranges.csv.

Writes 01_data/02_processed/sensitivity_analysis/electricity_grids_ranked.csv
"""
import sys
from pathlib import Path
import bw2data as bd
import bw2calc as bc
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s

EUROPE = ("AL AT BA BE BG BY CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LT LU LV MD ME MK MT NL NO PL PT RO "
          "RS SE SI SK UA XK").split()
OTHER_CATEGORIES = ["particulate matter formation", "ionising radiation: human health", "land use",
                    "water use", "acidification"]

bd.projects.set_current(s.BRIGHTWAY_PROJECT)
db = bd.Database(s.SCENARIOS["today"])
markets = [a for a in db if a["name"] == "market for electricity, low voltage" and a["location"] in EUROPE]
print(f"{len(markets)} European low-voltage markets found")

methods = [m for m in bd.methods if m[:2] == s.METHOD_FAMILY]
by_name = {m[2]: m for m in methods}
climate = next(m for m in methods if m[2].startswith("climate change") and ":" not in m[2])
chosen = [climate] + [by_name[n] for n in OTHER_CATEGORIES if n in by_name]

lca = bc.LCA({markets[0]: 1}, climate)
lca.lci(factorize=True)
rows = []
for m in markets:
    lca.build_demand_array({m.id: 1})
    supply = lca.solve_linear_system()
    row = {"location": m["location"], "activity": m["name"], "unit": m["unit"]}
    for method in chosen:
        lca.switch_method(method)
        row[f"{method[2]} [{bd.methods[method].get('unit', '')}]"] = float(
            (lca.characterization_matrix.diagonal() @ lca.biosphere_matrix) @ supply)
    rows.append(row)

table = pd.DataFrame(rows)
cc = [c for c in table.columns if c.startswith("climate change")][0]
table = table.sort_values(cc).reset_index(drop=True)
table.insert(0, "rank_climate_change", table.index + 1)
for c in table.columns[5:]:
    table[f"rank: {c.split(' [')[0]}"] = table[c].rank().astype(int)
s.SENSITIVITY_FOLDER.mkdir(parents=True, exist_ok=True)
out = s.SENSITIVITY_FOLDER / "electricity_grids_ranked.csv"
table.to_csv(out, index=False)
print(table[["rank_climate_change", "location", cc]].to_string(index=False))
print(f"Saved {out}")
