"""Re-run every cell-level experiment of the paper with the behavioural FDSOI model and build
first-order system-level (FIR) estimates. Results -> results/results.json (+ waveforms .npz)."""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from flsl.sim import leakage, leakage_decomposed, flsl_delay, cmos_fo4, fo4_chain  # noqa: E402
from flsl.models import W_MIN  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(OUT, exist_ok=True)
POOL = ThreadPoolExecutor(15)
R = {}
T0 = time.time()


def log(*a):
    print(f"[{time.time()-T0:7.1f}s]", *a, flush=True)


def pmap(f, xs):
    return list(POOL.map(f, xs))


# ------------------------------------------------------------------ Fig. 2 leakage breakdown
def fig2():
    cfg = [("28nm EHVT CMOS", "bulk", "EHVT", "cmos_inv", 0.9),
           ("28nm LVT FLSL", "bulk", "LVT", "flsl_inv", 0.9),
           ("28nm LVT CMOS", "bulk", "LVT", "cmos_inv", 0.9),
           ("22nm FDSOI HVT CMOS", "fdsoi", "HVT", "cmos_inv", 0.8),
           ("22nm FDSOI LVT FLSL", "fdsoi", "LVT", "flsl_inv", 0.8)]
    res = pmap(lambda c: leakage_decomposed(c[1], c[2], c[3], c[4], nstage=50), cfg)
    R["fig2"] = [dict(name=c[0], total=p, **f) for c, (p, f) in zip(cfg, res)]
    log("fig2", [(r["name"], f"{r['total']*1e12:.3g}pW") for r in R["fig2"]])


# ------------------------------------------------------------------ Fig. 3 body bias trade-off
def fig3():
    cases = {"flsl": ("LVT", [("High FBB", 1.6), ("Medium FBB", 1.0), ("No biasing", 0.0)]),
             "hvt_cmos": ("HVT", [("High RBB", -1.6), ("Medium RBB", -1.0), ("No biasing", 0.0)]),
             "lvt_cmos": ("LVT", [("High FBB", 1.6), ("Medium FBB", 1.0), ("No biasing", 0.0)])}
    jobs = [(k, fl, lab, bb) for k, (fl, lst) in cases.items() for lab, bb in lst]

    def one(j):
        k, fl, lab, bb = j
        if k == "flsl":
            return leakage("fdsoi", fl, "flsl_inv", 0.8, bb), flsl_delay("fdsoi", fl, vdd=0.8, bb=bb)["fo4"]
        return leakage("fdsoi", fl, "cmos_inv", 0.8, bb), cmos_fo4("fdsoi", fl, 0.8, bb)["delay"]
    res = pmap(one, jobs)
    R["fig3"] = {k: [] for k in cases}
    for (k, fl, lab, bb), (p, d) in zip(jobs, res):
        R["fig3"][k].append(dict(label=lab, bb=bb, leak=p, delay=d))
    log("fig3", {k: [(x["label"], f"{x['leak']*1e12:.3g}pW", f"{x['delay']:.3g}s") for x in v] for k, v in R["fig3"].items()})


# ------------------------------------------------------------------ Fig. 6 / 9 transient
def fig6_9():
    r = fo4_chain("fdsoi", "LVT", vdd=0.8, nstage=20, tstop=4e-4)
    R["fig9"] = dict(delay=r["delay"].tolist(), swing=r["swing"].tolist(), vdd=0.8)
    n = 12  # even stage -> rising I on the first edge
    t = r["t"]
    m = (t > r["t_rise"]) & (t < r["half"])
    V = r["V"]
    np.savez(os.path.join(OUT, "fig6.npz"), t=t[m], I=V[f"s{n}"][m], IB=V[f"sb{n}"][m], Q=V[f"s{n+1}"][m],
             NLD=V[f"x{n}_nld"][m], NHD1=V[f"x{n+1}_nhd"][m], NHD=V[f"x{n}_nhd"][m],
             QB=V[f"s{n+1}"][m] * 0 + V[f"sb{n+1}"][m])
    log("fig6/9 done, converged delay %.3g us, swing %.0f mV" % (r["delay"][-2] * 1e6, r["swing"][-2] * 1e3))


# ------------------------------------------------------------------ Fig. 7 leakage vs VDD
def fig7():
    v = np.round(np.arange(0.20, 0.801, 0.02), 3)
    p = pmap(lambda x: leakage("fdsoi", "LVT", "flsl_inv", x), v)
    dec = pmap(lambda x: leakage_decomposed("fdsoi", "LVT", "flsl_inv", x)[1], v[::3])
    R["fig7"] = dict(vdd=v.tolist(), leak=p, vopt=float(v[int(np.argmin(p))]),
                     dec_vdd=v[::3].tolist(), dec=dec)
    log("fig7 Vopt =", R["fig7"]["vopt"], "min %.3g pW" % (min(p) * 1e12))


# ------------------------------------------------------------------ Fig. 8 functional widths
def fig8():
    vopt = R["fig7"]["vopt"]
    w = np.array([80, 120, 160, 200, 250, 300, 350, 400, 450, 500]) * 1e-9
    out = {}
    for key in ("wpl", "wnl"):
        def one(x):
            sz = {key: x}
            return leakage("fdsoi", "LVT", "flsl_inv", vopt, sizes=sz), \
                flsl_delay("fdsoi", "LVT", vdd=vopt, sizes=sz, tstop=2e-3)["fo4"]
        res = pmap(one, w)
        out[key] = dict(w=w.tolist(), leak=[a for a, _ in res], delay=[b for _, b in res])
    R["fig8"] = out
    log("fig8", {k: (f"{v['leak'][0]*1e15:.0f}->{v['leak'][-1]*1e15:.0f} fW", f"{v['delay'][0]*1e6:.2f}->{v['delay'][-1]*1e6:.2f} us") for k, v in out.items()})


