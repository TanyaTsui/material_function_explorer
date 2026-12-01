"""
Service life in components 3 and 4: how often a product is replaced or repaired within a function's required service
life, and how much product that adds. The same rules as step 2b:

  n                   = ceil(T / t) − 1 replacements or repairs; 0 if the material lasts at least T (or has no
                        technical life: it outlasts every function)
  renewed share       1 for a replacement; the repaired share of the mass for a repair (settings.REPAIR_SHARE)
  life-cycle factor   = 1 + n × renewed share

Every module of one kg (A–C, and D) is repeated for each renewed kg, so
  impact per function = kg per function × life-cycle factor × impact per kg.
A scaled-up RAW variant is repaired; a prototype RAW variant and every baseline are replaced.
"""
import numpy as np
import pandas as pd

import settings as s


def replacements(T, t):
    """n for a required life T and technical life(s) t (a number or an array; NaN = no technical life)."""
    t = np.asarray(t, dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        n = np.ceil(T / t - 1e-9) - 1
    return np.where(np.isnan(t) | (t >= T), 0, n).astype(int)


def is_repaired(case_id):
    return case_id.endswith(s.SCALED_UP)


def life_cycle_factor(T, t, case_id, repair_share=s.REPAIR_SHARE):
    """1 + n × renewed share. t and repair_share can be arrays of draws."""
    share = repair_share if is_repaired(case_id) else 1.0
    return 1 + replacements(T, t) * share


def technical_lives(materials):
    """{material_id: (low, typical, high)} for the materials that have a technical life in materials.csv."""
    m = materials.groupby("material_id")[["technical_life_low_yr", "technical_life_yr", "technical_life_high_yr"]].first()
    m = m.dropna(subset=["technical_life_yr"])
    return {k: tuple(float(v) for v in r) for k, r in m.iterrows()}


def technical_life_draws(lives, material_id, n, rng):
    """n draws of a material's technical life: triangular(low, typical, high); NaN if it has none."""
    if material_id not in lives:
        return np.full(n, np.nan)
    lo, mode, hi = lives[material_id]
    lo, hi = (mode if pd.isna(lo) else lo), (mode if pd.isna(hi) else hi)
    return rng.triangular(lo, mode, hi, n) if lo < hi else np.full(n, mode)


def repair_share_draws(n, rng):
    """n draws of the repaired share: triangular(low, REPAIR_SHARE, high) with the range of settings."""
    lo, hi = s.REPAIR_SHARE_RANGE
    return rng.triangular(lo, s.REPAIR_SHARE, hi, n)
