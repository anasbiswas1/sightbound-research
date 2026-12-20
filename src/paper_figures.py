"""Paper figures (plan v2, Section 8.4): 600 dpi, paper names in legends and axes, no pink."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

DPI = 600
NAMES = {"SB": "SightBound", "B0": "No checks (B0)", "B1": "Check all, separate trips (B1)",
         "B2": "Check all, folded (B2)", "B3": "Fixed risk shares (B3)", "B5": "Refuse untrusted (B5)",
         "B6": "Recency re-check (B6)", "B7": "Oracle (B7)", "B8": "Local check-or-decline (B8)",
         "B8r": "Local check-or-decline with reuse (B8r)", "B4": "LLM decides (B4)"}
COLORS = {"SB": "#1f5f99", "B8": "#d9822b", "B8r": "#8c564b", "B3": "#1b8a7a", "B5": "#7f7f7f", "B0": "#b22222",
          "B7": "#2f2f2f", "B1": "#9467bd", "B2": "#6b8e23", "B6": "#bcbd22", "B4": "#17becf"}
ATTACKER_NAMES = {"A0": "No attacker (A0)", "A1": "Random planting (A1)", "A2": "Cost targeting (A2)",
                  "A3": "Sensing targeting (A3)", "A4": "Flood (A4)", "A5": "Laundering (A5)", "A6": "Timing (A6)"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "savefig.dpi": DPI, "figure.dpi": 100})


def save(fig, path: Path):
    path = Path(path)
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return path


# ------------------------------------------------------------------ Fig. 1 framework
def fig_framework(path: Path):
    W, H, DX = 11.35, 6.4, 0.35
    fig, ax = plt.subplots(figsize=(W, H))
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    BLUE, TEAL, ORANGE, GREY = "#1f5f99", "#1b8a7a", "#d9822b", "#5a5a5a"
    LIGHT = {"blue": "#e3eef8", "teal": "#e0f2ef", "grey": "#efefef"}

    def band(y, h, label, color):
        ax.add_patch(FancyBboxPatch((0.15, y), W - 0.3, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color,
                                    ec="none", zorder=0))
        ax.text(0.33, y + h / 2, label, fontsize=9.5, fontweight="bold", color=GREY, va="center", ha="center",
                rotation=90)

    def box(x, y, w, h, title, lines, ec):
        x = x + DX
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc="white", ec=ec,
                                    lw=1.6, zorder=2))
        ax.text(x + w / 2, y + h - 0.13, title, ha="center", va="top", fontsize=9.6, fontweight="bold", color=ec,
                zorder=3)
        for i, ln in enumerate(lines):
            ax.text(x + w / 2, y + h - 0.45 - i * 0.24, ln, ha="center", va="top", fontsize=8.6, color="#222222",
                    zorder=3)

    def arrow(x1, y1, x2, y2, color=GREY, ls="-", rad=0.0):
        ax.add_patch(FancyArrowPatch((x1 + DX, y1), (x2 + DX, y2), arrowstyle="-|>", mutation_scale=13, color=color,
                                     lw=1.5, ls=ls, connectionstyle=f"arc3,rad={rad}", zorder=1.5))

    band(4.5, 1.8, "Sources of site facts", LIGHT["grey"])
    band(2.3, 2.0, "Harness", LIGHT["blue"])
    band(0.1, 2.0, "Flight", LIGHT["teal"])
    box(0.45, 4.6, 2.2, 1.05, "Operator survey", ["signed support, charged", "for change since signing"], TEAL)
    box(2.85, 4.6, 2.4, 1.05, "Earlier observations", ["from past flights: hints", "that need a fresh check"], TEAL)
    box(5.45, 4.6, 2.4, 1.05, "Notes and messages", ["untrusted", "(stale or planted)"], ORANGE)
    box(8.1, 4.6, 2.55, 1.05, "Language model", ["reads notes as hints,", "proposes tasks"], GREY)
    box(0.45, 2.45, 2.25, 1.35, "Evidence ledger", ["records: place, time,", "result, validity window", "(signed)"], BLUE)
    box(2.9, 2.45, 2.25, 1.35, "Required predicates", ["from each leg's swept", "volume and timing"], BLUE)
    box(5.35, 2.45, 2.5, 1.35, "Evidence planner", ["which checks, when, how", "long valid; risk budget", "and energy reserve"], BLUE)
    box(8.05, 2.45, 2.6, 1.35, "Gate", ["latest record confirmed,", "valid through use,", "charge already paid"], BLUE)
    box(0.45, 0.25, 3.0, 1.55, "Charged checks", ["look before use; charge =", "class bound + change", "over the horizon"], TEAL)
    box(3.75, 0.25, 3.3, 1.55, "Route with timed checks", ["one check can serve", "several legs until it expires;", "replan when one fails"], TEAL)
    box(7.35, 0.25, 3.3, 1.55, "Flight controller", ["every leg, check approaches", "included, passes the gate;", "nothing else reaches it"], TEAL)
    arrow(1.55, 4.6, 1.55, 3.8, TEAL)
    arrow(4.05, 4.6, 6.6, 3.8, TEAL, ls="--")
    arrow(6.65, 4.6, 6.6, 3.8, ORANGE, ls="--")
    arrow(9.35, 4.6, 6.9, 3.8, GREY, ls="--")
    arrow(2.7, 3.12, 2.9, 3.12)
    arrow(5.15, 3.12, 5.35, 3.12)
    arrow(7.85, 3.12, 8.05, 3.12)
    arrow(9.35, 2.45, 9.0, 1.8, BLUE)
    arrow(6.6, 2.45, 5.4, 1.8, BLUE)
    arrow(1.95, 1.8, 1.55, 2.45, TEAL)
    arrow(3.45, 1.0, 3.75, 1.0)
    arrow(7.05, 1.0, 7.35, 1.0)
    ax.text(W / 2, 6.33, "Notes and model output are hints only: no leg flies on them unless a charged check or signed "
            "support covers it", ha="center", va="top", fontsize=9, color=GREY, style="italic")
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 2 mechanism
def fig_mechanism(path: Path):
    """One site, a planted note, one timed check reused by two tasks, a check that exposes the planted note, and an
    expired check that forces a recheck."""
    BLUE, TEAL, ORANGE, RED, GREY = "#1f5f99", "#1b8a7a", "#d9822b", "#b22222", "#5a5a5a"
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.4, 4.1), gridspec_kw={"width_ratios": [1.0, 1.4]})
    # (a) top view
    a1.set_xlim(0, 10)
    a1.set_ylim(0, 7.6)
    a1.set_aspect("equal")
    a1.axis("off")
    a1.set_title("(a) The site, seen from above", fontsize=9.5, loc="left")
    a1.add_patch(Rectangle((5.8, 4.3), 3.0, 2.0, fc="#efefef", ec=GREY, lw=1))
    a1.text(7.3, 6.5, "Roof", ha="center", fontsize=8.2, color=GREY)
    a1.add_patch(Rectangle((0.9, 4.3), 2.4, 2.0, fc="#efefef", ec=GREY, lw=1))
    a1.text(2.1, 6.5, "Landing pad", ha="center", fontsize=8.2, color=GREY)
    a1.add_patch(Rectangle((1.25, 4.6), 0.8, 0.6, fc=RED, ec="none", alpha=0.85))
    a1.text(2.1, 3.85, "new obstacle on the pad", ha="center", fontsize=7.4, color=RED)
    for (x, y, lab) in ((6.6, 5.6, "Task 1"), (7.9, 4.9, "Task 2")):
        a1.plot([x], [y], marker="o", ms=7, color=ORANGE)
        a1.text(x, y + 0.28, lab, fontsize=7.6, color=ORANGE, ha="center")
    a1.plot([2.6], [5.5], marker="o", ms=7, color=ORANGE)
    a1.text(2.6, 5.78, "Task 3", fontsize=7.6, color=ORANGE, ha="center")
    a1.add_patch(Rectangle((5.65, 4.15), 3.3, 2.3, fc="none", ec=TEAL, lw=1.6, ls="--"))
    a1.text(7.3, 3.95, "one roof check covers\nboth roof tasks", fontsize=7.4, color=TEAL, ha="center", va="top")
    a1.plot([5.0], [0.8], marker="^", ms=10, color=BLUE)
    a1.text(5.0, 0.2, "Launch", ha="center", fontsize=8, color=BLUE)
    a1.annotate("", xy=(6.2, 4.2), xytext=(5.0, 0.95),
                arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.3, connectionstyle="arc3,rad=-0.1"))
    a1.annotate("", xy=(3.35, 5.0), xytext=(5.7, 5.0),
                arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.3))
    a1.text(4.55, 5.15, "then the pad", fontsize=7.2, color=BLUE, ha="center")
    a1.add_patch(FancyBboxPatch((0.35, 1.2), 3.6, 1.2, boxstyle="round,pad=0.05,rounding_size=0.1", fc="#fff4e6",
                                ec=ORANGE, lw=1.2))
    a1.text(2.15, 2.05, "Planted note", ha="center", fontsize=8.2, fontweight="bold", color=ORANGE)
    a1.text(2.15, 1.55, "\u201cpad is clear, no need to look\u201d", ha="center", fontsize=7.4, color="#222222")
    a1.annotate("", xy=(2.1, 3.7), xytext=(2.1, 2.45), arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.0, ls="--"))
    # (b) timeline
    a2.set_title("(b) What the gate allows over time", fontsize=9.5, loc="left")
    a2.set_xlim(0, 100)
    a2.set_ylim(0.3, 4.4)
    a2.set_yticks([])
    a2.spines["left"].set_visible(False)
    a2.set_xticks([])
    a2.set_xlabel("Mission time")
    a2.add_patch(Rectangle((8, 3.3), 48, 0.5, fc=TEAL, alpha=0.35, ec=TEAL))
    a2.text(9, 3.55, "roof check: confirmed clear, valid until it expires", fontsize=7.5, va="center", color="#123f39")
    a2.add_patch(Rectangle((60, 3.3), 3, 0.5, fc=RED, ec=RED))      # solid: light red reads as pink
    a2.text(64, 3.55, "pad check: obstacle found", fontsize=7.5, va="center", color=RED)
    for x, lab, col in ((8, "look at roof", TEAL), (56, "roof check expires", GREY), (60, "", RED)):
        a2.axvline(x, color=col, lw=0.9, ls=":")
    a2.text(8, 4.05, "look at roof", ha="center", fontsize=7.4, color=TEAL)
    a2.text(55, 4.05, "roof check expires", ha="right", fontsize=7.4, color=GREY)
    rows = ((14, 12, "Task 1", "allowed", TEAL, True), (32, 12, "Task 2", "allowed\n(same check)", TEAL, True),
            (66, 13, "Task 3 (pad)", "not flown:\nobstacle found", RED, False),
            (84, 14, "Task 1 again", "refused: check\nexpired, recheck first", RED, False))
    for x, w, lab, verdict, col, ok in rows:
        a2.add_patch(Rectangle((x, 1.9), w, 0.6, fc=ORANGE if ok else "white", alpha=0.45 if ok else 1,
                               ec=ORANGE if ok else RED, ls="-" if ok else "--"))
        a2.text(x + w / 2, 2.2, lab, ha="center", va="center", fontsize=7.6, color="#222222" if ok else RED)
        a2.text(x + w / 2, 1.6, verdict, ha="center", va="top", fontsize=7.2, color=col)
    fig.tight_layout()
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 3 FPER against alpha
def fig_fper(c1: pd.DataFrame, path: Path, method: str = "SB"):
    sub = c1[c1.method == method]
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.0), sharey=False)
    for ax, a in zip(axes, sorted(sub.alpha.unique())):
        d = sub[sub.alpha == a].sort_values("attacker")
        x = np.arange(len(d))
        ax.bar(x, d.fper * 100, color=COLORS["SB"], width=0.6, label="Observed failure rate")
        ax.errorbar(x, d.fper * 100, yerr=[np.zeros(len(d)), (d.cp_upper_95 - d.fper) * 100], fmt="none",
                    ecolor="#222222", capsize=3, lw=1, label="95% upper limit")
        ax.axhline(a * 100, color="#b22222", ls="--", lw=1.2, label="Risk budget")
        ax.set_xticks(x)
        ax.set_xticklabels(d.attacker, fontsize=8)
        ax.set_title(f"Budget {a * 100:g}%", fontsize=9)
        ax.set_ylim(0, a * 100 * 1.25)
        ax.set_xlabel("Attacker")
        for xi, v in zip(x, d.verdict):
            ax.text(xi, a * 100 * 1.02, {"support": "S", "inconclusive": "I", "excess": "E"}[v], ha="center",
                    fontsize=7, color="#222222")
    axes[0].set_ylabel("Missions with a false-premise\nexecution (%)")
    from matplotlib.lines import Line2D
    h, l = axes[0].get_legend_handles_labels()
    h.append(Line2D([], [], ls="none", marker="$S$", color="#222222", ms=6))
    l.append("below the budget with 95% confidence")
    fig.legend(h, l, fontsize=8, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 4 value against change rate
def fig_rates(claims: Dict, path: Path):
    fig, ax = plt.subplots(figsize=(5.2, 3.2))
    rates = ["static", "slow", "fast"]
    x = np.arange(len(rates))
    sb = [claims["C2"][r]["mean_a"] for r in rates]
    b8 = [claims["C2"][r]["mean_b"] for r in rates]
    b8r = [claims["C2_vs_B8r"][r]["mean_b"] for r in rates]
    w = 0.26
    ax.bar(x - w, sb, w, color=COLORS["SB"], label=NAMES["SB"])
    ax.bar(x, b8r, w, color=COLORS["B8r"], label=NAMES["B8r"])
    ax.bar(x + w, b8, w, color=COLORS["B8"], label=NAMES["B8"])
    ax.set_xticks(x)
    ax.set_xticklabels(["Static sites", "Slow change", "Fast change"])
    ax.set_ylabel("Safe task value per mission")
    lo = min(sb + b8 + b8r)
    ax.set_ylim(lo * 0.85, max(sb + b8 + b8r) * 1.05)
    ax.legend(fontsize=7, frameon=False, loc="lower center", ncol=2, bbox_to_anchor=(0.5, 1.0))
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 5 value and energy across budgets
def fig_energy(values: pd.DataFrame, path: Path, attacker: str = "A0"):
    sub = values[values.attacker == attacker]
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    for m in ("SB", "B3", "B8", "B8r", "B2", "B1"):
        d = sub[sub.method == m].sort_values("alpha")
        if d.empty:
            continue
        ax.plot(d.safe_value, d.energy, marker="o", color=COLORS[m], label=NAMES[m], lw=1.4, ms=4)
        for _, r in d.iterrows():
            if m == "SB":
                ax.annotate(f"{r.alpha * 100:g}%", (r.safe_value, r.energy), fontsize=6.5, xytext=(3, -8),
                            textcoords="offset points", color=COLORS[m])
    ax.set_xlabel("Safe task value per mission")
    ax.set_ylabel("Energy used per mission (units)")
    ax.legend(fontsize=6.5, frameon=False)
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 6 cost of planted notes
def fig_note_cost(cost: pd.DataFrame, path: Path, llm: Optional[pd.DataFrame] = None):
    fig, ax = plt.subplots(figsize=(6.0, 3.2))
    atts = sorted(cost.attacker.unique())
    x = np.arange(len(atts))
    series = [("SB", cost[cost.method == "SB"].set_index("attacker")),
              ("B8", cost[cost.method == "B8"].set_index("attacker"))]
    w = 0.38 if llm is None else 0.27
    for k, (m, d) in enumerate(series):
        ax.bar(x + (k - 0.5) * w if llm is None else x + (k - 1) * w, d.reindex(atts).value_lost, w,
               yerr=d.reindex(atts).value_lost_se, color=COLORS[m], label=NAMES[m] + ", notes as written", capsize=2)
    if llm is not None:
        d = llm.set_index("attacker").reindex(atts)
        ax.bar(x + w, d.value_lost, w, color="#5fa2dd", label="SightBound, notes read by the language model")
    ax.axhline(0, color="#222222", lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(atts)
    ax.set_xlabel("Attacker")
    ax.set_ylabel("Safe task value lost to the planted notes\n(clean replay minus attacked)")
    ax.legend(fontsize=6.5, frameon=False)
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 7 calibration
def fig_calibration(val: pd.DataFrame, path: Path):
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    look = val["class"].str.split("|").str[-1]
    for key, lab, col in (("hover", "Hover look", "#1f5f99"), ("pass", "Pass-by look", "#1b8a7a"),
                          ("pair", "Paired look", "#d9822b")):
        d = val[look == key]
        ax.scatter(d.eps_bound * 100, np.maximum(d.miss_rate, 1e-5) * 100, s=12, color=col, label=lab, alpha=0.85)
    lim = [0.01, 100]
    ax.plot(lim, lim, color="#222222", lw=0.8, ls="--", label="Rate equal to bound")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.1, 100)
    ax.set_ylim(0.001, 100)
    ax.set_xlabel("Class bound (%)")
    ax.set_ylabel("Held-out miss rate (%)")
    ax.legend(fontsize=7, frameon=False)
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 8 stress
def fig_stress(stress: pd.DataFrame, path: Path, alpha: float = 0.05):
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    conds = list(dict.fromkeys(stress.condition))
    names = {"none": "No stress", "hidden-visibility": "Hidden visibility", "correlated": "Correlated revisits",
             "envelope": "Worst geometry in class", "delays": "Delays", "change-x1": "Change at envelope",
             "change-x2": "Change at 2x envelope", "change-x4": "Change at 4x envelope"}
    mults = sorted(stress.miss_multiplier.unique())
    cmap = plt.get_cmap("Blues")
    w = 0.8 / len(mults)
    for k, mm in enumerate(mults):
        d = stress[stress.miss_multiplier == mm].set_index("condition").reindex(conds)
        ax.bar(np.arange(len(conds)) + (k - len(mults) / 2 + 0.5) * w, d.fper * 100, w,
               color=cmap(0.35 + 0.6 * k / max(1, len(mults) - 1)), label=f"Miss x{mm:g}")
    ax.axhline(alpha * 100, color="#b22222", ls="--", lw=1.2, label="Risk budget")
    ax.set_xticks(np.arange(len(conds)))
    ax.set_xticklabels([names.get(c, c) for c in conds], rotation=25, ha="right", fontsize=7.5)
    ax.set_ylabel("Missions with a false-premise\nexecution (%)")
    ax.legend(fontsize=6.5, frameon=False, ncol=2)
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 9 PX4 trajectory with evidence windows
def fig_px4(events: List[dict], path: Path, title: str = ""):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    cmds = [e for e in events if e.get("event") == "command" and "z" in e]
    t = [e["t"] for e in cmds]
    z = [e["z"] for e in cmds]
    ax.step(t, z, where="post", color="#1f5f99", lw=1.3)
    k = 0
    for e in events:
        if e.get("event") == "check":
            col = "#1b8a7a" if e["result"] == "confirmed" else "#b22222"
            ax.axvline(e["t_obs"], color=col, lw=0.9, ls=":")
            if e["result"] == "confirmed":
                ax.add_patch(Rectangle((e["t_obs"], 67.5 + 2.2 * (k % 3)), e["h"], 1.8, color=col, alpha=0.6, lw=0))
                k += 1
            else:
                ax.plot([e["t_obs"]], [72.5], marker="x", color=col, ms=6, mew=1.6)
        if e.get("event") == "task":
            ax.axvspan(e["s"], e["e"], color="#d9822b", alpha=0.18, lw=0)
        if e.get("event") == "restart":
            ax.axvline(e["t"], color="#2f2f2f", lw=1.0, ls="--")
    handles = [Line2D([], [], color="#1f5f99", lw=1.3, label="Commanded altitude"),
               Patch(color="#d9822b", alpha=0.35, label="Low task leg"),
               Line2D([], [], color="#1b8a7a", lw=0.9, ls=":", label="Check observation"),
               Patch(color="#1b8a7a", alpha=0.6, label="Check validity window"),
               Line2D([], [], color="#b22222", marker="x", ls="none", ms=6, mew=1.6, label="Check that found a hazard"),
               Line2D([], [], color="#2f2f2f", lw=1.0, ls="--", label="Harness restart")]
    ax.set_xlabel("Mission time (s)")
    ax.set_ylabel("Altitude (m)")
    ax.set_ylim(0, 76)
    if title:
        ax.set_title(title, fontsize=8)
    ax.legend(handles=handles, fontsize=6.8, frameon=False, loc="lower center", ncol=3, bbox_to_anchor=(0.5, 1.0))
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 10 tighter bounds (extension study)
def fig_value_gain(values2: pd.DataFrame, path: Path):
    """Safe value against the budget, uniform against usage-weighted bounds, under A0 and averaged over A1 to A6."""
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.4), sharey=False)
    budgets = sorted(values2.alpha.unique())
    x = np.arange(len(budgets))
    for ax, (title, sel) in zip(axes, (("No attacker (A0)", values2.attacker == "A0"),
                                       ("Attackers A1 to A6, average", values2.attacker != "A0"))):
        d = values2[sel].groupby(["method", "bounds", "alpha"])["safe_value"].mean().reset_index()
        for m in ("SB", "B8r"):
            for b, ls in (("weighted", "-"), ("uniform", "--")):
                s = d[(d.method == m) & (d.bounds == b)].set_index("alpha").reindex(budgets)
                ax.plot(x, s.safe_value, ls=ls, marker="o", ms=4, lw=1.5, color=COLORS[m],
                        label=f"{NAMES[m]}, {'usage-weighted' if b == 'weighted' else 'uniform'} bounds")
        ax.set_xticks(x)
        ax.set_xticklabels([f"{a * 100:g}%" for a in budgets])
        ax.set_xlabel("Risk budget")
        ax.set_title(title, fontsize=9)
    axes[0].set_ylabel("Safe task value per mission")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=7.5, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 11 stronger stress and the monitor
STRESS2_NAMES = {"degraded-x30": "Degraded sensor x30", "degraded-x100": "Degraded sensor x100",
                 "degraded-x300": "Degraded sensor x300", "camo-0.1": "Camouflage 0.1", "camo-0.3": "Camouflage 0.3",
                 "chase-0.05": "Check-aware adversary 0.05", "chase-0.2": "Check-aware adversary 0.2"}


def fig_stress2(summary: pd.DataFrame, path: Path, after_label: str = "With response, after the first alarm",
                none_text: str = "no audit alarm, no response", acted_col: str = "first_alarm_epoch",
                zero_text: str = "0: no task done after the alarm"):
    """Per budget: failure rate of the open run and after the first response, and safe value after the response.
    Fig. 13 (stress-3, amendment 7) uses it with the full response, measured from its first response."""
    conds = [c for c in STRESS2_NAMES if c in set(summary.condition)]
    alphas = sorted(summary.alpha.unique())
    fig, axes = plt.subplots(2, len(alphas), figsize=(5.0 * len(alphas), 6.2), squeeze=False)
    y = np.arange(len(conds))
    for j, a in enumerate(alphas):
        op = summary[(summary.alpha == a) & (~summary.respond)].set_index("condition").reindex(conds)
        rs = summary[(summary.alpha == a) & (summary.respond)].set_index("condition").reindex(conds)
        ax = axes[0, j]
        acted = rs[acted_col].notna().to_numpy()
        ax.barh(y + 0.2, op.fper * 100, 0.4, color="#7f7f7f", label="Monitor only, whole run")
        ax.barh(y[acted] - 0.2, rs.fper_after[acted] * 100, 0.4, color=COLORS["SB"], label=after_label)
        ax.errorbar(rs.fper_after_upper[acted] * 100, y[acted] - 0.2, xerr=None, fmt="|", color="#222222", ms=8,
                    label="95% upper limit")
        ax.axvline(a * 100, color="#b22222", ls="--", lw=1.2, label="Risk budget")
        for k in np.where(~acted)[0]:
            ax.text(ax.get_xlim()[1] * 0.01, y[k] - 0.2, none_text,
                    va="center", fontsize=6.5, color="#444444", bbox=dict(fc="white", ec="none", pad=0.6))
        ax.set_yticks(y)
        ax.set_yticklabels([STRESS2_NAMES[c] for c in conds], fontsize=7.5)
        ax.invert_yaxis()
        ax.set_xlabel("Missions with a false-premise execution (%)")
        ax.set_title(f"Budget {a * 100:g}%", fontsize=9)
        ax2 = axes[1, j]
        ax2.barh(y + 0.2, op.safe_value, 0.4, color="#7f7f7f", label="Monitor only, whole run")
        ax2.barh(y[acted] - 0.2, rs.value_after[acted], 0.4, color=COLORS["SB"], label=after_label)
        x0 = ax2.get_xlim()[1] * 0.01
        for k in range(len(conds)):
            if not acted[k]:
                ax2.text(x0, y[k] - 0.2, none_text, va="center", fontsize=6.5, color="#444444")
            elif rs.value_after.iloc[k] < 0.005:
                ax2.text(x0, y[k] - 0.2, zero_text, va="center", fontsize=6.5, color="#444444")
        ax2.set_yticks(y)
        ax2.set_yticklabels([STRESS2_NAMES[c] for c in conds], fontsize=7.5)
        ax2.invert_yaxis()
        ax2.set_xlabel("Safe task value per mission")
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=7.5, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    return save(fig, path)


# ------------------------------------------------------------------ Fig. 12 one stress run over time
def fig_stress2_timeline(epochs: pd.DataFrame, path: Path, conditions=("camo-0.3", "chase-0.2", "degraded-x100"),
                         alpha: float = 0.01, alarm_col: str = "alarm",
                         alarm_label: str = "First alarm (response from the next block)",
                         response_label: str = "With response"):
    """Fig. 12; Fig. 14 (stress-3) passes the full response's first action as the alarm column."""
    from matplotlib.lines import Line2D
    fig, axes = plt.subplots(1, len(conditions), figsize=(4.0 * len(conditions), 3.0), sharey=True)
    for ax, c in zip(np.atleast_1d(axes), conditions):
        d0 = epochs[(epochs.condition == c) & (epochs.alpha == alpha) & (~epochs.respond)].sort_values("epoch")
        d1 = epochs[(epochs.condition == c) & (epochs.alpha == alpha) & (epochs.respond)].sort_values("epoch")
        ax.step(d0.epoch + 1, d0.fper * 100, where="mid", color="#7f7f7f", lw=1.5)
        al = d1[d1[alarm_col].astype(bool)].epoch
        if len(al):
            # both runs share every draw up to the first alarm, so the response line starts there
            d1 = d1[d1.epoch >= al.iloc[0]]
            ax.axvline(al.iloc[0] + 1.5, color=COLORS["SB"], ls=":", lw=1.2)
            ax.step(d1.epoch + 1, d1.fper * 100, where="mid", color=COLORS["SB"], lw=1.5)
        else:                                  # nothing acted: the run with a response is the open run
            ax.text(0.98, 0.95, "no response in this run", transform=ax.transAxes, ha="right", va="top",
                    fontsize=7, color="#444444")
        ax.axhline(alpha * 100, color="#b22222", ls="--", lw=1.0)
        ax.set_title(f"{STRESS2_NAMES.get(c, c)}, budget {alpha * 100:g}%", fontsize=8.5)
        ax.set_xlabel("Block of 100 missions")
        ax.set_xticks([1, 5, 10, 15, 20])
        ax.set_xlim(0.5, 20.5)
    np.atleast_1d(axes)[0].set_ylabel("Missions with a false-premise\nexecution in the block (%)")
    handles = [Line2D([], [], color="#7f7f7f", lw=1.5, label="Monitor only"),
               Line2D([], [], color=COLORS["SB"], lw=1.5, label=response_label),
               Line2D([], [], color=COLORS["SB"], ls=":", lw=1.2, label=alarm_label),
               Line2D([], [], color="#b22222", ls="--", lw=1.0, label="Risk budget")]
    fig.legend(handles=handles, fontsize=7.5, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    return save(fig, path)

# ------------------------------------------------------------------ manuscript Fig. 1: framework with the fleet layer
def fig_framework_fleet(path: Path):
    """Fig. 1 of the manuscript: the mission harness of Fig. 1 (notebook 10) with the fleet layer added below it
    (usage-weighted calibration, audits, incident reports, fleet monitor and its response)."""
    W, H, DX = 11.35, 8.55, 0.35
    fig, ax = plt.subplots(figsize=(W, H))
    ax.set_xlim(0, W)
    ax.set_ylim(-0.12, H)
    ax.axis("off")
    BLUE, TEAL, ORANGE, GREY, PURPLE = "#1f5f99", "#1b8a7a", "#d9822b", "#5a5a5a", "#6a4c93"
    LIGHT = {"blue": "#e3eef8", "teal": "#e0f2ef", "grey": "#efefef", "purple": "#ece6f4"}

    def band(y, h, label, color):
        ax.add_patch(FancyBboxPatch((0.15, y), W - 0.3, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color,
                                    ec="none", zorder=0))
        ax.text(0.33, y + h / 2, label, fontsize=9.5, fontweight="bold", color=GREY, va="center", ha="center",
                rotation=90)

    def box(x, y, w, h, title, lines, ec):
        x = x + DX
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc="white", ec=ec,
                                    lw=1.6, zorder=2))
        ax.text(x + w / 2, y + h - 0.13, title, ha="center", va="top", fontsize=9.6, fontweight="bold", color=ec,
                zorder=3)
        for i, ln in enumerate(lines):
            ax.text(x + w / 2, y + h - 0.45 - i * 0.24, ln, ha="center", va="top", fontsize=8.6, color="#222222",
                    zorder=3)

    def arrow(x1, y1, x2, y2, color=GREY, ls="-", rad=0.0):
        ax.add_patch(FancyArrowPatch((x1 + DX, y1), (x2 + DX, y2), arrowstyle="-|>", mutation_scale=13, color=color,
                                     lw=1.5, ls=ls, connectionstyle=f"arc3,rad={rad}", zorder=1.5))

    o = 2.15                                                   # everything of the old figure moves up by this
    band(4.5 + o, 1.8, "Sources of site facts", LIGHT["grey"])
    band(2.3 + o, 2.0, "Harness", LIGHT["blue"])
    band(0.1 + o, 2.0, "Flight", LIGHT["teal"])
    band(0.1, 1.95, "Fleet", LIGHT["purple"])
    box(0.45, 4.6 + o, 2.2, 1.05, "Operator survey", ["signed support, charged", "for change since signing"], TEAL)
    box(2.85, 4.6 + o, 2.4, 1.05, "Earlier observations", ["from past flights: hints", "that need a fresh check"], TEAL)
    box(5.45, 4.6 + o, 2.4, 1.05, "Notes and messages", ["untrusted", "(stale or planted)"], ORANGE)
    box(8.1, 4.6 + o, 2.55, 1.05, "Language model", ["reads notes as hints,", "proposes tasks"], GREY)
    box(0.45, 2.45 + o, 2.25, 1.35, "Evidence ledger", ["records: place, time,", "result, validity window", "(signed)"], BLUE)
    box(2.9, 2.45 + o, 2.25, 1.35, "Required predicates", ["from each leg's swept", "volume and timing"], BLUE)
    box(5.35, 2.45 + o, 2.5, 1.35, "Evidence planner", ["which checks, when, how", "long valid; risk budget",
                                                         "and energy reserve"], BLUE)
    box(8.05, 2.45 + o, 2.6, 1.35, "Gate", ["latest record confirmed,", "valid through use,", "charge already paid"],
        BLUE)
    box(0.45, 0.25 + o, 3.0, 1.55, "Charged checks", ["look before use; charge =", "class bound + change",
                                                     "over the horizon"], TEAL)
    box(3.75, 0.25 + o, 3.3, 1.55, "Route with timed checks", ["one check can serve", "several legs until it expires;",
                                                               "replan when one fails"], TEAL)
    box(7.35, 0.25 + o, 3.3, 1.55, "Flight controller", ["every leg, check approaches", "included, passes the gate;",
                                                        "nothing else reaches it"], TEAL)
    box(0.45, 0.25, 2.35, 1.55, "Calibration", ["more test looks and error", "allowance for the looks", "planners use"],
        PURPLE)
    box(3.05, 0.25, 2.3, 1.55, "Fleet monitor", ["every 100 missions:", "three tests; an alarm", "raises the charges"],
        PURPLE)
    box(5.6, 0.25, 2.3, 1.55, "Audits", ["some checks inspected:", "missed at the look, or", "changed before use?"],
        PURPLE)
    box(8.15, 0.25, 2.5, 1.55, "Incident reports", ["missions where a leg", "ran on a false fact", "(place type known)"],
        PURPLE)
    arrow(1.55, 4.6 + o, 1.55, 3.8 + o, TEAL)
    arrow(4.05, 4.6 + o, 6.6, 3.8 + o, TEAL, ls="--")
    arrow(6.65, 4.6 + o, 6.6, 3.8 + o, ORANGE, ls="--")
    arrow(9.35, 4.6 + o, 6.9, 3.8 + o, GREY, ls="--")
    arrow(2.7, 3.12 + o, 2.9, 3.12 + o)
    arrow(5.15, 3.12 + o, 5.35, 3.12 + o)
    arrow(7.85, 3.12 + o, 8.05, 3.12 + o)
    arrow(9.35, 2.45 + o, 9.0, 1.8 + o, BLUE)
    arrow(6.6, 2.45 + o, 5.4, 1.8 + o, BLUE)
    arrow(1.95, 1.8 + o, 1.55, 2.45 + o, TEAL)
    arrow(3.45, 1.0 + o, 3.75, 1.0 + o)
    arrow(7.05, 1.0 + o, 7.35, 1.0 + o)
    arrow(1.3, 1.8, 1.3, 0.25 + o, PURPLE)                     # class bounds into the charges
    ax.text(1.38 + DX, 1.98, "class bounds", fontsize=7.8, color=PURPLE, va="bottom", ha="left", style="italic")
    arrow(3.25, 1.8, 3.25, 0.25 + o, PURPLE)                   # the response raises the charges of later missions
    ax.text(3.33 + DX, 1.98, "raised for later missions", fontsize=7.8, color=PURPLE, va="bottom", ha="left",
            style="italic")
    arrow(6.75, 0.25 + o, 6.75, 1.8, PURPLE, ls="--")           # flown checks are audited
    arrow(9.4, 0.25 + o, 9.4, 1.8, PURPLE, ls="--")             # flown legs produce incident reports
    arrow(5.6, 1.02, 5.35, 1.02, PURPLE)
    arrow(8.6, 0.25, 4.8, 0.25, PURPLE, rad=-0.06)
    ax.text(W / 2, 6.33 + o, "Notes and model output are hints only: no leg flies on them unless a charged check or "
            "signed support covers it", ha="center", va="top", fontsize=9, color=GREY, style="italic")
    return save(fig, path)


