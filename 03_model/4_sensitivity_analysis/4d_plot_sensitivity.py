"""
Step 4d: one figure per analysed function and RAW product (headline category): where the product can end up among
its baselines.

x: scaled interpolated rank (0 = best baseline, 1 = worst; the grey band is the range of the baselines).
Rows: 'all paths open' (every lever free), then each lever group secured at its improved end, always in the same
order (design, material performance, manufacturing, circularity, location), with the area measure (step 4c) on the right.
Under 'material performance', each material property secured on its own (lighter orange, sorted by area), so the
figure shows which property to test first. Dashed line: the prototype as measured; diamond: everything secured.

Writes 04_results/figures/sensitivity/sensitivity_<function>_<RAW product>_<scenario>.png (and .pdf if in FIGURE_FORMATS)
"""
import sys
import textwrap
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import gaussian_kde
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import settings as s
import function_sizing as fs

SCENARIOS = sys.argv[1:] or s.ANALYSIS_SCENARIOS
GROUP_COLOURS = {"design": "#257de0", "material performance": "#f47230", "manufacturing": "#00b894",
                 "circularity": "#f2a600", "location": "#6a4ce2"}        # fixed order, one colour per group
REFERENCE_COLOUR = "#8c8c8c"
LEVER_COLOUR = "#f7a77a"                                                 # material-property levers: lighter orange
functions, _ = fs.load_tables()
name_of = functions.groupby("function_id")["name"].first()
plt.rcParams.update({"font.size": 9, "axes.edgecolor": s.COLOUR_TEXT_SECONDARY, "xtick.color": s.COLOUR_TEXT_SECONDARY,
                     "ytick.color": s.COLOUR_TEXT, "axes.labelcolor": s.COLOUR_TEXT})


def case_label(case_id):
    return case_id.replace("baseline_", "").replace("raw_", "RAW ").replace("_", " ")


def density(x, grid):
    if np.ptp(x) < 1e-9:
        return None
    return gaussian_kde(x)(grid)


