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
