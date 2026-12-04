"""
Settings shared by all scripts of the model: folder paths, the Brightway project, the two scenarios and the impact
method. If something needs to change (a folder, a database name), change it here and nowhere else.
"""
from pathlib import Path

# ── Folders ─────────────────────────────────────────────────────────────────────────────────────────────────────────
REPO = Path(__file__).resolve().parents[1]           # the material_function_explorer folder

RAW_DATA = REPO / "01_data" / "01_raw"
LCI_FOLDER = RAW_DATA / "LCIs"                       # one Excel LCI sheet per case (27 baselines + 4 RAW cases)
CFF_AND_CARBON_FOLDER = RAW_DATA / "cff_and_carbon_inputs"
METHOD_CONSTANTS_FOLDER = RAW_DATA / "method_constants"

PROCESSED_DATA = REPO / "01_data" / "02_processed"
STEPS_FOLDER = PROCESSED_DATA / "unit_lcia_steps"    # intermediate tables of component 1, one per script

RESULTS_FOLDER = REPO / "04_results"

# ── Brightway ───────────────────────────────────────────────────────────────────────────────────────────────────────
# Brightway does all LCI and LCIA calculations (steps 1a to 1c). The project holds ecoinvent 3.12 cut-off and the
# premise 2050 database (a copy of the project of the bcic repo, made on 26 Nov 2026), and, after step 1a, one
# foreground database per case and scenario.
BRIGHTWAY_PROJECT = "material_function_explorer"

# The database the LCI sheets point to for every background input.
LCI_BACKGROUND_DATABASE = "ecoinvent-3.12-cutoff"

# The two scenarios: name used in the file names -> Brightway database used as background.
# 2050 = premise, IMAGE SSP2-L, 2050 (the same scenario as in the bcic repo).
SCENARIOS = {
    "today": "ecoinvent-3.12-cutoff",
    "2050": "premise-image-ssp2-l-2050",
}



# ── Cases ───────────────────────────────────────────────────────────────────────────────────────────────────────────
# Every LCI sheet is a case. Every RAW sheet is also a second case, '<sheet>_scaled_up' (since 1 Dec 2026): the
# best-case future of the product. Since 4 Dec 2026 (Tanya) EVERY lever moves to its scaled-up end (column 'improved' of
# sensitivity_ranges.csv), in all groups: design, manufacturing, circularity, location and material performance. The
# LCI parameters change the sheet (scaled_up_parameters); material use, service life and the material properties
# change the kg per function and the replacements in steps 2b and 3c (scaled_up_product). Exception: any lever listed
# in SCALED_UP_KEEP_PROTOTYPE (empty since 4 Dec 2026: the biopol recipe levers now end at the best recipe).
SCALED_UP = "_scaled_up"
SCALED_UP_KEEP_PROTOTYPE = set()


# ── Material-property levers (step 4) ──────────────────────────────────────────────────────────────────────────────
# One lever per RAW property that the product uses (status without "(not used)" in materials.csv), group 'material
# performance'. Parameter name in sensitivity_ranges.csv: property_<property>, the property's real value used in sizing
# (since 4 Dec 2026; was a factor); prototype = the value in materials.csv, improved = that value × the favourable end of its band in materials.csv (low_factor for density,
# solid fraction and the mass of one fabric layer; high_factor for the rest). Step 4 reports these levers one by one as well as the group.
PROPERTY_LEVERS = {"rho": "density ρ", "E": "stiffness E", "sigma_f": "bending strength σf",
                   "sigma_c": "compression strength σc", "sigma_t": "tensile strength σt",
                   "alpha_w": "sound absorption αw", "phi_e": "shape factor φe (stiffness)",
                   "phi_f": "shape factor φf (bending)", "phi_c": "shape factor φc (columns)",
                   "solid_fraction": "solid fraction",
                   "m_layer": "areal mass of one layer"}
