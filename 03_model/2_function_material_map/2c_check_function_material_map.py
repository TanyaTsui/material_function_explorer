"""
Step 2c: checks on the function–material map (steps 2a and 2b).

Reads   01_data/01_raw/function_material_map/{functions,materials}.csv
        01_data/02_processed/function_material_map/2a_kg_per_function.csv
        01_data/02_processed/function_material_map/2b_function_impacts_{total_net,total_A_to_C,by_module}_today.csv
Writes  04_results/tables/check_kg_per_function.csv   one row per check: what is checked, expected, found, pass

Hand calculations are written out here, separately from function_sizing.py, so they check the code rather than repeat it.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs

functions, materials = fs.load_tables()
kg = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv")
ok = kg[kg.status == "ok"]
checks = []


def check(name, expected, found, passed):
    checks.append({"check": name, "expected": expected, "found": found, "pass": bool(passed)})


def kg_of(fid, mat):
    return ok[(ok.function_id == fid) & (ok.material_id == mat)].kg_per_fu.iloc[0]


def prop(mat, p):
    r = materials[(materials.material_id == mat) & (materials.property == p)].iloc[0]
    return (r.low + r.high) / 2


# %% 1. Hand calculations
# Glulam beam, residential: 9 kN/m over 5 m, sag ≤ L/300, depth = 3 × width.
E, rho, sf = prop("glulam", "E") * 1e9, prop("glulam", "rho"), prop("glulam", "sigma_f") * 1e6
w, L = 9000, 5.0
I = 5 * w * L**4 / (384 * E * (L / 300))            # sag 5wL⁴/(384EI) = L/300
h = (36 * I) ** 0.25                                 # I = b·h³/12 with b = h/3
h_strength = (18 * (w * L**2 / 8) * 1.5 / sf) ** (1 / 3)
hand = rho * (max(h, h_strength) ** 2 / 3) * L
check("glulam beam F01-A, by hand (sag governs)", round(hand, 2), round(kg_of("F01-A", "glulam"), 2),
      abs(hand / kg_of("F01-A", "glulam") - 1) < 1e-6)

# Steel beam, residential: I-section with φe = 35, so A = √(12·I/φe).
I_steel = 5 * w * L**4 / (384 * 210e9 * (L / 300))
hand = 7850 * np.sqrt(12 * I_steel / 35) * L
check("steel beam F01-A, by hand (I-section, φe = 35)", round(hand, 2), round(kg_of("F01-A", "steel"), 2),
      abs(hand / kg_of("F01-A", "steel") - 1) < 1e-6)

# Reclaimed timber column, office: 90 kN, 4 m, Euler buckling with γ = 1.5 on a solid square.
E_t, rho_t, sc_t = prop("timber", "E") * 1e9, prop("timber", "rho"), prop("timber", "sigma_c") * 1e6
a_buckle = (12 * 1.5 * 90e3 * 4**2 / (np.pi**2 * E_t)) ** 0.25
a_crush = np.sqrt(1.5 * 90e3 / sc_t)
hand = rho_t * max(a_buckle, a_crush) ** 2 * 4
check("RAW timber column F03-B, by hand (buckling)", round(hand, 2), round(kg_of("F03-B", "timber"), 2),
      abs(hand / kg_of("F03-B", "timber") - 1) < 1e-6)

# Knit membrane, commercial: t = γ·T/σt = 5 × 2000 / σt; kg = density × t, or one layer if that is heavier.
hand = max(prop("knit", "rho") * 5 * 2000 / (prop("knit", "sigma_t") * 1e6), prop("knit", "m_layer"))
check("RAW knit membrane F10-5, by hand", round(hand, 4), round(kg_of("F10-5", "knit"), 4),
      abs(hand / kg_of("F10-5", "knit") - 1) < 1e-6)

# Temporary decorative membrane: no load, so every fabric weighs exactly one layer.
for mat in ["knit", "cotton_canvas", "pvc_polyester"]:
    check(f"{mat} membrane F10-1 = one layer", round(prop(mat, "m_layer"), 4), round(kg_of("F10-1", mat), 4),
          np.isclose(prop(mat, "m_layer"), kg_of("F10-1", mat)))

# Clay brick partition, public, 3.7 m high: the largest of the mass law (150 kg/m²), slenderness (t = 3.7/27) and
# bending under 1.0 kN/m at 1.2 m height (M = q·a·(H − a)/H, t = √(6·M·γ/σf)).
rho_b, sf_b = prop("clay_brick", "rho"), prop("clay_brick", "sigma_f") * 1e6
M = 1000 * 1.2 * (3.7 - 1.2) / 3.7
hand = max(150, rho_b * 3.7 / 27, rho_b * np.sqrt(6 * M * 1.5 / sf_b))
check("clay brick partition F05-C, by hand (largest of three checks)", round(hand, 2), round(kg_of("F05-C", "clay_brick"), 2),
      abs(hand / kg_of("F05-C", "clay_brick") - 1) < 1e-6)

# %% 2. Consistency of the table
n_raw = (materials.groupby("material_id").first().group == "raw").sum()
check("every RAW material is listed in every function", len(functions) * n_raw,
      len(kg[kg.group == "raw"]), len(kg[kg.group == "raw"]) == len(functions) * n_raw)
check("every sized pair has kg > 0", "all > 0", f"min {ok.kg_per_fu.min():.3g}", (ok.kg_per_fu > 0).all())
inside = (ok.kg_low <= ok.kg_per_fu * (1 + 1e-9)) & (ok.kg_per_fu <= ok.kg_high * (1 + 1e-9))
check("light ≤ mid ≤ heavy mass for every sized pair", "all", f"{(~inside).sum()} exceptions", inside.all())

deco = ok[ok.role == "Decorative"].assign(base=lambda t: t.function_id.str.split("-").str[0])
deco = deco[deco.base != "F10"]                 # F10 variants differ in load too (tensioned vs decorative only)
spread = deco.groupby(["base", "material_id"]).kg_per_fu.agg(lambda x: x.max() - x.min())
check("decorative variants F06–F09 (25 / 5 / 1 yr) give the same kg", "0 difference", f"max {spread.max():.3g}",
      spread.max() < 1e-9)

st = ok[ok.role == "Structural"].assign(base=lambda t: t.function_id.str.split("-").str[0],
                                       use=lambda t: t.function_id.str.split("-").str[1])
wide = st.pivot_table(index=["base", "material_id"], columns="use", values="kg_per_fu").dropna()
rising = ((wide.A <= wide.B * (1 + 1e-9)) & (wide.B <= wide.C * (1 + 1e-9)))
check("structural kg does not fall from residential to office to public", "all", f"{(~rising).sum()} exceptions",
      rising.all())

passing = ok[ok.group == "baseline"].groupby("function_id").size().reindex(functions.function_id, fill_value=0)
few = passing[passing < 2]
check("every function has at least 2 baselines that pass", "≥ 2",
      ", ".join(f"{f}: {n}" for f, n in few.items()) or "all ≥ 2", few.empty)

# %% 3. Arrays of draws (as components 3 and 4 pass them) give the same result as single values
props = fs.material_properties(materials)
f = functions[functions.function_id == "F01-A"]
draws = {k: (np.full(4, v) if isinstance(v, (int, float)) and k not in ("flexible", "max_length") else v)
         for k, v in props["glulam"].items()}
kg_draws, _ = fs.kg_per_function(f, draws)
check("draws (arrays) give the same kg as single values", round(kg_of("F01-A", "glulam"), 4),
      round(float(np.asarray(kg_draws)[0]), 4), np.allclose(kg_draws, kg_of("F01-A", "glulam")))

# %% 4. Step 2b: impacts per function (today)
total = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2b_function_impacts_total_net_today.csv")          # the headline
total_ac = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2b_function_impacts_total_A_to_C_today.csv")
by_module = pd.read_csv(s.FUNCTION_MAP_FOLDER / "2b_function_impacts_by_module_today.csv")
unit = pd.read_csv(s.PROCESSED_DATA / "unit_impacts_by_module_today.csv")
CC = "climate change [kg CO2-Eq]"
STORAGE = "stored biogenic carbon (time-dependent)"                    # a module of climate change in step 2b


def per_kg(case, modules):
    u = unit[(unit.case_id == case) & (unit.impact_category == "climate change")]
    return u[u.module.isin(modules)].value.sum()


def storage_of(fid, case):
    """The stored-carbon credit of one function and case (climate change), from the by-module table."""
    r = by_module[(by_module.function_id == fid) & (by_module.case_id == case) & (by_module.module == STORAGE)]
    return r.value.sum()


def result(fid, case, column=CC):
    """The net of step 2b without the stored carbon, i.e. modules A–C + D (what the hand calculations below add up)."""
    return total[(total.function_id == fid) & (total.case_id == case)][column].iloc[0] - storage_of(fid, case)


ALL = ["A1–A3", "A1–A3 recycled content (CFF)", "A4", "A5", "C1", "C2", "C3–C4", "D"]
MADE = ALL[:-1]

# prototype biopol, residential lining: 25 yr required, 15 yr technical life → 1 replacement
k = kg_of("F06-25", "biopol")
hand = k * per_kg("raw_biopol", ALL) + 1 * k * (per_kg("raw_biopol", MADE) + per_kg("raw_biopol", ["D"]))
check("prototype biopol F06-25, 1 replacement, by hand", round(hand, 3), round(result("F06-25", "raw_biopol"), 3),
      np.isclose(hand, result("F06-25", "raw_biopol")))

# scaled-up biopol, same function → 1 repair renewing 10 % of the mass (its own kg: the scaled-up variant has its
# scaled-up material use and properties, settings.SCALED_UP)
case = "raw_biopol" + s.SCALED_UP
k = total[(total.function_id == "F06-25") & (total.case_id == case)].kg_per_fu.iloc[0]
hand = k * per_kg(case, ALL) + 1 * s.REPAIR_SHARE * k * (per_kg(case, MADE) + per_kg(case, ["D"]))
check("scaled-up biopol F06-25, 1 repair of 10 %, by hand", round(hand, 3), round(result("F06-25", case), 3),
      np.isclose(hand, result("F06-25", case)))

# cotton canvas, commercial membrane: 5 yr required, 10 yr technical life → no replacement
n = total[(total.function_id == "F10-5") & (total.case_id == "baseline_cotton_canvas")].replacements_or_repairs.iloc[0]
check("cotton canvas F10-5: ceil(5/10) − 1 = 0 replacements", 0, int(n), n == 0)

# stored carbon, virgin softwood lining for 25 years: Guest et al. at 80-yr rotation, between 20 yr (0.18) and 30 yr (0.10)
co2 = unit[(unit.case_id == "baseline_sawn_softwood") & (unit.module == "in product")].value.iloc[0]
hand = kg_of("F06-25", "sawn_softwood") * co2 * (0.18 + 0.10) / 2
found = storage_of("F06-25", "baseline_sawn_softwood")
check("stored carbon, virgin softwood F06-25 (Guest, rotation 80, 25 yr), by hand", round(hand, 3), round(found, 3),
      abs(hand - found) <= 0.01 * kg_of("F06-25", "sawn_softwood") * co2)    # table interpolated vs calculated

# GWP_bio as calculated in gwp_bio.py reproduces Table 1 of Guest et al. (2012), every rotation and storage time
import gwp_bio as gwp
table = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "gwpbio_table.csv")
cols = [c for c in table.columns if c.startswith("storage_")]
diff = max(abs(gwp.gwp_bio(r.rotation_period_yr, float(c.split("_")[1].rstrip("yr"))) - getattr(r, c))
           for r in table.itertuples() for c in cols)
check("GWP_bio formula reproduces Guest et al. Table 1 (121 values)", "≤ 0.015", f"max difference {diff:.3f}",
      diff <= 0.015)

# stored carbon, reclaimed timber lining for 25 years: emission delayed 25 years within 100 (Bern model)
bern = pd.read_csv(s.METHOD_CONSTANTS_FOLDER / "dcf_bern.csv").set_index("term")
agwp = lambda T: bern.loc["a0", "coefficient_a"] * T + sum(
    bern.loc[t, "coefficient_a"] * bern.loc[t, "time_constant_tau_yr"] * (1 - np.exp(-T / bern.loc[t, "time_constant_tau_yr"]))
    for t in ["a1", "a2", "a3"])
co2 = unit[(unit.case_id == "raw_timber") & (unit.module == "in product")].value.iloc[0]
hand = kg_of("F06-25", "timber") * co2 * -(1 - agwp(75) / agwp(100))
found = storage_of("F06-25", "raw_timber")
check("stored carbon, reclaimed timber F06-25 (delay of 25 yr), by hand", round(hand, 3), round(found, 3),
      np.isclose(hand, found))

summed = by_module.groupby(["function_id", "case_id", "impact_category"]).value.sum()
cc_total = total.set_index(["function_id", "case_id"])[CC]
check("net = sum of the modules, stored carbon included (climate change)", "equal",
      f"max difference {np.abs(summed.xs('climate change', level=2) - cc_total).max():.2g}",
      np.allclose(summed.xs("climate change", level=2).reindex(cc_total.index), cc_total))
d_rows = by_module[by_module.module.isin(["D", STORAGE]) & (by_module.impact_category == "climate change")]
d_sum = d_rows.groupby(["function_id", "case_id"]).value.sum()
excl = total_ac.set_index(["function_id", "case_id"])[CC]
check("net − A–C = module D + stored carbon (climate change)", "equal",
      f"max difference {np.abs(cc_total - excl - d_sum.reindex(cc_total.index)).max():.2g}",
      np.allclose(cc_total - excl, d_sum.reindex(cc_total.index)))
proto = total[total.variant == "prototype"]
check("every RAW prototype row has a scaled-up row", len(proto), (total.variant == "scaled-up").sum(),
      len(proto) == (total.variant == "scaled-up").sum())
short = total[total.required_service_life_yr <= 5]
check("no replacement or repair in the 5-yr and 1-yr variants", 0, int(short.replacements_or_repairs.sum()),
      short.replacements_or_repairs.sum() == 0)

# %% Result
table = pd.DataFrame(checks)
s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
table.to_csv(s.TABLES_FOLDER / "check_kg_per_function.csv", index=False)
print(table.to_string(index=False))
print(f"\n{table['pass'].sum()} of {len(table)} checks pass")