for scenario in SCENARIOS:
    draws = pd.read_csv(s.SENSITIVITY_FOLDER / f"4b_sensitivity_draws_{scenario}.csv")
    measures = pd.read_csv(s.TABLES_FOLDER / f"sensitivity_{scenario}.csv")
    baselines = pd.read_csv(s.SENSITIVITY_FOLDER / f"4b_baselines_{scenario}.csv")
    draws = draws[draws.impact_category == s.HEADLINE_CATEGORY]
    measures = measures[measures.impact_category == s.HEADLINE_CATEGORY]
    FOLDER = s.FIGURES_FOLDER / "sensitivity"
    FOLDER.mkdir(parents=True, exist_ok=True)
    for (fid, case), d in draws.groupby(["function_id", "case_id"]):
        m = measures[(measures.function_id == fid) & (measures.case_id == case)]
        level = m.level if "level" in m else pd.Series("group", index=m.index)
        lv = m[level == "lever"].sort_values("area", ascending=False)
        m = m[level == "group"].set_index("group").loc[list(GROUP_COLOURS)].reset_index()       # fixed order
        by = {k: v.scaled_rank.to_numpy() for k, v in d.groupby("setting")}
        rows = [("all paths open", by["all paths open"], REFERENCE_COLOUR, None)]
        for g, a in zip(m.group, m.area):
            rows.append((f"{g} secured", by[f"{g} secured"], GROUP_COLOURS[g], a))
            if g == s.PROPERTY_GROUP:
                rows += [(f"    {x} only", by[f"{x} secured"], LEVER_COLOUR, b) for x, b in zip(lv.lever, lv.area)]
        # zoom to the draws (and the prototype and 'all secured' points); baselines outside the view are named at the
        # edges with an arrow, so the neighbours are always known
        bl = baselines[(baselines.function_id == fid) & (baselines.impact_category == s.HEADLINE_CATEGORY)]
        allx = np.concatenate([r[1] for r in rows] + [by["prototype"], by["all secured"]])
        lo, hi = allx.min(), allx.max()
        pad = 0.08 * (hi - lo)
        grid = np.linspace(lo - pad, hi + pad, 600)
        left_out = bl[bl.scaled_rank < grid[0]].sort_values("scaled_rank").tail(1)
        right_out = bl[bl.scaled_rank > grid[-1]].sort_values("scaled_rank").head(1)
        fig, ax = plt.subplots(figsize=(6.3, 0.55 * len(rows) + 2.4))
        ax.axvspan(0, 1, color="#f2f2f2", zorder=0)
        shown = bl[(bl.scaled_rank >= grid[0]) & (bl.scaled_rank <= grid[-1])].sort_values("scaled_rank")
        for r_ in shown.scaled_rank:                    # the baselines in view: thin grey lines, named on the top axis
            ax.axvline(r_, color="#b3b3b3", lw=0.8, zorder=0.5)
        top = ax.secondary_xaxis("top")
        top.set_xticks(shown.scaled_rank.to_list(), [case_label(c) for c in shown.case_id], rotation=40, ha="left",
                       fontsize=7, color=s.COLOUR_TEXT_SECONDARY)
        top.tick_params(length=0, pad=2)
        top.spines["top"].set_visible(False)
        for side, b in (("left", left_out), ("right", right_out)):
            if len(b):
                text = (f"\u2190 {case_label(b.case_id.iloc[0])} ({b.scaled_rank.iloc[0]:.2f})" if side == "left" else
                        f"{case_label(b.case_id.iloc[0])} ({b.scaled_rank.iloc[0]:.2f}) \u2192")
                ax.text(0 if side == "left" else 1, -0.12, text, transform=ax.transAxes, fontsize=7,
                        ha=side, va="top", color=s.COLOUR_TEXT_SECONDARY)
        for i, (label, x, colour, area) in enumerate(rows):
            y = len(rows) - 1 - i
            f = density(x, grid)
            if f is None:
                ax.plot([x[0]] * 2, [y, y + 0.4], color=colour, lw=2)
            else:
                f = 0.8 * f / f.max()
                ax.fill_between(grid, y, y + f, color=colour, alpha=0.35, lw=0)
                ax.plot(grid, y + f, color=colour, lw=1.2)
            ax.plot(np.median(x), y, "|", color=s.COLOUR_TEXT, ms=8, mew=1.5)
            if area is not None:
                ax.text(1.01, y + 0.15, f"area {area:.2f}", transform=ax.get_yaxis_transform(), fontsize=7.5,
                        color=s.COLOUR_TEXT_SECONDARY, va="center")
        proto, best = by["prototype"][0], by["all secured"][0]
        ax.axvline(proto, color=s.COLOUR_TEXT, ls="--", lw=1)
        ax.plot(best, -0.3, "D", color=s.COLOUR_TEXT, ms=5)
        handles = [Line2D([], [], color=s.COLOUR_TEXT, ls="--", lw=1, label="prototype (as measured)"),
                   Line2D([], [], color=s.COLOUR_TEXT, marker="D", ms=5, ls="none", label="all groups secured")]
        fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.075), ncol=2, frameon=False,
                   fontsize=7.5)
        ax.set_yticks([len(rows) - 1 - i + 0.15 for i in range(len(rows))], [r[0] for r in rows])
        ax.set_ylim(-0.6, len(rows) - 0.05)
        ax.set_xlim(grid[0], grid[-1])
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel("scaled rank among the baselines (0 = best baseline, 1 = worst)")
        fig.suptitle(f"{fid} {name_of[fid]}: {case_label(case)}", x=0.01, ha="left", fontsize=10, fontweight="bold",
                     color=s.COLOUR_TEXT)
        fig.text(0.01, 0.955, f"{s.HEADLINE_CATEGORY}, {s.RESULT_LABEL}, {scenario}; intrinsic levers only, background fixed",
                 fontsize=8, color=s.COLOUR_TEXT_SECONDARY, va="top")
        n = len(by["all paths open"])
        note = (f"Grey lines: the baselines (grey band: their range); the axis is zoomed to the draws, and the nearest "
                f"baseline outside the view is named at each edge. Shapes: distribution of {n} paired draws (vertical tick: median). 'Secured': that group's levers at "
                f"their improved end, the others free; '<property> only': that material property alone at the favourable end of its band. Area: 0 = securing the group changes nothing, 1 = no overlap "
                f"with 'all paths open'.")
        fig.text(0.01, 0.01, textwrap.fill(note, 115), fontsize=7, color=s.COLOUR_TEXT_SECONDARY, va="bottom")
        fig.tight_layout(rect=(0, 0.13, 0.93, 0.92))
        for ext in s.FIGURE_FORMATS:
            fig.savefig(FOLDER / f"sensitivity_{fid}_{case.replace('raw_', '')}_{scenario}.{ext}", dpi=200)
        plt.close(fig)
    print(f"{scenario}: figures saved in {FOLDER}")
