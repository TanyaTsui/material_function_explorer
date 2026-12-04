"""
Stored biogenic carbon per functional unit, for components 3 (uncertainty) and 4 (sensitivity).

The same rules as step 2b (see 2b_calculate_function_impacts.py):
    credit = kg per functional unit × Σ over the product's biogenic constituents: CO2 stored per kg × f(storage time)
  f, per kg CO2 held in the product (negative = a credit):
    virgin biomass      GWP_bio of Guest et al. (2012) for the constituent's rotation period (gwp_bio.py)
    secondary biomass   the delay factor of the Bern model (co-products and wastes)
  storage time: how long each piece stays in use. No replacement: T. With n replacements of technical life t: n pieces
  of t and the rest of T for the last one. Repair (scaled-up RAW): the share 1 − r never renewed stays T, the renewed
  share r is counted like replaced pieces.
The credit is a module of climate change and part of the net result (settings.RESULT_LABEL): A–C + D + stored carbon.

What is new here: the constituents can follow the recipe, draw by draw.
  - Every case: the constituents of step 1d (1d_biogenic_carbon_by_constituent.csv), fixed.
  - A RAW case whose LCI has a recipe (01_data/01_raw/cff_and_carbon_inputs/bioc_recipe_options.csv, so far
    raw_biopol): the constituents are worked out from the recipe parameters of each draw, as the LCI does:
        per kg binder:  binder 1, glycerol G, xanthan X, filler F   (the water evaporates in baking)
        kg per kg product = each amount / (1 + G + X + F)
        G = glycerol_per_kg_binder_<key of the chosen binder>, X = xanthan_per_kg_binder, F = filler_per_kg_binder,
        and the filler mass split between filler A (share filler_a_share) and filler B (the rest; none if 0).
    CO2 stored per kg = kg per kg product × carbon fraction of the archetype × 44/12 (dry constituents).
    At the prototype values this gives the rows of bioc_inputs.csv (check_recipe_prototype).

Used by 3b (saves the recipe draws), 3c and 4b.
"""
import numpy as np
import pandas as pd

import settings as s
import gwp_bio as gwp
import service_life as sl

CLIMATE = "climate change"
CO2_PER_C = 44 / 12
OPTIONS_FILE = s.CFF_AND_CARBON_FOLDER / "bioc_recipe_options.csv"

_archetypes = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "carbon_archetypes.csv").set_index("archetype")
_options = pd.read_csv(OPTIONS_FILE)
RECIPE_SHEETS = set(_options.case_id)


# --------------------------------------------------------------------------- the time factor, for arrays of draws
def time_factor(origin, rotation, storage):
    """f(storage time) per kg CO2 stored; storage may be an array. Equal to gwp_bio.gwp_bio / gwp_bio.delay_factor,
    written for arrays: GWP_bio(r, s) = GWP_bio(r, 0) + (AGWP(H − s) − AGWP(H)) / AGWP(H)."""
    storage = np.asarray(storage, dtype=float)
    H = gwp.HORIZON_YR
    if origin == "virgin":
        return gwp.gwp_bio(rotation, 0) + (gwp.agwp(H - storage) - gwp.agwp(H)) / gwp.agwp(H)
    return -(1 - gwp.agwp(H - np.minimum(storage, H)) / gwp.agwp(H))


def piece_factor(origin, rotation, T, t, case_id, repair_share=s.REPAIR_SHARE):
    """Σ f over the pieces in use during T (per kg in the function), the rules of step 2b. t and repair_share may be
    arrays of draws (t NaN = no technical life)."""
    t = np.asarray(t, dtype=float)
    n = sl.replacements(T, t)
    t_used = np.where(n > 0, t, 0.0)
    pieces = n * time_factor(origin, rotation, t_used) + time_factor(origin, rotation, T - n * t_used)
    if sl.is_repaired(case_id):
        whole = time_factor(origin, rotation, T)
        r = repair_share
        return np.where(n > 0, (1 - r) * whole + r * pieces, whole)
    return pieces


# --------------------------------------------------------------------------- the constituents
def _fixed_constituents(case_id):
    """The constituents of step 1d for one case: [(origin, rotation, CO2 per kg)], biogenic ones only."""
    table = pd.read_csv(s.STEPS_FOLDER / "1d_biogenic_carbon_by_constituent.csv")
    origin = pd.read_csv(s.CFF_AND_CARBON_FOLDER / "bioc_inputs.csv").set_index(["case_id", "constituent"]).carbon_origin
    rows = table[(table.case_id == case_id) & (table["kg CO2 stored"] > 0)].rename(columns={"kg CO2 stored": "co2"})
    def origin_of(k):                      # the case's own rows first (a scaled-up variant with its own composition)
        return origin[(case_id, k)] if (case_id, k) in origin.index else origin[(s.sheet_of(case_id), k)]
    return [(origin_of(r.constituent), _archetypes.rotation_period_yr.get(r.carbon_archetype),
             float(r.co2)) for r in rows.itertuples()]


