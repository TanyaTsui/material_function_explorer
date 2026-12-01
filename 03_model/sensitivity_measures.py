"""
How much does securing a lever group change where a RAW product can end up? Used by step 4b.

Comparing the scaled ranks of '<group> secured' with 'all paths open' (paired draws):
  area           0.5 × the area between the two distributions (histograms on common bins); 0 = securing the group
                 changes nothing, 1 = the two distributions do not overlap at all (the idea of the δ measure,
                 Borgonovo 2007; cf. Cucurachi et al. 2022, Fig. 1)
  median_shift   median(secured) − median(all paths open), in scaled-rank units; negative = closer to the best
  ks             Kolmogorov–Smirnov distance between the two distributions (a check on 'area')
"""
import numpy as np

N_BINS = 40


def area_between(a, b, bins=N_BINS):
    lo, hi = min(a.min(), b.min()), max(a.max(), b.max())
    if hi - lo < 1e-12:
        return 0.0
    edges = np.linspace(lo, hi, bins + 1)
    pa = np.histogram(a, edges)[0] / len(a)
    pb = np.histogram(b, edges)[0] / len(b)
    return 0.5 * np.abs(pa - pb).sum()


def ks_distance(a, b):
    """Largest distance between the two empirical cumulative distributions."""
    x = np.sort(np.concatenate([a, b]))
    fa = np.searchsorted(np.sort(a), x, side="right") / len(a)
    fb = np.searchsorted(np.sort(b), x, side="right") / len(b)
    return float(np.max(np.abs(fa - fb)))


def measures(ref, secured):
    """{area, median_shift, ks, median_secured, median_all_paths_open} for two arrays of scaled ranks."""
    return {"area": area_between(ref, secured), "median_shift": float(np.median(secured) - np.median(ref)),
            "ks": ks_distance(ref, secured), "median_secured": float(np.median(secured)),
            "median_all_paths_open": float(np.median(ref))}