LOWER_IS_BETTER = {"rho", "solid_fraction", "m_layer"}
PROPERTY_GROUP = "material performance"
# Property levers that are a design choice instead: (case, property) -> lever, group 'design', scaled-up end taken from
# a design option rather than the band of materials.csv. raw_knit: one lever, the knit pattern, moves density and
# strength together (rows with the same lever move together), from the median of all swatches to piqué (Yuliya's
# swatches; Tanya, 4 Dec 2026). raw_biopol keeps its recipe decoupled from its properties (no tested properties per
# recipe yet): a limitation, accepted for simplicity.
PROPERTY_DESIGN_LEVERS = {("raw_knit", "rho"): "knit pattern", ("raw_knit", "sigma_t"): "knit pattern"}
# Properties calculated from another one instead of having their own lever: case -> {property: (source, factor)}.
# raw_knit: the mass of one layer is the density × the 3 mm thickness (Tanya, 4 Dec 2026), so one lever moves both.
LINKED_PROPERTIES = {"raw_knit": {"m_layer": ("rho", 0.003)}}


def sheet_cases():
    """The cases that have their own LCI sheet."""
    return sorted(p.stem for p in LCI_FOLDER.glob("*.xlsx"))


def all_cases():
    """Every case: one per LCI sheet, plus a scaled-up case per RAW sheet."""
    sheets = sheet_cases()
    return sorted(sheets + [c + SCALED_UP for c in sheets if c.startswith("raw_")])


def sheet_of(case_id):
    """The LCI sheet of a case (the scaled-up variant uses the prototype's sheet)."""
    return case_id[:-len(SCALED_UP)] if case_id.endswith(SCALED_UP) else case_id


def _scaled_up_rows(case_id, lives_in):
    """The rows of sensitivity_ranges.csv that move to their scaled-up end for one case."""
    import pandas as pd
    r = pd.read_csv(SENSITIVITY_RANGES)
    return r[(r.case == sheet_of(case_id)) & (r.lives_in == lives_in) & (r.scale != "fixed")
             & ~r.parameter.isin(SCALED_UP_KEEP_PROTOTYPE)]


def scaled_up_parameters(case_id):
    """{parameter: value} that turn the prototype sheet into the scaled-up variant ({} for other cases): every LCI
    lever at its scaled-up end, all groups (see SCALED_UP)."""
    if not case_id.endswith(SCALED_UP):
        return {}
    r = _scaled_up_rows(case_id, "LCI")
    return {p: float(v) for p, v in zip(r.parameter, r.improved)}


_PRODUCT = {}


def scaled_up_product(case_id):
    """The product-level levers of a case: {'material_use_factor', 'service_life_factor', 'properties': {property:
    value}}. Neutral (1, 1, {}) for every case but a scaled-up RAW variant, which gets their scaled-up ends."""
    if case_id not in _PRODUCT:
        out = {"material_use_factor": 1.0, "service_life_factor": 1.0, "properties": {}}
        if case_id.endswith(SCALED_UP):
            r = _scaled_up_rows(case_id, "function-material map")
            for p, v in zip(r.parameter, r.improved):
                if p.startswith("property_"):
                    out["properties"][p[len("property_"):]] = float(v)
                elif p in out:
                    out[p] = float(v)
            for target, (source, factor) in LINKED_PROPERTIES.get(sheet_of(case_id), {}).items():
                if source in out["properties"]:
                    out["properties"][target] = out["properties"][source] * factor
        _PRODUCT[case_id] = out
    return _PRODUCT[case_id]


def foreground_database(case_id, scenario):
    """Name of the Brightway database of one case in one scenario: the case id today, '<case id>__<scenario>' else."""
    return case_id if scenario == "today" else f"{case_id}__{scenario}"


# Impact method: every Brightway method whose name starts with these two parts (25 EF 3.1 categories).
METHOD_FAMILY = ("ecoinvent-3.12", "EF v3.1")

# ── Life cycle modules (EN 15804), in the order of the chain in the LCI sheets ─────────────────────────────────────
MODULES = ["A1–A3", "A4", "A5", "C1", "C2", "C3–C4"]

