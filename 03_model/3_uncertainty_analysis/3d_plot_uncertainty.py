"""
Step 3d: one figure per analysed function: every candidate's impact per functional unit (headline category) with
its 95 % interval, sorted from best to worst; the RAW case in colour, with the share of paired draws in which it
beats the best baseline.

Writes 04_results/figures/uncertainty_<function>_<scenario>.png and .pdf
"""
import sys
from pathlib import Path
import textwrap
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs

SCENARIOS = ["today"]
functions, _ = fs.load_tables()
name_of = functions.groupby("function_id")["name"].first()
fu_of = functions.groupby("function_id")["functional_unit"].first()
plt.rcParams.update({"font.size": 9, "axes.edgecolor": s.COLOUR_TEXT_SECONDARY, "axes.labelcolor": s.COLOUR_TEXT,
                     "xtick.color": s.COLOUR_TEXT_SECONDARY, "ytick.color": s.COLOUR_TEXT, "font.family": "sans-serif"})
s.FIGURES_FOLDER.mkdir(parents=True, exist_ok=True)


def label(case_id):
    return case_id.replace("baseline_", "").replace("raw_", "RAW ").replace("_", " ")


for scenario in SCENARIOS:
    table = pd.read_csv(s.TABLES_FOLDER / f"uncertainty_{scenario}.csv")
    n_draws = pd.read_csv(s.UNCERTAINTY_FOLDER / f"3c_function_draws_{scenario}.csv", usecols=["draw"]).draw.nunique()
    unit = pd.read_csv(s.STEPS_FOLDER / "1c_impact_categories.csv").set_index("impact_category").unit
    for fid in table.function_id.unique():
        t = table[(table.function_id == fid) & (table.impact_category == s.HEADLINE_CATEGORY)]
        t = t.sort_values("value", ascending=False).reset_index(drop=True)    # best at the top
        fig, ax = plt.subplots(figsize=(6.3, 0.3 * len(t) + 1.6))
        for y, r in t.iterrows():
            colour = s.COLOUR_RAW if r.group == "RAW" else s.COLOUR_BASELINE
            ax.plot([r.value_lower_95, r.value_upper_95], [y, y], color=colour, lw=2, solid_capstyle="round")
            ax.plot(r.value, y, "o", ms=6, color=colour, mec="white", mew=1.5, zorder=3)
        ax.set_yticks(range(len(t)), [label(c) for c in t.case_id])
        for tick, g in zip(ax.get_yticklabels(), t.group):
            tick.set_fontweight("bold" if g == "RAW" else "normal")
        ax.axvline(0, color="#d9d9d9", lw=0.8, zorder=0)
        ax.grid(axis="x", color="#ececec", lw=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel(f"{s.HEADLINE_CATEGORY} [{unit[s.HEADLINE_CATEGORY]}] per functional unit")
        raw = t[t.group == "RAW"].iloc[0]
        ax.set_title(f"{fid} {name_of[fid]}\n", loc="left", fontsize=10, color=s.COLOUR_TEXT, fontweight="bold")
        ax.text(0, 1.02, fu_of[fid], transform=ax.transAxes, fontsize=8, color=s.COLOUR_TEXT_SECONDARY, va="bottom")
        note = (f"Dot: deterministic value. Line: 95 % interval of {n_draws} paired draws ({scenario}). "
                f"{label(raw.case_id)} beats the best baseline ({label(raw.best_baseline)}) in "
                f"{raw.share_beats_best_baseline:.0%} of the draws.")
        fig.text(0.01, 0.01, textwrap.fill(note, 110), fontsize=7, color=s.COLOUR_TEXT_SECONDARY, va="bottom")
        fig.tight_layout(rect=(0, 0.07, 1, 1))
        for ext in ("png", "pdf"):
            fig.savefig(s.FIGURES_FOLDER / f"uncertainty_{fid}_{scenario}.{ext}", dpi=300)
        plt.close(fig)
    print(f"{scenario}: {table.function_id.nunique()} figures saved in {s.FIGURES_FOLDER}")
