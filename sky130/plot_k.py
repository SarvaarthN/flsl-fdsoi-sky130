"""Plot the SKY130 FLSL guard-count sweep (results_k.json -> flsl_k_sweep.png)."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "results_k.json")))
VDDS = sorted({d["vdd"] for d in D}, reverse=True)
SHADE = {1.8: "#0b4a94", 1.2: "#257de0", 0.9: "#9cc3f0"}
INK, INK2, GRID, ORANGE = "#191919", "#666666", "#e6e6e6", "#f47230"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True,
                     "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "lines.linewidth": 2,
                     "legend.frameon": False, "axes.titlesize": 10.5, "axes.titleweight": "bold",
                     "axes.titlelocation": "left", "figure.dpi": 150, "savefig.bbox": "tight"})


def series(v, key):
    rows = sorted([d for d in D if d["vdd"] == v], key=lambda d: d["k"])
    k = np.array([d["k"] for d in rows])
    if key == "ldp":
        y = np.array([d["total"] * d["delay"] for d in rows])
    else:
        y = np.array([d[key] for d in rows], dtype=float)
    ok = np.array([d["functional"] for d in rows])
    return k, y, ok, rows


fig, axs = plt.subplots(2, 2, figsize=(10.5, 7.2))
(aL, aD), (aP, aC) = axs
for v in VDDS:
    c = SHADE.get(v, INK2)
    k, y, ok, rows = series(v, "total")
    aL.semilogy(k, y, color=c, marker="o", ms=6, label=f"V_DD = {v} V")
    aL.plot(k[~ok], y[~ok], "x", color=ORANGE, ms=11, mew=2.5)
    for key, ax, sc in (("delay", aD, 1.0), ("ldp", aP, 1.0)):
        k2, y2, ok2, _ = series(v, key)
        m = ok2 & np.isfinite(y2)
        ax.semilogy(k2[m], y2[m] * sc, color=c, marker="o", ms=6, label=f"V_DD = {v} V")
        if key == "ldp" and m.any():
            i = np.nanargmin(np.where(m, y2, np.nan))
            ax.plot(k2[i], y2[i], "o", ms=15, mfc="none", mec=ORANGE, mew=2)
            fl = m & (k2 >= 1)
            if fl.any():
                j = np.nanargmin(np.where(fl, y2, np.nan))
                ax.plot(k2[j], y2[j], "s", ms=14, mfc="none", mec=ORANGE, mew=1.5, ls="")

# step ratios on the leakage curve at the highest supply
k, y, ok, rows = series(VDDS[0], "total")
for i in range(len(k) - 1):
    r = y[i] / y[i + 1]
    aL.annotate(f"÷{r:.3g}", ((k[i] + k[i + 1]) / 2, np.sqrt(y[i] * y[i + 1])), ha="center", va="bottom",
                fontsize=8.5, color=INK, xytext=(14, 4), textcoords="offset points")
aL.set_title("(a) Leakage power per inverter")
aL.set_ylabel("Leakage [W]")
aL.legend(fontsize=8.5)
aL.text(0.98, 0.62, "× = no logic swing\n(chain cannot hold levels)", transform=aL.transAxes, ha="right", va="top",
        fontsize=8, color=INK2)
aD.set_title("(b) FO4 delay (from idle steady state)")
aD.set_ylabel("Delay [s]")
aP.set_title("(c) Leakage × delay")
aP.set_ylabel("Leakage × delay [J]")
aP.text(0.02, 0.97, "○ lowest overall   □ lowest among k ≥ 1", transform=aP.transAxes, va="top", fontsize=8, color=INK2)

# composition at highest supply
v = VDDS[0]
_, _, ok, rows = series(v, "total")
ch = np.array([r["channel"] / r["total"] * 100 for r in rows])
bt = 100 - ch
kk = np.array([r["k"] for r in rows])
aC.bar(kk, ch, 0.55, color="#257de0", label="Subthreshold (channel)", edgecolor="white", linewidth=1.5)
aC.bar(kk, bt, 0.55, bottom=ch, color=ORANGE, label="GIDL + junction (band-to-band)", edgecolor="white", linewidth=1.5)
for x, r in zip(kk, rows):
    aC.text(x, 101.5, f"{r['total']*1e12:.3g} pW", ha="center", fontsize=8.5, fontweight="bold", color=INK)
aC.set_ylim(0, 128)
aC.set_title(f"(d) What is left at {v} V")
aC.set_ylabel("Share of leakage [%]")
aC.legend(fontsize=8, loc="upper center", ncol=2)
aC.grid(axis="x", visible=False)
for a in axs.flat:
    a.set_xticks(range(4))
    a.set_xlabel("Guards per path k  (k = 0: dual-rail CMOS, k = 1: standard FLSL)")
fig.suptitle("FLSL inverter in SKY130 (TT, 25 °C, all devices 0.42/0.15 µm): sweeping the number of header/footer guards",
             x=0.01, ha="left", fontsize=11, fontweight="bold")
fig.tight_layout()
fig.savefig(os.path.join(HERE, "flsl_k_sweep.png"))
print("saved")