# The two parts of the circular footprint formula (added in step 1b), reported as their own rows next to the modules:
# the correction of A1–A3 for recycled input, and module D.
CFF_RECYCLED_CONTENT = "A1–A3 recycled content (CFF)"
MODULE_D = "D"

# All rows of the unit impact tables, in the order they are shown.
ALL_MODULES = ["A1–A3", CFF_RECYCLED_CONTENT, "A4", "A5", "C1", "C2", "C3–C4", MODULE_D]

# ── Component 2: function–material map ─────────────────────────────────────────────────────────────────────────────
FUNCTION_MAP_INPUTS = RAW_DATA / "function_material_map"     # functions.csv, materials.csv
FUNCTION_MAP_FOLDER = PROCESSED_DATA / "function_material_map"

# Repair (step 2b): when a function's required service life is longer than a material's technical life, the prototype
# RAW variants and all baselines are replaced; the scaled-up RAW variants are repaired instead. A repair renews this share
# of the product's mass, as often as a replacement would happen (round-up count, EN 15978). 10 % follows the partial
# replacements in the facade scenarios of Francart et al. 2021 (Int J LCA); range for components 3–4.
REPAIR_SHARE = 0.10
REPAIR_SHARE_RANGE = (0.05, 0.25)

# ── Components 3 and 4: uncertainty and sensitivity analysis ───────────────────────────────────────────────────────
SENSITIVITY_RANGES = RAW_DATA / "sensitivity" / "sensitivity_ranges.csv"   # one row per lever parameter and RAW case
UNCERTAINTY_FOLDER = PROCESSED_DATA / "uncertainty_analysis"
SENSITIVITY_FOLDER = PROCESSED_DATA / "sensitivity_analysis"
RAW_CASES = ["raw_biopol", "raw_cfw", "raw_knit", "raw_timber"]

# The functions analysed in components 3 and 4: "all" = every function variant in which a RAW product passes the screens
# of step 2a (one analysis per function and RAW product), or a list of function ids to analyse only those.
ANALYSED_FUNCTIONS = "all"


def analysed_pairs():
    """[(function id, RAW case)] analysed in components 3 and 4, from step 2a (prototype case ids, e.g. raw_timber)."""
    import pandas as pd
    k = pd.read_csv(FUNCTION_MAP_FOLDER / "2a_kg_per_function.csv")
    k = k[(k.group == "raw") & (k.status == "ok")]
    if ANALYSED_FUNCTIONS != "all":
        k = k[k.function_id.isin(ANALYSED_FUNCTIONS)]
    return list(zip(k.function_id, k.case_id))


HEADLINE_CATEGORY = "climate change"     # the impact category shown in the figures
# The result the model stands by (decided 3 Dec 2026): the NET impact per functional unit, for every material, RAW and
# baseline alike: modules A–C (incl. B3 repairs / B4 replacements within the required service life) + module D (the
# credits of the circular footprint formula) + the time-dependent credit for stored biogenic carbon (climate change
# only; EF 3.1 counts biogenic CO2 as 0). Uncertainty, sensitivity and rankings use the net; A–C alone (as EPDs and
# EN 15804 report it) is kept as a second column. A journal-paper choice, not an EN 15804 declaration.
RESULT_LABEL = "net (modules A–C + D + stored biogenic carbon)"
# Scenarios analysed in components 3 and 4 (each script also takes them as arguments, e.g. "python 3c_... today")
ANALYSIS_SCENARIOS = ["today", "2050"]

# Figures: RAW in the first categorical colour, baselines in grey; text in the text inks.
COLOUR_RAW = "#257de0"
COLOUR_RAW_SCALED_UP = "#9cc3f0"    # the scaled-up RAW variant: a lighter tint of the same blue
COLOUR_BASELINE = "#8c8c8c"
COLOUR_TEXT = "#191919"
COLOUR_TEXT_SECONDARY = "#666666"
FIGURES_FOLDER = RESULTS_FOLDER / "figures"
FIGURE_FORMATS = ("png",)                 # add "pdf" for the paper
TABLES_FOLDER = RESULTS_FOLDER / "tables"
