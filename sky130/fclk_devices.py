"""Lowest block power at a required clock, redone with the device-choice variants of guard_speed.py.

Same block model as fclk.py (N = 20,565 gates, 134 FO4 deep, activity 0.22). Compared styles:
FLSL k = 1 with standard devices (base), LVT guards, all-LVT, native-Vt headers, native headers +
LVT footers/core, and CMOS with standard and with LVT devices (a fair rival once LVT is allowed).

Switching energy: used as measured when it resolved (positive and below 1 pJ with a run window
under 10 ms); otherwise the 1.2 V standard-FLSL value (113 fJ) scaled by VDD^2. The FLSL-energy
sensitivity rows (0 and 20 pJ) show the bands do not depend on it.

    python3 fclk_devices.py   -> fclk_devices.png, fclk_devices.json
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import fclk

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP = {"base": "FLSL std", "lvt_guard": "FLSL LVT guards", "lvt_all": "FLSL all-LVT", "nat_head": "FLSL native hdr",
        "nat_head_lvt": "FLSL native hdr + LVT", "cmos": "CMOS std", "cmos_lvt": "CMOS LVT"}
COL = {"FLSL std": "#e8590c", "FLSL LVT guards": "#c9a227", "FLSL all-LVT": "#8a5cd1", "FLSL native hdr": "#999999",
       "FLSL native hdr + LVT": "#1f9e75", "CMOS std": "#2a78d6", "CMOS LVT": "#0b3d91"}


def load():
    rows = []
    for d in json.load(open(os.path.join(HERE, "guard_speed.json"))):
        if d["variant"] not in KEEP or not d["functional"]:
            continue
        d["style"] = KEEP[d["variant"]]
        d["total"] = d["leak"]
        win = d["delay"] * 18 * 3
        d["energy_measured"] = d["k"] == 0 or (0 < d["energy"] < 1e-12 and win < 10e-3)
        if not d["energy_measured"]:
            d["energy"] = 113e-15 * (d["vdd"] / 1.2) ** 2
        rows.append(d)
    return rows


fclk.name = lambda d: f"{d['style']}, {d['vdd']:g} V"


def main():
    rows = load()
    F = fclk.F
    res = {"block": dict(N=fclk.N, D=fclk.D, alpha=fclk.ALPHA), "configs": [], "winners": {}}
    for d in rows:
        _, fmax = fclk.block_power(d, F[:1])
        res["configs"].append(dict(name=fclk.name(d), variant=d["variant"], vdd=d["vdd"], leak_W=d["total"],
                                   delay_s=d["delay"], energy_J=d["energy"], energy_measured=d["energy_measured"],
                                   fmax_Hz=fmax, P_block_idle_W=fclk.N * d["total"]))
    ROWS = (("this block", {}), ("20 FO4 deep", dict(depth=20)), ("activity 0.01", dict(alpha=0.01)),
            ("FLSL E = 0", dict(e_flsl=0.0)), ("FLSL E = 20 pJ", dict(e_flsl=20e-12)))
    for lab, kw in ROWS:
        _, best, ok = fclk.envelope(rows, **kw)
        res["winners"][lab] = [dict(config=c, f_from=a, f_to=b) for c, a, b in fclk.bands(rows, best, ok)]
    json.dump(res, open(os.path.join(HERE, "fclk_devices.json"), "w"), indent=1)
    for c in sorted(res["configs"], key=lambda c: c["fmax_Hz"]):
        print(f"  {c['name']:28s} idle {c['P_block_idle_W']:9.3g} W  f_max {c['fmax_Hz']:9.3g} Hz  "
              f"E {c['energy_J']*1e15:7.3g} fJ{'' if c['energy_measured'] else ' (est.)'}")
    for lab, bl in res["winners"].items():
        print(lab)
        for b in bl:
            print(f"   {b['f_from']:9.3g} – {b['f_to']:9.3g} Hz : {b['config']}")

    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                         "axes.axisbelow": True, "axes.edgecolor": INK2, "xtick.color": INK2,
                         "ytick.color": INK2, "legend.frameon": False, "axes.titlesize": 10.5,
                         "axes.titleweight": "bold", "axes.titlelocation": "left", "figure.dpi": 150,
                         "savefig.bbox": "tight"})
    LS = {1.8: "-", 1.2: "--", 0.9: "-.", 0.6: ":"}
    from matplotlib.lines import Line2D
    P, best, ok = fclk.envelope(rows)
    fig, (ax, axb) = plt.subplots(2, 1, figsize=(10, 7.8), height_ratios=[3.2, 1.5])
    for d, p in zip(rows, P):
        ax.loglog(F, p, color=COL[d["style"]], ls=LS[d["vdd"]], lw=1.6, alpha=0.9)
        fm = 1.0 / (fclk.D * d["delay"])
        if fm < F[-1]:
            ax.plot(fm, fclk.block_power(d, np.array([fm]))[0][0], "o", color=COL[d["style"]], ms=5)
    env = np.where(ok, np.nanmin(np.where(np.isnan(P), np.inf, P), axis=0), np.nan)
    ax.loglog(F, env, color=INK, lw=6, alpha=0.15, zorder=0)
    ax.set_ylabel("Block power [W]")
    ax.set_xlabel("Required clock frequency [Hz]")
    ax.set_title(f"(a) Block power vs required clock, with device choice  (N = {fclk.N:,.0f}, "
                 f"{fclk.D:.0f} FO4 deep, activity {fclk.ALPHA:.2f})")
    h1 = [Line2D([], [], color=c, lw=2.2, label=k) for k, c in COL.items()]
    h3 = [Line2D([], [], color=INK, lw=6, alpha=0.15, label="lowest power"),
          Line2D([], [], color=INK2, marker="o", ls="", label="f_max (line ends)")]
    h2 = [Line2D([], [], color=INK2, ls=l, lw=1.6, label=f"{v} V") for v, l in LS.items()]
    l1 = ax.legend(handles=h1 + h3, loc="upper left", fontsize=7.8)
    ax.add_artist(l1)
    ax.legend(handles=h2, loc="upper left", bbox_to_anchor=(0.25, 1.0), fontsize=8, title="V_DD", title_fontsize=8)
    ax.set_xlim(F[0], F[-1])
    ax.set_ylim(1e-11, 1e0)
    for yi, (lab, kw) in enumerate(ROWS):
        _, b2, ok2 = fclk.envelope(rows, **kw)
        for c, a_, bnd in fclk.bands(rows, b2, ok2):
            axb.barh(yi, bnd - a_, left=a_, color=COL[c.split(",")[0]], height=0.66, edgecolor="white", linewidth=1.5)
            if np.log10(bnd / a_) > 1.6:
                axb.text(np.sqrt(a_ * bnd), yi, c, ha="center", va="center", color="white", fontsize=7.2,
                         fontweight="bold")
    axb.set_xscale("log")
    axb.set_xlim(F[0], F[-1])
    axb.set_yticks(range(len(ROWS)), [r[0] for r in ROWS])
    axb.invert_yaxis()
    axb.grid(axis="y", visible=False)
    axb.set_title("(b) Lowest-power choice by required clock (sensitivity rows below the first)")
    axb.set_xlabel("Required clock frequency [Hz]")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fclk_devices.png"))
    print(os.path.join(HERE, "fclk_devices.png"))


if __name__ == "__main__":
    main()
