"""
Step 2c: checks on the function–material map (step 2a now; step 2b to be added).

Reads   01_data/01_raw/function_material_map/{functions,materials}.csv
        01_data/02_processed/function_material_map/2a_kg_per_function.csv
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
E_t, rho_t, sc_t = 11e9, 480, 21e6
a_buckle = (12 * 1.5 * 90e3 * 4**2 / (np.pi**2 * E_t)) ** 0.25
a_crush = np.sqrt(1.5 * 90e3 / sc_t)
hand = rho_t * max(a_buckle, a_crush) ** 2 * 4
check("RAW timber column F03-B, by hand (buckling)", round(hand, 2), round(kg_of("F03-B", "timber"), 2),
      abs(hand / kg_of("F03-B", "timber") - 1) < 1e-6)

# Knit membrane: t = γ·T/σt = 5 × 2000 / 9e6 m; kg = 200 × t.
hand = 200 * 5 * 2000 / 9e6
check("RAW knit membrane F10-25, by hand", round(hand, 4), round(kg_of("F10-25", "knit"), 4),
      abs(hand / kg_of("F10-25", "knit") - 1) < 1e-6)

# Clay brick partition, public, 3.7 m high: the largest of the mass law (178 kg/m²), slenderness (t = 3.7/27) and
# bending under 1.0 kN/m at 1.2 m height (M = q·a·(H − a)/H, t = √(6·M·γ/σf)).
rho_b, sf_b = prop("clay_brick", "rho"), prop("clay_brick", "sigma_f") * 1e6
M = 1000 * 1.2 * (3.7 - 1.2) / 3.7
hand = max(178, rho_b * 3.7 / 27, rho_b * np.sqrt(6 * M * 1.5 / sf_b))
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
spread = deco.groupby(["base", "material_id"]).kg_per_fu.agg(lambda x: x.max() - x.min())
check("decorative variants (25 / 5 / 1 yr) give the same kg", "0 difference", f"max {spread.max():.3g}",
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

# %% Result
table = pd.DataFrame(checks)
s.TABLES_FOLDER.mkdir(parents=True, exist_ok=True)
table.to_csv(s.TABLES_FOLDER / "check_kg_per_function.csv", index=False)
print(table.to_string(index=False))
print(f"\n{table['pass'].sum()} of {len(table)} checks pass")
