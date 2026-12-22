"""Experiment 4: which SKY130 inverter style gives the lowest block power at a required clock rate?

Leakage x delay ranks gates as if leakage and speed were worth the same. An always-on block
instead has a fixed clock rate f to meet. For each f the right gate is the one with the
lowest total power among those fast enough:

    f_max = 1 / (D * t_stage)                           (critical path of D FO4 stages)
    P(f)  = N * (P_leak + alpha * E_sw * f)             (if f <= f_max, else not usable)

t_stage, P_leak and E_sw (switching energy of one FO4 gate event, including short-circuit
current) come from flsl_k.py. N, D and alpha default to the block used in the paper-
reproduction (repro/results/system.json: the 8-tap FIR as ~20,600 equivalent inverters,
134 FO4 stages deep, activity 0.22); smaller blocks are shown as a sensitivity check.

    python3 fclk.py results_tied_e.json [more.json ...]   -> fclk.png, fclk.json
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SYS = json.load(open(os.path.join(HERE, "..", "repro", "results", "system.json")))["cal"]
N, D, ALPHA = SYS["n_inv_eq"], SYS["logic_depth_fo4"], SYS["activity"]
F = np.logspace(-3, 9, 1201)


# FLSL switching energy is measured by subtracting leakage over a window of seconds; for most
# FLSL cases that leakage (10-100s of pJ) dwarfs the switching energy and the difference is
# not resolved (negative or inconsistent values). Only the cases below resolved cleanly; the rest
# use an estimate (1.2 V k = 1 value scaled by VDD^2, x2 for k = 2), and the winner bands are
# recomputed with FLSL energy forced to 0 and to 20 pJ (above every magnitude seen) to show the
# result does not depend on it.
E_RESOLVED = {(1, 1.2), (1, 0.6)}


def load(files):
    rows = []
    for fn in files:
        for d in json.load(open(os.path.join(HERE, fn))):
            d.setdefault("wells", "tied")
            if not (d["functional"] and d["k"] <= 2):
                continue
            d["energy_measured"] = d["k"] == 0 or (d["k"], d["vdd"]) in E_RESOLVED
            if not d["energy_measured"]:
                d["energy"] = 113e-15 * (d["vdd"] / 1.2) ** 2 * (2 if d["k"] == 2 else 1)
            rows.append(d)
    return rows


def name(d):
    style = "CMOS" if d["k"] == 0 else f"FLSL k={d['k']}" + ("" if d["wells"] == "tied" else f" ({d['wells']})")
    return f"{style}, {d['vdd']:g} V"


def block_power(d, f, n=N, depth=D, alpha=ALPHA, e_flsl=None):
    fmax = 1.0 / (depth * d["delay"])
    e = d["energy"] if (d["k"] == 0 or e_flsl is None) else e_flsl
    p = n * (d["total"] + alpha * e * f)
    return np.where(f <= fmax, p, np.nan), fmax


def envelope(rows, **kw):
    P = np.array([block_power(d, F, **kw)[0] for d in rows])
    Pm = np.where(np.isnan(P), np.inf, P)
    best = np.argmin(Pm, axis=0)
    ok = np.isfinite(Pm.min(axis=0))
    return P, best, ok


def bands(rows, best, ok):
    out, cur, start = [], None, None
    for i, f in enumerate(F):
        lab = name(rows[best[i]]) if ok[i] else None
        if lab != cur:
            if cur is not None:
                out.append((cur, start, F[i - 1]))
            cur, start = lab, f
    if cur is not None:
        out.append((cur, start, F[-1]))
    return out


def main():
    files = sys.argv[1:] or ["results_tied_e.json"]
    rows = load(files)
    res = {"block": dict(N=N, D=D, alpha=ALPHA), "configs": [], "winners": {}}
    for d in rows:
        _, fmax = block_power(d, F[:1])
        res["configs"].append(dict(name=name(d), wells=d["wells"], k=d["k"], vdd=d["vdd"], leak_W=d["total"],
                                   delay_s=d["delay"], energy_J=d["energy"],
                                   energy_measured=d["energy_measured"], fmax_Hz=fmax,
                                   P_block_idle_W=N * d["total"]))
    for lab, kw in (("this block (D=134, alpha=0.22)", {}), ("shallow block (D=20)", dict(depth=20)),
                    ("quiet block (alpha=0.01)", dict(alpha=0.01)),
                    ("FLSL switching energy = 0", dict(e_flsl=0.0)),
                    ("FLSL switching energy = 20 pJ", dict(e_flsl=20e-12))):
        _, best, ok = envelope(rows, **kw)
        res["winners"][lab] = [dict(config=c, f_from=a, f_to=b) for c, a, b in bands(rows, best, ok)]
    json.dump(res, open(os.path.join(HERE, "fclk.json"), "w"), indent=1)
    for lab, bl in res["winners"].items():
        print(lab)
        for b in bl:
            print(f"   {b['f_from']:9.3g} – {b['f_to']:9.3g} Hz : {b['config']}")

    # ------------------------------------------------------------------ figure
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                         "axes.axisbelow": True, "axes.edgecolor": INK2, "xtick.color": INK2,
                         "ytick.color": INK2, "legend.frameon": False, "axes.titlesize": 10.5,
                         "axes.titleweight": "bold", "axes.titlelocation": "left", "figure.dpi": 150,
                         "savefig.bbox": "tight"})
    # colour = style (validated categorical slots), line style = supply
    COL = {"CMOS": "#2a78d6", "FLSL k=1": "#e8590c", "FLSL k=2": "#1f9e75"}
    LS = {1.8: "-", 1.2: "--", 0.9: "-.", 0.6: ":"}
    P, best, ok = envelope(rows)
    from matplotlib.lines import Line2D
    fig, (ax, axb) = plt.subplots(2, 1, figsize=(10, 7.6), height_ratios=[3.2, 1.5])
    for d, p in zip(rows, P):
        style = name(d).split(",")[0]
        ax.loglog(F, p, color=COL.get(style, INK2), ls=LS.get(d["vdd"], "-"), lw=1.6, alpha=0.9)
        fm = 1.0 / (D * d["delay"])
        if fm < F[-1]:
            ax.plot(fm, block_power(d, np.array([fm]))[0][0], "o", color=COL.get(style, INK2), ms=5)
    env = np.where(ok, np.nanmin(np.where(np.isnan(P), np.inf, P), axis=0), np.nan)
    ax.loglog(F, env, color=INK, lw=6, alpha=0.15, zorder=0)
    ax.set_ylabel("Block power [W]")
    ax.set_xlabel("Required clock frequency [Hz]")
    ax.set_title(f"(a) Power of an always-on block vs required clock  (N = {N:,.0f} gates, "
                 f"{D:.0f} FO4 deep, activity {ALPHA:.2f})")
    h1 = [Line2D([], [], color=c, lw=2.2, label=k) for k, c in COL.items()]
    h2 = [Line2D([], [], color=INK2, ls=l, lw=1.6, label=f"{v} V") for v, l in LS.items()]
    h3 = [Line2D([], [], color=INK, lw=6, alpha=0.15, label="lowest power"),
          Line2D([], [], color=INK2, marker="o", ls="", label="f_max (line ends)")]
    l1 = ax.legend(handles=h1 + h3, loc="upper left", fontsize=8)
    ax.add_artist(l1)
    ax.legend(handles=h2, loc="upper left", bbox_to_anchor=(0.22, 1.0), fontsize=8, title="V_DD",
              title_fontsize=8)
    ax.set_xlim(F[0], F[-1])
    ax.set_ylim(1e-11, 1e-1)
    ROWS = (("this block", {}), ("20 FO4 deep", dict(depth=20)), ("activity 0.01", dict(alpha=0.01)),
            ("FLSL E = 0", dict(e_flsl=0.0)), ("FLSL E = 20 pJ", dict(e_flsl=20e-12)))
    for yi, (lab, kw) in enumerate(ROWS):
        _, b2, ok2 = envelope(rows, **kw)
        for c, a_, bnd in bands(rows, b2, ok2):
            style = c.split(",")[0]
            axb.barh(yi, bnd - a_, left=a_, color=COL.get(style, INK2), height=0.66,
                     edgecolor="white", linewidth=1.5)
            if np.log10(bnd / a_) > 1.2:
                axb.text(np.sqrt(a_ * bnd), yi, c, ha="center", va="center", color="white", fontsize=7.6,
                         fontweight="bold")
    axb.set_xscale("log")
    axb.set_xlim(F[0], F[-1])
    axb.set_yticks(range(len(ROWS)), [r[0] for r in ROWS])
    axb.invert_yaxis()
    axb.grid(axis="y", visible=False)
    axb.set_title("(b) Lowest-power choice by required clock (sensitivity rows below the first)")
    axb.set_xlabel("Required clock frequency [Hz]")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fclk.png"))
    print(os.path.join(HERE, "fclk.png"))


if __name__ == "__main__":
    main()
