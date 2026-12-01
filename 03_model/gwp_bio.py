"""
Time-dependent climate factors for biogenic carbon stored in a product (used by step 2b, checked in 2c).

Both factors are per kg of CO2 held in the product, over a fixed 100-year time horizon H, relative to a fossil CO2
emission at time 0 (so a factor of 1 = as bad as emitting the CO2 now, −1 = as good as removing it for good).
Both use the Bern carbon-cycle impulse response of method_constants/dcf_bern.csv (Forster et al. 2007).

  gwp_bio(r, s)    virgin biomass: GWP_bio of Guest et al. (2012). The biomass is harvested at time 0, stored for
                   s years and then emitted; the forest (or crop) regrows from time 0, with the uptake spread as a
                   normal distribution with mean r/2 and standard deviation r/4 over the rotation period r
                   (Cherubini et al. 2011). Uptake or emission after the horizon does not count.
                   Calculated rather than read from Guest's Table 1, so that rotations beyond 100 years (oak, beech)
                   can be used; step 2c checks that it reproduces the table (method_constants/gwpbio_table.csv).
  delay_factor(s)  recycled biomass and co-products: −(1 − AGWP(H − s) / AGWP(H)), the benefit of emitting the CO2
                   s years later within the horizon (Levasseur et al. 2010).
"""
import numpy as np
import pandas as pd

import settings as s

HORIZON_YR = 100
_bern = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "dcf_bern.csv").set_index("term")


def agwp(T):
    """Integrated CO2 remaining in the air over T years after a 1 kg pulse (Bern model), up to a constant factor.
    T may be an array; T ≤ 0 gives 0."""
    T = np.maximum(np.asarray(T, dtype=float), 0)
    total = _bern.loc["a0", "coefficient_a"] * T
    for term in ["a1", "a2", "a3"]:
        a, tau = _bern.loc[term, "coefficient_a"], _bern.loc[term, "time_constant_tau_yr"]
        total = total + a * tau * (1 - np.exp(-T / tau))
    return total


def gwp_bio(rotation, storage, step=0.01):
    """GWP_bio for a rotation period and a storage time in years (both ≥ 0)."""
    emission = agwp(HORIZON_YR - storage)
    if rotation <= 0:
        uptake = agwp(HORIZON_YR)                                       # regrowth at once
    else:
        mean, sd = rotation / 2, rotation / 4
        u = np.arange(step / 2, mean + 6 * sd, step)                    # years after harvest
        g = np.exp(-(u - mean) ** 2 / (2 * sd ** 2))
        g = g / g.sum()                                                 # share of the regrowth in each step
        uptake = float(np.sum(g * agwp(HORIZON_YR - u)))
    return float((emission - uptake) / agwp(HORIZON_YR))


def delay_factor(storage):
    """−(1 − AGWP(H − s)/AGWP(H)): the benefit of emitting s years later within the horizon H (0 for s = 0)."""
    return float(-(1 - agwp(HORIZON_YR - min(storage, HORIZON_YR)) / agwp(HORIZON_YR)))
