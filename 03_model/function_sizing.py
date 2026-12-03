"""
Sizing: how many kg of a material one function needs, from first principles.

Shared by component 2 (step 2a, with the mid values of the material properties) and by components 3 and 4 (the same
equations on sampled properties: every value below may be a single number or a numpy array of draws).

How it works
------------
Every function names an archetype: a simple structural case (a beam on two supports, a column, a wall, ...). For each
material the archetype finds the smallest section that passes all its checks, and multiplies the volume by the density:

    kg per functional unit = density × section area (or thickness) × length (or area) per functional unit

There are two kinds of checks:
  - stiffness: the sag under the load stays within span ÷ n (e.g. L/300). Uses Young's modulus E, no safety factor.
  - strength: the stress stays below strength ÷ γ (γ = safety factor, 1.5; 5 for membranes). Uses σf, σc or σt.
The check that needs the biggest section governs. A fabric membrane also weighs at least one layer of the fabric.

Simplifications (stated in functions.csv for each function): simply supported members, characteristic loads without
load factors, self-weight of the member ignored, mean property values, solid rectangular or square sections unless the
material has shape factors (steel and aluminium sections, see `beam`).

Units: loads in kN, kN/m or kN/m² (as in functions.csv), lengths in m, E in GPa, strengths in MPa, density in kg/m³.
Inside the functions everything is converted to N, Pa and m.

The screens (rigid or flexible, piece length, compression, sound absorption, element type) are pass/fail checks on the
material; they do not change the mass. They are in `screen`.
"""
import numpy as np
import pandas as pd

import settings as s

# Below this section area (5 cm²) no rolled or extruded structural profile exists, so a steel or aluminium member that
# small is sized as a solid section, like every other material.
SHAPE_MIN_AREA_M2 = 5e-4


# ── Reading the inputs ──────────────────────────────────────────────────────────────────────────────────────────────

def load_tables():
    """The two input tables: functions (one row per function variant) and materials (one row per material × property)."""
    functions = pd.read_csv(s.FUNCTION_MAP_INPUTS / "functions.csv", encoding="utf-8-sig")
    materials = pd.read_csv(s.FUNCTION_MAP_INPUTS / "materials.csv", encoding="utf-8-sig")
    return functions, materials


def material_properties(materials):
    """{material_id: {property: value}} with the mid value (low + high) / 2 of every property, plus the fields the
    screens need (flexible, max_length, stackable, element types)."""
    props = {}
    for mat, rows in materials.groupby("material_id", sort=False):
        p = {r.property: (r.low + r.high) / 2 for r in rows.itertuples() if pd.notna(r.low)}
        p.update(screen_fields(rows.iloc[0]))
        props[mat] = p
    return props


def material_property_ends(materials, end):
    """Like material_properties, but with every property at one end of its range, to give the lightest ('light') or
    heaviest ('heavy') plausible mass: light = low density, high stiffness and strength; heavy = the opposite.
    Shape factors stay at their mid value. RAW materials have one value (low = high), so both ends are the same."""
    props = {}
    for mat, rows in materials.groupby("material_id", sort=False):
        p = {}
        for r in rows.itertuples():
            if pd.isna(r.low):
                continue
            if r.property.startswith("phi"):
                p[r.property] = (r.low + r.high) / 2
            elif r.property in ("rho", "solid_fraction", "m_layer"):
                p[r.property] = r.low if end == "light" else r.high
            else:
                p[r.property] = r.high if end == "light" else r.low
        p.update(screen_fields(rows.iloc[0]))
        props[mat] = p
    return props


def screen_fields(first_row):
    return {"flexible": int(first_row.flexible), "max_length": first_row.max_length_m,
            "stackable": first_row.stackable == "yes",
            "used_for": {f"F{i:02d}": getattr(first_row, f"used_for_F{i:02d}") == "yes" for i in range(1, 11)}}


def as_row(function_rows):
    """Accept one function as a row (Series) or as a one-row table (what `functions[functions.function_id == x]` gives)."""
    return function_rows.iloc[0] if isinstance(function_rows, pd.DataFrame) else function_rows


def given(x):
    return x is not None and not (np.isscalar(x) and pd.isna(x))