# ------------------------------------------------------------------ Fig. 10/11 header/footer maps
def fig10_11():
    vopt = R["fig7"]["vopt"]
    g = np.array([120, 160, 200, 276, 350, 450, 550, 650, 750, 850, 1000]) * 1e-9
    out = {}
    for kind in ("flsl_inv", "flsl_nand2"):
        pts = [(a, b) for b in g for a in g]  # (wnh, wpf)

        def one(ab):
            sz = dict(wnh=ab[0], wpf=ab[1])
            return leakage("fdsoi", "LVT", kind, vopt, sizes=sz), \
                flsl_delay("fdsoi", "LVT", kind, vdd=vopt, sizes=sz, tstop=3e-3)["fo4"]
        res = pmap(one, pts)
        L = np.array([a for a, _ in res]).reshape(len(g), len(g))
        D = np.array([b for _, b in res]).reshape(len(g), len(g))
        P = L * D
        i = np.unravel_index(np.nanargmin(P), P.shape)
        out[kind] = dict(w=g.tolist(), leak=L.tolist(), delay=D.tolist(), opt_wnh=g[i[1]], opt_wpf=g[i[0]],
                         opt_pdp=P[i])
        log("fig10/11", kind, "opt WNH=%.0f WPF=%.0f nm PDP=%.3g aJ" % (g[i[1]] * 1e9, g[i[0]] * 1e9, P[i] * 1e18))
    R["fig10_11"] = out


# ------------------------------------------------------------------ cell data for system model
FIR_VARIANTS = {  # name: (style, flavor, bb)
    "FLSL w/o FBB": ("flsl", "LVT", 0.0),
    "FLSL medium FBB": ("flsl", "LVT", 1.0),
    "FLSL high FBB": ("flsl", "LVT", 1.6),
    "CMOS HVT RBB": ("cmos", "HVT", -1.6),
    "CMOS UHVT RBB": ("cmos", "UHVT", -1.6),
}
VGRID = [0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8]


def celldata():
    jobs = [(n, v) for n in FIR_VARIANTS for v in VGRID]

    def one(j):
        n, v = j
        st, fl, bb = FIR_VARIANTS[n]
        if st == "flsl":
            r = flsl_delay("fdsoi", fl, vdd=v, bb=bb, energy=True, tstop=1e-3)
            return leakage("fdsoi", fl, "flsl_inv", v, bb), r["fo4"], r["e_dyn_per_gate"]
        r = cmos_fo4("fdsoi", fl, v, bb, tstop=max(400e-9, 400e-9 * (0.8 / v) ** 12))
        return leakage("fdsoi", fl, "cmos_inv", v, bb), r["delay"], r["e_dyn_per_gate"]
    res = pmap(one, jobs)
    R["cell"] = {n: dict(vdd=VGRID, leak=[], fo4=[], edyn=[]) for n in FIR_VARIANTS}
    for (n, v), (p, d, e) in zip(jobs, res):
        R["cell"][n]["leak"].append(p)
        R["cell"][n]["fo4"].append(d)
        R["cell"][n]["edyn"].append(e)
    log("celldata done")


# ------------------------------------------------------------------ Table I: variation + temperature
def table1(nmc=120):
    rng = np.random.default_rng(1)
    samples = [dict(dvn=rng.normal(0, 0.015), dvp=rng.normal(0, 0.015), tox=rng.normal(1, 0.012)) for _ in range(nmc)]
    rows = {"FLSL (no biasing)": ("flsl_inv", "LVT", 0.0), "FLSL (High FBB)": ("flsl_inv", "LVT", 1.6),
            "CMOS HVT (RBB)": ("cmos_inv", "HVT", -1.6), "CMOS UHVT (RBB)": ("cmos_inv", "UHVT", -1.6)}
    out = {}
    for name, (kind, fl, bb) in rows.items():
        d = {}
        for v in (0.8, 0.6):
            mc = pmap(lambda mk: leakage("fdsoi", fl, kind, v, bb, nstage=10, mk=mk), samples)
            nom25 = leakage("fdsoi", fl, kind, v, bb, nstage=10)
            nom85 = leakage("fdsoi", fl, kind, v, bb, nstage=10, temp=85)
            d[str(v)] = dict(mean=float(np.mean(mc)), std_pct=float(np.std(mc) / np.mean(mc) * 100),
                             nominal=nom25, tc=nom85 / nom25)
        out[name] = d
    R["table1"] = out
    log("table1", {k: {v: f"{x['mean']*1e12:.3g}pW ±{x['std_pct']:.0f}% TC{x['tc']:.1f}" for v, x in d.items()} for k, d in out.items()})


if __name__ == "__main__":
    for f in (fig2, fig3, fig7, fig6_9, fig8, celldata, table1, fig10_11):
        f()
        with open(os.path.join(OUT, "results.json"), "w") as fh:
            json.dump(R, fh, indent=1, default=float)
    log("all done")