_fixed_cache = {}


def fixed_constituents(case_id):
    if case_id not in _fixed_cache:
        _fixed_cache[case_id] = _fixed_constituents(case_id)
    return _fixed_cache[case_id]


def has_recipe(case_id):
    return s.sheet_of(case_id) in RECIPE_SHEETS


def recipe_parameters(case_id):
    """The LCI parameters the composition of this case depends on."""
    o = _options[_options.case_id == s.sheet_of(case_id)]
    keys = o[o.role == "binder"].key
    return (["binder_id", "filler_a_id", "filler_b_id", "filler_a_share", "xanthan_per_kg_binder",
             "filler_per_kg_binder"] + [f"glycerol_per_kg_binder_{k}" for k in keys])


def recipe_composition(case_id, values):
    """{constituent: (row of bioc_recipe_options, kg per kg product as an array)} for parameter draws 'values'
    ({parameter: array}). Ingredients that are not chosen get zeros."""
    o = _options[_options.case_id == s.sheet_of(case_id)]
    v = {k: np.asarray(values[k], dtype=float) for k in recipe_parameters(case_id)}
    binders = o[o.role == "binder"]
    G = sum((v["binder_id"] == b.option) * v[f"glycerol_per_kg_binder_{b.key}"] for b in binders.itertuples())
    X, F = v["xanthan_per_kg_binder"], v["filler_per_kg_binder"]
    dry = 1 + G + X + F                                                     # dry mass per kg binder
    a, b, share = v["filler_a_id"], v["filler_b_id"], v["filler_a_share"]
    out = {}
    for r in o.itertuples():
        if r.role == "binder":
            kg = (v["binder_id"] == r.option) / dry
        elif r.role == "filler":
            k = int(r.option)
            filler_share = (a == k) * (share + (b == 0) * (1 - share)) + (b == k) * (1 - share)
            kg = F * filler_share / dry
        else:
            kg = (G if r.key == "glycerol" else X) / dry
        out[r.constituent] = (r, np.asarray(kg, dtype=float))
    return out


def recipe_constituents(case_id, values):
    """[(origin, rotation, CO2 per kg as an array)] from the recipe draws, biogenic constituents only."""
    out = []
    for name, (r, kg) in recipe_composition(case_id, values).items():
        carbon = _archetypes.loc[r.carbon_archetype, "carbon fraction of dry mass"]
        if carbon > 0:
            out.append((r.carbon_origin, _archetypes.loc[r.carbon_archetype, "rotation_period_yr"],
                        kg * carbon * CO2_PER_C))
    return out


def constituents(case_id, values=None):
    """Recipe constituents if this case has a recipe and draws are given, else the fixed ones of step 1d."""
    if values is not None and has_recipe(case_id):
        return recipe_constituents(case_id, values)
    return fixed_constituents(case_id)


# --------------------------------------------------------------------------- the credit
def credit(kg_per_fu, consts, T, t, case_id, repair_share=s.REPAIR_SHARE):
    """kg CO2-eq per functional unit (negative = credit). kg_per_fu, t, repair_share and the CO2 of the constituents
    may be arrays of the same length (draws)."""
    total = 0.0
    for origin, rotation, co2 in consts:
        total = total + co2 * piece_factor(origin, rotation, T, t, case_id, repair_share)
    return np.asarray(kg_per_fu, dtype=float) * total


# --------------------------------------------------------------------------- check
def check_recipe_prototype(case_id, prototype_values):
    """Largest difference (kg CO2 per kg product) between the recipe at its prototype values and step 1d, per
    constituent. bioc_inputs.csv was written by hand with rounded amounts, so a difference below 1e-3 is expected."""
    recipe = {name: kg for name, (r, kg) in recipe_composition(case_id, prototype_values).items()}
    table = pd.read_csv(s.STEPS_FOLDER / "1d_biogenic_carbon_by_constituent.csv")
    table = table[table.case_id == case_id].set_index("constituent")
    worst = 0.0
    for name, kg in recipe.items():
        fixed = float(table.kg_per_kg_product.get(name, 0.0))
        worst = max(worst, abs(float(np.ravel(kg)[0]) - fixed))
    return worst