# ── Screens ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def screen(function_rows, props):
    """Pass/fail checks of one material for one function.
    Returns (failed, missing, conditions): lists of short texts. The material passes if `failed` and `missing` are empty;
    `conditions` notes a pass that depends on something (e.g. bricks pass the height screen because they are stacked)."""
    f = as_row(function_rows)
    failed, missing, conditions = [], [], []
    if not props["used_for"][f.base_function_id]:
        failed.append(f"not used for {f.base_function_id} (used_for columns of materials.csv)")
    if f.form == "rigid" and props["flexible"] == 1:
        failed.append("rigid member required (material is flexible)")
    if f.form == "flexible" and props["flexible"] == 0:
        failed.append("flexible material required (material is rigid)")
    if given(f.min_length_m) and props["max_length"] < f.min_length_m:
        if f.stackable_ok == "yes" and props["stackable"]:
            conditions.append("stackable units")
        else:
            failed.append(f"pieces ≤ {props['max_length']:g} m, need ≥ {f.min_length_m:g} m")
    if given(f.min_sigma_c_MPa):
        sc = props.get("sigma_c")
        if not given(sc):
            missing.append("σc")
        elif (f.min_sigma_c_MPa == 0 and not np.all(np.asarray(sc) > 0)) or np.any(np.asarray(sc) < f.min_sigma_c_MPa):
            failed.append("does not carry compression" if f.min_sigma_c_MPa == 0 else f"σc below {f.min_sigma_c_MPa:g} MPa")
    if given(f.min_alpha_w):
        aw = props.get("alpha_w")
        if not given(aw):
            failed.append("no αw: not a sound absorber")
        elif np.any(np.asarray(aw) < f.min_alpha_w):
            failed.append(f"αw below {f.min_alpha_w:g}")
    for p in needed_properties(f):
        v = props.get(p)
        if not given(v):
            missing.append(p)
        elif np.any(np.asarray(v) <= 0):
            failed.append(f"{p} = 0")
    return failed, sorted(set(missing)), conditions


def needed_properties(f):
    """The material properties the archetype's checks use."""
    need = {"beam": ["rho", "E", "sigma_f"], "beam_depth": ["rho", "E", "sigma_f"], "column": ["rho", "E", "sigma_c"],
            "panel": ["rho", "E", "sigma_f"], "wall": ["rho"], "membrane": ["rho", "sigma_t"], "fixed": ["rho"]}[f.archetype]
    if f.archetype == "wall" and given(f.load):
        need = need + ["sigma_c"]
    if f.archetype == "wall" and given(f.horizontal_load_kN_m):
        need = need + ["sigma_f"]
    return need


# ── Sizing: one function per archetype ─────────────────────────────────────────────────────────────────────────────

# Solid fraction (share of the outer volume that is material). The member is sized as a solid section of the material,
# then its mass is multiplied by the solid fraction for the checks where the outer shape does the work (sag, bending,
# buckling) or where geometry sets the size (fixed products, wall slenderness). Best case: it assumes the print puts
# its material where it is most effective. The checks where the material itself carries the load keep their full
# mass: crushing (a minimum material area, load ÷ σc), tension, and the sound mass law (a minimum mass per m²).
SOLID_FRACTION_CHECKS = {"sag", "bending strength", "buckling", "horizontal line load", "slenderness", "fixed geometry"}


def kg_per_function(function_rows, props):
    """(kg per functional unit, governing check) for one material in one function. Values may be arrays of draws; the
    governing check is then the one that governs in most draws. Assumes the material passed `screen`."""
    f = as_row(function_rows)
    v = {k: np.asarray(props[k], dtype=float) for k in ["rho", "E", "sigma_f", "sigma_c", "sigma_t", "phi_e", "phi_f", "phi_c",
                                                         "solid_fraction", "m_layer"] if given(props.get(k))}
    size = {"beam": beam, "beam_depth": beam_depth, "column": column, "panel": panel, "wall": wall,
            "membrane": membrane, "fixed": fixed}[f.archetype]
    checks = size(f, v)                          # {name of check: kg per FU if that check alone decided the size}
    if "solid_fraction" in v:                    # a hollow (e.g. 3D-printed) product: see SOLID_FRACTION_CHECKS
        checks = {k: c * v["solid_fraction"] if k in SOLID_FRACTION_CHECKS else c for k, c in checks.items()}
    names = list(checks)
    stacked = np.stack(np.broadcast_arrays(*[np.asarray(checks[n], dtype=float) for n in names]))
    kg = stacked.max(axis=0)
    winners = stacked.argmax(axis=0)
    governing = names[int(np.bincount(np.atleast_1d(winners).ravel(), minlength=len(names)).argmax())]
    return (float(kg) if kg.ndim == 0 else kg), governing