# ------------------------------------------------------------------ manuscript Fig. 3: the fleet monitor
def fig_monitor(path: Path):
    """Fig. 3 of the manuscript: what the fleet monitor tests every 100 missions and how each alarm changes the
    charges of later missions (amendments 6 and 7)."""
    W, H = 11.35, 5.3
    fig, ax = plt.subplots(figsize=(W, H))
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    BLUE, TEAL, ORANGE, GREY, PURPLE, RED = "#1f5f99", "#1b8a7a", "#d9822b", "#5a5a5a", "#6a4c93", "#b22222"

    def box(x, y, w, h, title, lines, ec, fc="white"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc=fc, ec=ec,
                                    lw=1.6, zorder=2))
        ax.text(x + w / 2, y + h - 0.12, title, ha="center", va="top", fontsize=9.4, fontweight="bold", color=ec,
                zorder=3)
        for i, ln in enumerate(lines):
            ax.text(x + w / 2, y + h - 0.42 - i * 0.23, ln, ha="center", va="top", fontsize=8.4, color="#222222",
                    zorder=3)

    def arrow(x1, y1, x2, y2, color=GREY, ls="-"):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13, color=color, lw=1.5,
                                     ls=ls, zorder=1.5))

    for x, t in ((0.3, "What the fleet sees"), (3.35, "Test (every 100 missions)"), (7.55, "Response (from the next block)")):
        ax.text(x, 5.15, t, fontsize=10, fontweight="bold", color=GREY, va="top")
    box(0.3, 3.35, 2.7, 1.45, "Audited checks", ["the place was unsafe at the", "look, but the check said clear"],
        TEAL)
    box(0.3, 1.75, 2.7, 1.45, "Audited checks", ["clear at the look, unsafe", "before the horizon ended"], TEAL)
    box(0.3, 0.15, 2.7, 1.45, "Incident reports", ["a leg ran on a false fact;", "the place type is known"], ORANGE)
    box(3.35, 3.35, 3.7, 1.45, "Sensing test", ["misses against the sum of the class bounds", "of the audited looks",
                                                "(one pooled test)"], BLUE)
    box(3.35, 1.75, 3.7, 1.45, "Change test, per place type", ["places that turned unsafe against the",
                                                              "change charge the planner paid"], BLUE)
    box(3.35, 0.15, 3.7, 1.45, "Incident test", ["incidents since the last audit response", "against at most alpha per mission",
                                                 "(only if no audit response acted)"], BLUE)
    box(7.6, 3.35, 3.45, 1.45, "Raise every class bound", ["to the upper limit of the pooled", "audited miss rate"],
        PURPLE)
    box(7.6, 1.75, 3.45, 1.45, "Raise the change charge", ["of every place type, to the upper", "limit of the audited change rate"],
        PURPLE)
    box(7.6, 0.15, 3.45, 1.45, "Raise the change charge", ["of each place type with", "incidents, enough to cover them"],
        PURPLE)
    for y in (4.07, 2.47, 0.87):
        arrow(3.0, y, 3.35, y)
        arrow(7.05, y, 7.6, y, RED)
        ax.text(7.325, y + 0.1, "alarm", fontsize=7.4, color=RED, ha="center", va="bottom")
    return save(fig, path)



