"""Experiment 2 figure: logic levels along a k = 1 chain, standard (tied) vs isolated-well guards.

    python3 plot_wells.py   (reads wells_check.json, results_k.json) -> wells.png
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def fmt(w):
    for unit, sc in (("nW", 1e-9), ("pW", 1e-12), ("fW", 1e-15)):
        if w >= sc:
            return f"{w/sc:.3g} {unit}"
    return f"{w:.2g} W"

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "wells_check.json")))
K = {d["vdd"]: d["total"] for d in json.load(open(os.path.join(HERE, "results_k.json"))) if d["k"] == 0}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True,
                     "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "legend.frameon": False,
                     "axes.titlesize": 10.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "figure.dpi": 150, "savefig.bbox": "tight"})
COL = {"tied": "#2a78d6", "iso": "#e8590c"}
LAB = {"tied": "standard FLSL (guard bodies on the rails)", "iso": "isolated wells (guard body = its source)"}
fig, axs = plt.subplots(1, 3, figsize=(12, 3.8), width_ratios=[1, 1, 0.9])
for ax, v in zip(axs[:2], (1.8, 0.9)):
    for w in ("tied", "iso"):
        d = next(x for x in R if x["vdd"] == v and x["wells"] == w)
        lv = np.array(d["levels"])[:-1]  # last stage is unloaded
        ax.plot(range(len(lv)), lv, "-o", color=COL[w], ms=4, lw=1.8, label=LAB[w])
        ax.text(len(lv) - 0.6, lv[-2] if w == "iso" else lv[-1] - 0.04 * v,
                fmt(d["P_gate"]) + "/gate",
                color=COL[w], fontsize=8.5, va="center")
    ax.set_ylim(-0.05 * v, 1.05 * v)
    ax.set_xlim(-0.5, 19.5)
    ax.set_xlabel("Stage")
    ax.set_ylabel("Node voltage [V]")
    ax.set_title(f"({'ab'[ax is axs[1]]}) V_DD = {v} V: output of each stage")
axs[0].legend(loc="upper right", fontsize=8)
# (c) leakage per gate: CMOS, standard FLSL, isolated FLSL
ax = axs[2]
labels, vals, cols = [], [], []
for v in (1.8, 0.9):
    t = next(x for x in R if x["vdd"] == v and x["wells"] == "tied")["P_gate"]
    i = next(x for x in R if x["vdd"] == v and x["wells"] == "iso")["P_gate"]
    for lab, val, c in ((f"CMOS\n{v} V", K[v], "#9aa0a6"), (f"FLSL\n{v} V", t, COL["tied"]),
                        (f"FLSL iso\n{v} V", i, COL["iso"])):
        labels.append(lab); vals.append(val); cols.append(c)
x = np.arange(len(vals)) + np.repeat([0, 0.6], 3)
ax.bar(x, vals, color=cols, width=0.72, edgecolor="white", linewidth=2)
ax.set_yscale("log")
ax.set_xticks(x, labels, fontsize=7.8)
for xi, vi in zip(x, vals):
    ax.text(xi, vi * 1.4, fmt(vi), ha="center", fontsize=7.6)
ax.set_ylabel("Leakage per gate [W]")
ax.set_title("(c) Leakage per gate")
ax.grid(axis="x", visible=False)
fig.tight_layout()
fig.savefig(os.path.join(HERE, "wells.png"))
print("wells.png")