def beam(f, v):
    """Beam on two supports under a uniform load w (N/m) over span L; depth h = r × width b (r = depth_to_width).

    Stiffness: the mid-span sag 5·w·L⁴ / (384·E·I) must not exceed L/n, so the section needs I ≥ 5·w·L³·n / (384·E).
    Strength:  the bending moment M = w·L²/8 must not exceed σf·Z / γ, so the section needs Z ≥ M·γ / σf.
    Solid rectangle: I = b·h³/12 = h⁴/(12·r) and Z = b·h²/6 = h³/(6·r), which gives the depth h for each check.
    Steel and aluminium are sold as I-sections and hollow profiles: their shape factors φe = 12·I/A² and φf = 6·Z/A^1.5
    (from section tables) turn the required I and Z into a section area A directly, if A ≥ 5 cm².
    kg per FU = density × section area × metres of member per FU."""
    w, L, n, r, g = f.load * 1e3, f.span_m, f.sag_limit_n, f.depth_to_width, f.safety_factor
    I_needed = 5 * w * L**3 * n / (384 * v["E"] * 1e9)
    Z_needed = (w * L**2 / 8) * g / (v["sigma_f"] * 1e6)
    h_stiff = (12 * r * I_needed) ** 0.25
    h_strength = (6 * r * Z_needed) ** (1 / 3)
    solid = {"sag": v["rho"] * h_stiff**2 / r * f.per_fu, "bending strength": v["rho"] * h_strength**2 / r * f.per_fu}
    return with_shape_factors(f, v, solid, I_needed, Z_needed)


def beam_depth(f, v):
    """Like `beam`, but the width b is fixed (e.g. 45 mm joists) and only the depth h is free.
    Solid rectangle of width b: I = b·h³/12 gives h = (12·I/b)^(1/3); Z = b·h²/6 gives h = (6·Z/b)^(1/2).
    Steel and aluminium: as in `beam`, from their shape factors (the width then follows the standard profile)."""
    w, L, n, b, g = f.load * 1e3, f.span_m, f.sag_limit_n, f.width_m, f.safety_factor
    I_needed = 5 * w * L**3 * n / (384 * v["E"] * 1e9)
    Z_needed = (w * L**2 / 8) * g / (v["sigma_f"] * 1e6)
    h_stiff = (12 * I_needed / b) ** (1 / 3)
    h_strength = (6 * Z_needed / b) ** 0.5
    solid = {"sag": v["rho"] * b * h_stiff * f.per_fu, "bending strength": v["rho"] * b * h_strength * f.per_fu}
    return with_shape_factors(f, v, solid, I_needed, Z_needed)


def with_shape_factors(f, v, solid, I_needed, Z_needed):
    """For materials with shape factors: area from I = φe·A²/12 and Z = φf·A^1.5/6; keep the solid result where that
    area would be below 5 cm², or where the solid section (fixed width) is lighter. φ = 1 is a solid square, which can
    be heavier than the solid rectangle, so a shape factor never makes a member heavier than it is without one."""
    if "phi_e" not in v or "phi_f" not in v:
        return solid
    A_stiff = np.sqrt(12 * I_needed / v["phi_e"])
    A_strength = (6 * Z_needed / v["phi_f"]) ** (2 / 3)
    shaped = np.maximum(A_stiff, A_strength) >= SHAPE_MIN_AREA_M2
    return {"sag": np.where(shaped, np.minimum(v["rho"] * A_stiff * f.per_fu, solid["sag"]), solid["sag"]),
            "bending strength": np.where(shaped, np.minimum(v["rho"] * A_strength * f.per_fu, solid["bending strength"]),
                                         solid["bending strength"])}


