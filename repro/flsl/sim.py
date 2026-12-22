"""ngspice runner + leakage / delay testbenches following the paper's methodology.

All functions take `mk` (dict forwarded to models.model_lib: gate, junction, dvn, dvp, tox)
and `temp` (deg C).
"""
import os
import subprocess
import tempfile
import numpy as np

from .models import model_lib, L_DRAWN
from . import cells


def _opts(temp):
    return (f".options gmin=1e-22 abstol=1e-22 vntol=1e-9 reltol=1e-5 itl1=2000 itl2=2000 itl4=200 "
            f"temp={temp} tnom=25\n")


def run(netlist, outputs):
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "t.cir"), "w") as f:
            f.write(netlist.replace("@DIR@", d))
        r = subprocess.run(["ngspice", "-b", "t.cir"], capture_output=True, text=True, cwd=d, timeout=3600)
        res = {}
        for o in outputs:
            p = os.path.join(d, o)
            if not os.path.exists(p):
                raise RuntimeError(f"ngspice failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
            res[o] = np.loadtxt(p, ndmin=2)
        return res


def _ctx(tech, flavor, bb, mk):
    mt, n, p = model_lib(tech, flavor, bb, **(mk or {}))
    return mt, cells.Ctx(n, p, L_DRAWN[tech])


def _gate(kind, c, x, a, y, sz):
    a, y = str(a), str(y)
    if kind == "cmos_inv":
        return cells.cmos_inv(c, x, f"s{a}", f"s{y}", **sz)
    if kind == "flsl_inv":
        return cells.flsl_inv(c, x, f"s{a}", f"sb{a}", f"s{y}", f"sb{y}", **sz)
    if kind == "flsl_nand2":  # B tied to logic 1 -> inverting, exercises the series stacks
        return cells.flsl_nand2(c, x, f"s{a}", f"sb{a}", "vdd", "0", f"s{y}", f"sb{y}", **sz)
    raise ValueError(kind)


def _chain(kind, c, vdd, nstage, sizes):
    """Static chain body + DC sources {name: voltage}. Input = logic 0 at s0."""
    if kind == "cmos_inv":
        net, srcs = "vin s0 0 0\n", {"vdd": vdd, "vin": 0.0}
    else:
        net, srcs = f"vin s0 0 0\nvinb sb0 0 {vdd}\n", {"vdd": vdd, "vin": 0.0, "vinb": vdd}
    for k in range(nstage):
        net += _gate(kind, c, f"x{k}", k, k + 1, sizes)
    return net, srcs


# ----------------------------------------------------------------------------- leakage
def leakage(tech, flavor, kind="flsl_inv", vdd=0.8, bb=0.0, nstage=50, sizes=None, mk=None, temp=25):
    """Average static power per cell (W) of an nstage chain (paper: 50-stage chain)."""
    mt, c = _ctx(tech, flavor, bb, mk)
    body, srcs = _chain(kind, c, vdd, nstage, sizes or {})
    net = (f"* leak\n{mt}\n{_opts(temp)}vdd vdd 0 {vdd}\n{body}.control\nop\n"
           f"wrdata @DIR@/op.txt {' '.join(f'i({s})' for s in srcs)}\n.endc\n.end\n")
    cur = run(net, ["op.txt"])["op.txt"][0][1::2]
    return -sum(v * i for v, i in zip(srcs.values(), cur)) / nstage


_COMP = ["id", "igs", "igd", "igcs", "igcd", "igb", "ibs", "ibd", "igidl", "igisl"]


def leakage_decomposed(tech, flavor, kind="flsl_inv", vdd=0.8, bb=0.0, nstage=10, sizes=None, mk=None, temp=25):
    """Split static dissipation into channel (subthreshold), gate-tunnelling and junction(+GIDL)
    components: P = sum_dev sum_mech |I_mech|*|dV_mech| (Tellegen; equals supply power)."""
    mt, c = _ctx(tech, flavor, bb, mk)
    body, srcs = _chain(kind, c, vdd, nstage, sizes or {})
    devs = [l.split()[:5] for l in body.splitlines() if l.startswith("M")]
    nodes = sorted({n for d in devs for n in d[1:5]} - {"0"})
    vecs = [f"i({s})" for s in srcs] + [f"v({n})" for n in nodes] + \
           [f"@{d[0].lower()}[{p}]" for d in devs for p in _COMP]
    net = f"* dec\n{mt}\n{_opts(temp)}vdd vdd 0 {vdd}\n{body}.control\nop\nwrdata @DIR@/op.txt {' '.join(vecs)}\n.endc\n.end\n"
    r = run(net, ["op.txt"])["op.txt"][0][1::2]
    k = len(srcs)
    psup = -sum(v * i for v, i in zip(srcs.values(), r[:k]))
    V = {"0": 0.0, **{n: r[k + j] for j, n in enumerate(nodes)}}
    cur = r[k + len(nodes):].reshape(len(devs), len(_COMP))
    sub = gate = junc = 0.0
    for (_, d, g, s, b), I in zip(devs, cur):
        I = dict(zip(_COMP, np.abs(I)))
        vd, vg, vs, vb = V[d], V[g], V[s], V[b]
        sub += I["id"] * abs(vd - vs)
        gate += (I["igs"] + I["igcs"]) * abs(vg - vs) + (I["igd"] + I["igcd"]) * abs(vg - vd) + I["igb"] * abs(vg - vb)
        junc += I["ibs"] * abs(vb - vs) + I["ibd"] * abs(vb - vd) + I["igidl"] * abs(vd - vb) + I["igisl"] * abs(vs - vb)
    tot = sub + gate + junc
    return psup / nstage, dict(subthreshold=sub / tot, gate=gate / tot, junction=junc / tot)


# ----------------------------------------------------------------------------- transient
def _cross(t, a, b, t0):
    d = a - b
    m = t >= t0
    idx = np.where(m[1:] & (np.sign(d[1:]) != np.sign(d[:-1])) & (np.sign(d[:-1]) != 0))[0]
    if len(idx) == 0:
        return np.nan
    i = idx[0]
    return t[i] + (t[i + 1] - t[i]) * d[i] / (d[i] - d[i + 1])


def fo4_chain(tech, flavor, kind="flsl_inv", vdd=0.8, bb=0.0, nstage=20, sizes=None,
              tstop=2e-3, mk=None, temp=25, energy=False):
    """FLSL FO4 chain transient (paper Sec. IV-A / Fig. 9). Each stage drives the next stage
    plus 3 identical loads. Delay per stage from Eq. (1)-(3). Returns per-stage delay & swing,
    the waveforms, and (energy=True) the dynamic energy per gate per transition."""
    mt, c = _ctx(tech, flavor, bb, mk)
    half = tstop / 2
    t_rise, tr = half * 0.1, tstop * 1e-4
    net = f"* fo4\n{mt}\n{_opts(temp)}vdd vdd 0 {vdd}\n"
    net += f"vin s0 0 pwl(0 0 {t_rise} 0 {t_rise+tr} {vdd} {half} {vdd} {half+tr} 0)\n"
    net += f"vinb sb0 0 pwl(0 {vdd} {t_rise} {vdd} {t_rise+tr} 0 {half} 0 {half+tr} {vdd})\n"
    for k in range(nstage):
        net += _gate(kind, c, f"x{k}", k, k + 1, sizes or {})
        for j in range(3):
            net += _gate(kind, c, f"l{k}_{j}", k + 1, f"l{k}_{j}", sizes or {})
    save = []
    for k in range(nstage):
        save += [f"s{k}", f"sb{k}", f"x{k}_nhd", f"x{k}_nld", f"x{k}_nhi", f"x{k}_nli"]
    save += [f"s{nstage}", f"sb{nstage}", "i(vdd)"]
    net += (f".control\ntran {tstop/8000} {tstop} 0 {tstop/8000}\n"
            f"wrdata @DIR@/w.txt {' '.join(x if x.startswith('i(') else f'v({x})' for x in save)}\n.endc\n.end\n")
    w = run(net, ["w.txt"])["w.txt"]
    t = w[:, 0]
    V = {n: w[:, 2 * i + 1] for i, n in enumerate(save)}
    delays, swings = [], []
    i1 = np.searchsorted(t, half) - 1
    for n in range(nstage - 1):
        t0 = t_rise if n % 2 == 0 else half  # edge on which stage n sees a rising I
        I, IB, Q, QB = V[f"s{n}"], V[f"sb{n}"], V[f"s{n+1}"], V[f"sb{n+1}"]
        tf = _cross(t, Q, V[f"x{n+1}_nhd"], t0) - _cross(t, I, V[f"x{n}_nld"], t0)
        trr = _cross(t, QB, V[f"x{n+1}_nli"], t0) - _cross(t, IB, V[f"x{n}_nhi"], t0)
        delays.append(0.5 * (tf + trr))
        swings.append(abs(Q[i1] - Q[-1]))
    out = dict(delay=np.array(delays), swing=np.array(swings), t=t, V=V, t_rise=t_rise, half=half)
    if energy:
        p = -V["i(vdd)"] * vdd
        p_static = np.median(p[(t > 0.8 * half) & (t < 0.95 * half)])
        e_dyn = max(np.trapezoid(p, t) - p_static * tstop, 0)
        out["e_dyn_per_gate"] = e_dyn / (nstage * 4) / 2  # per gate per output transition
    return out


def cmos_fo4(tech, flavor, vdd=0.8, bb=0.0, nstage=8, mk=None, temp=25, tstop=None):
    """Classic 50%-50% FO4 delay and dynamic energy per transition for a CMOS inverter chain."""
    mt, c = _ctx(tech, flavor, bb, mk)
    tstop = tstop or 400e-9
    half = tstop / 2
    tr = tstop * 1e-5
    t1 = tstop * 0.01
    net = (f"* cfo4\n{mt}\n{_opts(temp)}vdd vdd 0 {vdd}\n"
           f"vin s0 0 pwl(0 0 {t1} 0 {t1+tr} {vdd} {half} {vdd} {half+tr} 0)\n")
    for k in range(nstage):
        net += _gate("cmos_inv", c, f"x{k}", k, k + 1, {})
        for j in range(3):
            net += _gate("cmos_inv", c, f"l{k}_{j}", k + 1, f"l{k}_{j}", {})
    net += f".control\ntran {tstop/20000} {tstop}\nwrdata @DIR@/w.txt v(s4) v(s5) i(vdd)\n.endc\n.end\n"
    w = run(net, ["w.txt"])["w.txt"]
    t, a, b, i = w[:, 0], w[:, 1], w[:, 3], w[:, 5]
    h = vdd / 2 * np.ones_like(t)
    d1 = _cross(t, b, h, t1) - _cross(t, a, h, t1)
    d2 = _cross(t, b, h, half) - _cross(t, a, h, half)
    p = -i * vdd
    p_static = np.median(p[(t > 0.8 * half) & (t < 0.95 * half)])
    e = max(np.trapezoid(p, t) - p_static * tstop, 0) / (nstage * 4) / 2
    return dict(delay=0.5 * (d1 + d2), e_dyn_per_gate=e)


def flsl_delay(tech, flavor, kind="flsl_inv", vdd=0.8, bb=0.0, sizes=None, nstage=18, mk=None,
               temp=25, energy=False, tstop=1e-2):
    """FO4 delay of the stage nstage-3 (converged region, Fig. 9) with an adaptive time window."""
    for _ in range(6):
        r = fo4_chain(tech, flavor, kind, vdd, bb, nstage, sizes, tstop, mk, temp, energy)
        d = r["delay"][nstage - 4]
        if not np.isfinite(d) or d <= 0:
            tstop *= 10
            continue
        target = 300 * d
        if 0.5 < tstop / target < 2:
            break
        tstop = target
    r["fo4"] = d
    return r
