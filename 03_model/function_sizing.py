"""
Ashby sizing: the kg of a material needed for one function, shared by component 2 (deterministic) and components 3
and 4 (the same formula on sampled properties).

For every sizing requirement of a function:   m = m_ref × (ρ / ρ_ref) × (P_ref / P)^n
  - P and n come from archetypes.csv (looked up by archetype and requirement);
  - a requirement with no property (wall slenderness) gives m = m_ref × ρ / ρ_ref;
  - a 'sizing_fixed' requirement (mass law) gives m = m_ref whatever the material.
The largest mass governs. Screens (flexible, length, compression, outdoor) are pass/fail and do not change the mass.
"""
import numpy as np
import pandas as pd
import operator

import settings as s

OPS = {"==": operator.eq, ">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}


def load_tables():
    """functions (with property and exponent filled in from the archetypes) and materials, as read from the CSVs."""
    f = pd.read_csv(s.FUNCTION_MAP_INPUTS / "functions.csv", encoding="utf-8-sig")
    a = pd.read_csv(s.FUNCTION_MAP_INPUTS / "archetypes.csv", encoding="utf-8-sig")
    a = a.rename(columns={"archetype_id": "ashby_archetype"})[["ashby_archetype", "req_id", "property", "exponent"]]
    sizing = f.kind.str.startswith("sizing")
    filled = f[sizing].drop(columns=["property", "exponent"]).merge(a, on=["ashby_archetype", "req_id"], how="left")
    functions = pd.concat([filled, f[~sizing]]).sort_values(["function_id", "kind", "req_id"]).reset_index(drop=True)
    materials = pd.read_csv(s.FUNCTION_MAP_INPUTS / "materials.csv", encoding="utf-8-sig")
    return functions, materials


def material_properties(materials):
    """{material_id: {property: value}}: the mid value (low + high) / 2, plus the three screening fields."""
    props = {}
    for mat, rows in materials.groupby("material_id"):
        p = {r.property: (r.low + r.high) / 2 for r in rows.itertuples() if pd.notna(r.low)}
        first = rows.iloc[0]
        p["flexible"] = first.flexible
        p["max_length"] = first.max_length_m
        p["outdoor_durable"] = 1 if str(first.outdoor).strip().lower() == "yes" else 0
        props[mat] = p
    return props


def screen(function_rows, props):
    """'' if the material passes every screen of the function, else the label of the first screen it fails ('?' + label
    if a property is missing)."""
    for r in function_rows[function_rows.kind == "screen"].itertuples():
        value = props.get(r.property)
        if value is None or pd.isna(value):
            return f"? {r.label}"
        if not OPS[r.op](value, r.threshold):
            return r.label
    return ""


def kg_per_function(function_rows, props):
    """(kg, governing requirement). props values may be numbers or numpy arrays of draws (then kg is an array).
    Returns (nan, '? <property>') if a property needed for sizing is missing or zero."""
    masses = {}
    for r in function_rows[function_rows.kind.str.startswith("sizing")].itertuples():
        if r.kind == "sizing_fixed":
            masses[r.req_id] = np.asarray(r.m_ref_kg, dtype=float)
            continue
        rho = props.get("rho")
        if rho is None:
            return np.nan, "? rho"
        m = r.m_ref_kg * np.asarray(rho, dtype=float) / r.rho_ref_kg_m3
        if isinstance(r.property, str) and r.exponent:
            P = props.get(r.property)
            if P is None or np.any(np.asarray(P) <= 0):
                return np.nan, f"? {r.property}"
            m = m * (r.p_ref / np.asarray(P, dtype=float)) ** r.exponent
        masses[r.req_id] = m
    stacked = np.stack([np.broadcast_to(m, np.broadcast(*masses.values()).shape) for m in masses.values()])
    governing = list(masses)[int(np.argmax(np.median(stacked.reshape(len(masses), -1), axis=1)))]
    return stacked.max(axis=0), governing