def column(f, v):
    """Column of height H with pinned ends, carrying an axial load N (N); square solid section of side a.

    Buckling (Euler): γ·N must not exceed π²·E·I / H², with I = a⁴/12 → a = (12·γ·N·H² / (π²·E))^(1/4).
    Crushing:         γ·N must not exceed σc·A, with A = a² → a = (γ·N / σc)^(1/2).
    Steel and aluminium hollow sections: I = φc·A²/12 gives the area for buckling directly, if A ≥ 5 cm².
    kg per FU = density × section area × height."""
    N, H, g = f.load * 1e3, f.span_m, f.safety_factor
    A_crush = g * N / (v["sigma_c"] * 1e6)
    a_buckle = (12 * g * N * H**2 / (np.pi**2 * v["E"] * 1e9)) ** 0.25
    checks = {"buckling": v["rho"] * a_buckle**2 * H, "crushing": v["rho"] * A_crush * H}
    if "phi_c" in v:
        A_buckle = np.sqrt(12 * g * N * H**2 / (np.pi**2 * v["E"] * 1e9 * v["phi_c"]))
        shaped = np.maximum(A_buckle, A_crush) >= SHAPE_MIN_AREA_M2
        checks["buckling"] = np.where(shaped, v["rho"] * A_buckle * H, checks["buckling"])
    return checks


def panel(f, v):
    """A 1 m wide strip of panel on two supports L apart, under a uniform load q (N/m²); thickness t is free.
    Stiffness: sag 5·q·L⁴/(384·E·I) ≤ L/n with I = t³/12 per metre width.
    Strength:  M = q·L²/8 ≤ σf·t²/6 ÷ γ.
    kg per FU = density × t × m² of panel per FU."""
    q, L, n, g = f.load * 1e3, f.span_m, f.sag_limit_n, f.safety_factor
    I_needed = 5 * q * L**3 * n / (384 * v["E"] * 1e9)
    t_stiff = (12 * I_needed) ** (1 / 3)
    t_strength = np.sqrt(6 * (q * L**2 / 8) * g / (v["sigma_f"] * 1e6))
    return {"sag": v["rho"] * t_stiff * f.per_fu, "bending strength": v["rho"] * t_strength * f.per_fu}


def wall(f, v):
    """1 m² of wall of height H; thickness t is free. Every check the function asks for gives a minimum thickness:
      slenderness:    t ≥ H ÷ k (k = slenderness_limit, 27);
      crushing:       t ≥ γ·N / σc for a vertical line load N (N/m) (load-bearing walls);
      horizontal load: a line load q (N/m) at a = 1.2 m height on a wall spanning floor to ceiling gives
                      M = q·a·(H − a)/H, which must not exceed σf·t²/6 ÷ γ (partitions);
      sound:          mass ≥ the minimum mass per m² of the single-leaf mass law, so t ≥ m_min ÷ density (partitions).
    kg per FU = density × t × m² of wall per FU (times the solid fraction where it applies, see kg_per_function)."""
    H, g = f.span_m, f.safety_factor
    checks = {"slenderness": v["rho"] * (H / f.slenderness_limit) * f.per_fu}
    if given(f.load):
        checks["crushing"] = v["rho"] * (g * f.load * 1e3 / (v["sigma_c"] * 1e6)) * f.per_fu
    if given(f.horizontal_load_kN_m):
        a = min(1.2, H)
        M = f.horizontal_load_kN_m * 1e3 * a * (H - a) / H
        checks["horizontal line load"] = v["rho"] * np.sqrt(6 * M * g / (v["sigma_f"] * 1e6)) * f.per_fu
    if given(f.min_mass_kg_m2):
        checks["sound insulation (mass law)"] = np.broadcast_to(np.asarray(f.min_mass_kg_m2 * f.per_fu, dtype=float),
                                                                np.shape(v["rho"]))
    return checks


def membrane(f, v):
    """1 m² of membrane carrying a tension T (N/m) in its plane; thickness t = γ·T / σt.
    Fabrics are entered as bulk values (areal mass ÷ thickness, strip strength ÷ thickness), so this works for them too.
    kg per FU = density × t × m² per FU, but at least one layer of the fabric (m_layer, kg/m²): a lighter load than one
    layer can carry does not make the fabric thinner."""
    t = f.safety_factor * f.load * 1e3 / (v["sigma_t"] * 1e6)
    checks = {"tensile strength": v["rho"] * t * f.per_fu}
    if "m_layer" in v:                           # a fabric comes in whole layers: never lighter than one layer
        checks["one layer"] = np.broadcast_to(v["m_layer"] * f.per_fu, np.shape(checks["tensile strength"]))
    return checks


def fixed(f, v):
    """The product sets the geometry (a 40 mm absorber, a 15 × 70 mm skirting): kg per FU = density × fixed volume
    (times the solid fraction, see kg_per_function)."""
    return {"fixed geometry": v["rho"] * f.volume_per_fu_m3}