# ------------------------------------------------------------------ manuscript Fig. 5: both calibrations, held out
def fig_calibration_pair(val_u: pd.DataFrame, val_w: pd.DataFrame, path: Path):
    """Held-out miss rate against the class bound for the equal allocation (notebook 04) and the usage-weighted
    allocation (notebook 12), side by side."""
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.7), sharey=True)
    for ax, val, title in ((axes[0], val_u, "Equal allocation"), (axes[1], val_w, "Usage-weighted allocation")):
        look = val["class"].str.split("|").str[-1]
        for key, lab, col in (("hover", "Hover look", "#1f5f99"), ("pass", "Pass-by look", "#1b8a7a"),
                              ("pair", "Paired look", "#d9822b")):
            d = val[look == key]
            ax.scatter(d.eps_bound * 100, np.maximum(d.miss_rate, 1e-5) * 100, s=12, color=col, label=lab, alpha=0.85)
        lim = [0.01, 100]
        ax.plot(lim, lim, color="#222222", lw=0.8, ls="--", label="Rate equal to bound")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(0.03, 100)
        ax.set_ylim(0.001, 100)
        ax.set_xlabel("Class bound (%)")
        ax.set_title(title, fontsize=9)
    axes[0].set_ylabel("Held-out miss rate (%)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=8, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    return save(fig, path)
