"""Figures from results/results.json, plus the first-order FIR system model (Figs 16/18)."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(__file__)
R = json.load(open(os.path.join(HERE, "results", "results.json")))
FIG = os.path.join(HERE, "figs")
os.makedirs(FIG, exist_ok=True)

C = dict(blue="#257de0", orange="#f47230", aqua="#00b894", yellow="#f2a600", violet="#6a4ce2",
         ink="#191919", ink2="#666666", grid="#e6e6e6")
BLUES = ["#9cc3f0", "#257de0", "#0b4a94"]  # sequential: none / medium / high FBB
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9.5, "axes.edgecolor": C["ink2"], "axes.labelcolor": C["ink"],
    "xtick.color": C["ink2"], "ytick.color": C["ink2"], "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": C["grid"], "grid.linewidth": 0.6, "axes.axisbelow": True,
    "lines.linewidth": 2, "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight",
    "axes.titlesize": 10.5, "axes.titleweight": "bold", "axes.titlelocation": "left"})


def save(fig, name):
    fig.savefig(os.path.join(FIG, name + ".png"))
    plt.close(fig)


# ----------------------------------------------------------------- Fig 2
def fig2():
    d = R["fig2"]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    x = np.arange(len(d))
    bottom = np.zeros(len(d))
    for key, col, lab in (("subthreshold", C["blue"], "Subthreshold"), ("gate", C["orange"], "Gate"),
                          ("junction", C["aqua"], "Junction")):
        v = np.array([r[key] * 100 for r in d])
        ax.bar(x, v, 0.55, bottom=bottom, color=col, label=lab, edgecolor="white", linewidth=1.5)
        bottom += v
    for i, r in enumerate(d):
        p = r["total"]
        txt = f"{p*1e9:.1f} nW" if p > 1e-9 else f"{p*1e12:.1f} pW"
        ax.text(i, 103, txt, ha="center", fontsize=9, fontweight="bold", color=C["ink"])
    ax.set_xticks(x, [r["name"].replace(" ", "\n", 2) for r in d], fontsize=8.5)
    ax.set_ylim(0, 112)
    ax.set_ylabel("Share of total leakage [%]")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.17))
    ax.grid(axis="x", visible=False)
    save(fig, "fig2_leakage_breakdown")


# ----------------------------------------------------------------- Fig 3
def fig3():
    d = R["fig3"]
    titles = {"flsl": "FLSL inverter (LVT)", "hvt_cmos": "HVT CMOS inverter", "lvt_cmos": "LVT CMOS inverter"}
    fig, axs = plt.subplots(2, 3, figsize=(9.5, 4.8))
    for j, k in enumerate(("flsl", "hvt_cmos", "lvt_cmos")):
        rows = d[k]
        labs = [r["label"] for r in rows]
        leak = np.array([r["leak"] for r in rows])
        dl = np.array([r["delay"] for r in rows])
        lu, ls = (1e-12, "pW") if leak.max() < 1e-9 else (1e-9, "nW")
        du, ds = (1e-6, "µs") if dl.max() > 1e-7 else (1e-12, "ps")
        a = axs[0, j]
        a.bar(labs, leak / lu, 0.55, color=C["blue"])
        a.set_title(titles[k])
        a.set_ylabel(f"Leakage [{ls}]")
        for i, v in enumerate(leak / lu):
            a.text(i, v, f"{v:.3g}", ha="center", va="bottom", fontsize=8.5)
        a.set_xticklabels([])
        b = axs[1, j]
        b.bar(labs, dl / du, 0.55, color=C["orange"])
        b.set_ylabel(f"FO4 delay [{ds}]")
        for i, v in enumerate(dl / du):
            b.text(i, v, f"{v:.3g}", ha="center", va="bottom", fontsize=8.5)
        b.tick_params(axis="x", labelsize=8.5)
        for x in (a, b):
            x.grid(axis="x", visible=False)
            x.margins(y=0.18)
    fig.tight_layout()
    save(fig, "fig3_body_bias")


# ----------------------------------------------------------------- Fig 6
def fig6():
    z = np.load(os.path.join(HERE, "results", "fig6.npz"))
    t = z["t"]
    # window around the transition
    tc = t[np.argmin(np.abs(z["Q"] - z["NHD1"]))]
    te = t[np.argmax(z["I"] > 0.5 * (z["I"].max() + z["I"].min()))]
    m = (t >= te - 3e-6) & (t <= te + 22e-6)
    tt = (t[m] - te) * 1e6
    for ax_ in ():
        pass
    fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.4))
    a = axs[0]
    for key, lab, col in (("I", "I[n]", C["ink2"]), ("IB", "Ī[n]", C["yellow"]), ("Q", "Q[n]", C["orange"]),
                          ("NLD", "N_LD[n]", C["aqua"]), ("NHD1", "N_HD[n+1]", C["blue"])):
        a.plot(tt, z[key][m] * 1e3, color=col, label=lab)
    a.axvspan(0, (tc - te) * 1e6, color=C["grid"], alpha=0.8, lw=0)
    a.text((tc - te) * 0.5e6, 760, "fast", ha="center", fontsize=8, color=C["ink2"])
    a.text(12, 760, "slow", ha="center", fontsize=8, color=C["ink2"])
    a.set_xlabel("Time relative to I[n] mid-swing [µs]")
    a.set_ylabel("Voltage [mV]")
    a.set_title("(a) Node voltages, falling Q[n]")
    a.legend(fontsize=8, ncol=2)
    b = axs[1]
    b.plot(tt, (z["I"][m] - z["NLD"][m]) * 1e3, color=C["violet"], label="V_GS,nl[n]")
    b.plot(tt, (z["NLD"][m] - z["IB"][m]) * 1e3, color=C["orange"], label="V_SG,pf[n]")
    b.axhline(0, color=C["ink2"], lw=0.8, ls="--")
    b.set_xlabel("Time relative to I[n] mid-swing [µs]")
    b.set_ylabel("Voltage [mV]")
    b.set_title("(b) Functional NMOS / PMOS footer bias")
    b.legend(fontsize=8)
    fig.tight_layout()
    save(fig, "fig6_waveforms")


# ----------------------------------------------------------------- Fig 7
def fig7():
    d = R["fig7"]
    fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.4), gridspec_kw=dict(width_ratios=[1.3, 1]))
    a = axs[0]
    a.semilogy(d["vdd"], d["leak"], color=C["blue"], marker="o", ms=3.5)
    i = int(np.argmin(d["leak"]))
    a.annotate(f"V_opt ≈ {d['vopt']:.2f} V\n{d['leak'][i]*1e15:.0f} fW", (d["vdd"][i], d["leak"][i]),
               (d["vdd"][i] + 0.12, d["leak"][i] * 0.5), arrowprops=dict(arrowstyle="-", color=C["ink2"]), fontsize=9)
    a.set_xlabel("Supply voltage [V]")
    a.set_ylabel("Leakage power per cell [W]")
    a.set_title("FLSL-LVT inverter leakage vs V_DD")
    b = axs[1]
    v = d["dec_vdd"]
    bottom = np.zeros(len(v))
    for key, col, lab in (("subthreshold", C["blue"], "Subthreshold"), ("gate", C["orange"], "Gate")):
        y = np.array([x[key] * 100 for x in d["dec"]])
        b.bar(v, y, 0.045, bottom=bottom, color=col, label=lab, edgecolor="white", linewidth=1)
        bottom += y
    b.set_xlabel("Supply voltage [V]")
    b.set_ylabel("Share [%]")
    b.set_title("Leakage mechanism")
    b.legend(loc="lower right", fontsize=8)
    b.grid(axis="x", visible=False)
    fig.tight_layout()
    save(fig, "fig7_leak_vs_vdd")


# ----------------------------------------------------------------- Fig 8
def fig8():
    d = R["fig8"]
    fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.3))
    for key, col, lab in (("wpl", C["blue"], "W_PL sweep"), ("wnl", C["orange"], "W_NL sweep")):
        w = np.array(d[key]["w"]) * 1e9
        axs[0].plot(w, np.array(d[key]["leak"]) * 1e15, color=col, marker="o", ms=4, label=lab)
        axs[1].plot(w, np.array(d[key]["delay"]) * 1e6, color=col, marker="o", ms=4, label=lab)
    axs[0].set_ylabel("Leakage power [fW]")
    axs[1].set_ylabel("FO4 cell delay [µs]")
    for a in axs:
        a.set_xlabel("Functional transistor width [nm]")
        a.legend()
    axs[0].set_title(f"Leakage @ V_opt = {R['fig7']['vopt']:.2f} V")
    axs[1].set_title("Delay")
    fig.tight_layout()
    save(fig, "fig8_functional_width")


# ----------------------------------------------------------------- Fig 9
def fig9():
    d = R["fig9"]
    n = np.arange(1, len(d["delay"]) + 1)
    fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.2))
    axs[0].plot(n, np.array(d["swing"]) * 1e3, color=C["blue"], marker="o", ms=4)
    axs[0].set_ylabel("Output swing [mV]")
    axs[0].set_title("Output swing along FO4 chain (0.8 V)")
    axs[1].plot(n, np.array(d["delay"]) * 1e6, color=C["orange"], marker="o", ms=4)
    axs[1].set_ylabel("Stage delay [µs]")
    axs[1].set_title("Stage delay along FO4 chain")
    for a in axs:
        a.set_xlabel("# FLSL inverter")
    fig.tight_layout()
    save(fig, "fig9_chain")


# ----------------------------------------------------------------- Fig 10/11
def fig10_11():
    for kind, name in (("flsl_inv", "fig10_inv_map"), ("flsl_nand2", "fig11_nand2_map")):
        d = R["fig10_11"][kind]
        w = np.array(d["w"]) * 1e9
        L = np.array(d["leak"]) * 1e12
        D = np.array(d["delay"]) * 1e6
        P = L * D  # pW*us = aJ
        fig, axs = plt.subplots(1, 3, figsize=(11, 3.3))
        for a, Z, t, cm in ((axs[0], L, "(a) Leakage [pW]", "Blues"), (axs[1], D, "(b) FO4 delay [µs]", "Blues"),
                            (axs[2], P, "(c) Leakage-delay product [aJ]", "Blues")):
            lv = np.quantile(Z, np.linspace(0, 1, 9)) if t.startswith("(a)") else np.geomspace(Z.min(), Z.max(), 9)
            lv = np.unique(np.round(lv, 4))
            cf = a.contourf(w, w, Z, levels=lv, cmap=cm, alpha=0.9)
            cs = a.contour(w, w, Z, levels=lv, colors=C["ink"], linewidths=0.5)
            a.clabel(cs, fmt="%.2f", fontsize=7)
            a.set_title(t)
            a.set_xlabel("W_NH [nm]")
            a.set_ylabel("W_PF [nm]")
            a.grid(False)
        axs[2].plot(d["opt_wnh"] * 1e9, d["opt_wpf"] * 1e9, "o", color=C["orange"], ms=9, mec="white", mew=2)
        axs[2].annotate(f"optimum\n{d['opt_wnh']*1e9:.0f}/{d['opt_wpf']*1e9:.0f} nm", (d["opt_wnh"] * 1e9, d["opt_wpf"] * 1e9),
                        (d["opt_wnh"] * 1e9 + 120, d["opt_wpf"] * 1e9 + 150), fontsize=8.5, color=C["ink"])
        fig.tight_layout()
        save(fig, name)


# ----------------------------------------------------------------- system-level FIR model
FIR_MEAS_LEAK = 54.5e-9      # paper: FLSL FIR leakage at 0.8 V, no bias (Sec. V-B1)
FIR_MEAS_FMAX = 4.5e3        # paper Fig. 18: FLSL w/o FBB at 0.8 V
CMOS_HVT_DYN_100K = 220e-9   # paper Fig. 16a: HVT-CMOS power rise 380->600 nW at 100 kHz
STY = {"FLSL w/o FBB": (BLUES[0], "-", "^"), "FLSL medium FBB": (BLUES[1], "-", "o"),
       "FLSL high FBB": (BLUES[2], "-", "D"), "CMOS HVT RBB": (C["orange"], "--", "o"),
       "CMOS UHVT RBB": (C["aqua"], "--", "^")}


def system_model():
    cell = R["cell"]
    i08 = cell["FLSL w/o FBB"]["vdd"].index(0.8)
    neq = FIR_MEAS_LEAK / cell["FLSL w/o FBB"]["leak"][i08]
    depth = 1 / (FIR_MEAS_FMAX * cell["FLSL w/o FBB"]["fo4"][i08])
    alpha = CMOS_HVT_DYN_100K / (100e3 * neq * 2 * cell["CMOS HVT RBB"]["edyn"][i08])
    cal = dict(n_inv_eq=neq, logic_depth_fo4=depth, activity=alpha)

    def curve(name, v):
        c = cell[name]
        i = c["vdd"].index(v)
        fmax = 1 / (depth * c["fo4"][i])
        f = np.geomspace(10, min(fmax, 100e3), 60)
        return f, neq * c["leak"][i] + alpha * neq * 2 * c["edyn"][i] * f, fmax

    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for a, v, title in ((axs[0], 0.8, "(a) Nominal supply 0.8 V"), (axs[1], 0.6, "(b) Reduced supply 0.6 V (+FLSL at 0.4 V)")):
        for name in STY:
            col, ls, mk = STY[name]
            f, p, _ = curve(name, v)
            a.loglog(f / 1e3, p, color=col, ls=ls, label=name)
            if f[-1] < 100e3:
                a.plot(f[-1] / 1e3, p[-1], mk, color=col, ms=6)
        if v == 0.6:
            for name, col in (("FLSL w/o FBB", "#5aa9e6"), ("FLSL high FBB", "#7a1f1f")):
                f, p, _ = curve(name, 0.4)
                a.loglog(f / 1e3, p, color=col, ls=":", label=f"{name} (0.4 V)")
                a.plot(f[-1] / 1e3, p[-1], "s", color=col, ms=5)
        a.set_xlim(1e-2, 1e2)
        a.set_xlabel("Frequency [kHz]")
        a.set_title(title)
    axs[0].set_ylabel("FIR power [W]")
    axs[1].legend(fontsize=7.5, loc="upper left")
    fig.text(0.01, -0.03, "Model estimate (not silicon): cell-level simulation scaled to the FIR filter; "
             f"calibrated N_inv-eq={neq:.3g}, depth={depth:.0f} FO4, activity={alpha:.2f}. Markers = f_max (CMOS f_max lies beyond 100 kHz).",
             fontsize=7.5, color=C["ink2"])
    fig.tight_layout()
    save(fig, "fig16_fir_power_model")

    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for name in STY:
        col, ls, mk = STY[name]
        c = cell[name]
        fm = [1 / (depth * x) / 1e3 for x in c["fo4"]]
        ax.semilogy(c["vdd"], fm, color=col, ls=ls, marker=mk, ms=4, label=name)
    ax.set_xlabel("Supply voltage [V]")
    ax.set_ylabel("Max. frequency [kHz]")
    ax.set_title("Model f_max of the 8-bit 8-tap FIR vs V_DD")
    ax.legend(fontsize=8)
    fig.text(0.01, -0.04, "Absolute CMOS f_max is the logic limit; on silicon it is bounded by the test setup (≤ ~300 kHz).",
             fontsize=7.5, color=C["ink2"])
    save(fig, "fig18_fmax_model")

    # headline ratios at 0.8 / 0.6 V
    ratios = {}
    for v in (0.8, 0.6):
        i = cell["FLSL w/o FBB"]["vdd"].index(v)
        base = cell["FLSL w/o FBB"]["leak"][i]
        ratios[str(v)] = {n: cell[n]["leak"][i] / base for n in STY}
    return cal, ratios


if __name__ == "__main__":
    for f in (fig2, fig3, fig6, fig7, fig8, fig9):
        try:
            f()
        except KeyError as e:
            print("skip", f.__name__, e)
    if "fig10_11" in R:
        fig10_11()
    if "cell" in R:
        cal, ratios = system_model()
        json.dump(dict(cal=cal, ratios=ratios), open(os.path.join(HERE, "results", "system.json"), "w"), indent=1)
        print(cal, ratios)
