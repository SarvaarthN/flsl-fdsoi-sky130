"""FLSL inverter in SKY130 (TT, 25 C) with k = 0..3 leakage-suppression guards per path.

Guards: each rail (direct / inverted) gets k series NMOS headers between VDD and its pull-up
PMOS and k series PMOS footers between its pull-down NMOS and GND, all gated by the
complementary input (feed-forward, as in FLSL). k = 0 is a plain dual-rail CMOS inverter,
k = 1 the standard FLSL inverter. All devices sky130_fd_pr__{n,p}fet_01v8, W/L = 0.42/0.15 um,
bodies tied to the rails (p-substrate / shared n-well).

Leakage: 50-stage chain, DC operating point, power per cell, split into channel
(subthreshold) dissipation per device (|I|*|dV|) and the remainder (GIDL + junction, by
difference from the exact supply power; the SKY130 models have no gate tunnelling).
Delay: 18-stage FO4 chain (3 identical loads per stage) started from its DC steady state, as an
always-on gate that has been idle; one run with a rising and one with a falling input edge.
Delay of a stage = time between its input and output crossing the middle of the settled
logic levels, averaged over rise and fall and over stages 12-14 (converged region).
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PDK = os.environ.get("SKY130A", os.path.join(HERE, "sky130A"))
# Process corner (tt | ff | ss) and temperature, from the environment; defaults reproduce all earlier
# results. Only the transistor models change with the corner (the well-diode multipliers stay TT).
CORNER = os.environ.get("CORNER", "tt")
TEMP = float(os.environ.get("TEMP", 25))
LIB = os.path.join(HERE, f"fet_{CORNER}.spice")
_REF = os.path.join(PDK, "libs.ref", "sky130_fd_pr", "spice")
_LIB_TEXT = (
    f"* Minimal SKY130 {CORNER} corner: 1.8V nfet/pfet, LVT, native (extracted from sky130.lib.spice {CORNER})\n"
    ".param mc_mm_switch=0\n.param mc_pr_switch=0\n"
    # TT values of the well-diode capacitance multipliers (corners/tt/nonfet.spice)
    + "".join(f".param sky130_fd_pr__model__parasitic__diode_{d}__{a}junction_mult={v}\n" for d, a, v in (
        ("ps2nw", "a", 0.98286), ("ps2nw", "p", 0.98954), ("ps2dn", "a", 0.9858), ("ps2dn", "p", 1.0116),
        ("pw2dn", "a", 0.982), ("pw2dn", "p", 0.96304)))
    + "".join(f'.include "{os.path.join(_REF, f)}"\n' for f in (
        f"sky130_fd_pr__nfet_01v8__{CORNER}.pm3.spice", "sky130_fd_pr__nfet_01v8__mismatch.corner.spice",
        f"sky130_fd_pr__pfet_01v8__{CORNER}.corner.spice", "sky130_fd_pr__pfet_01v8__mismatch.corner.spice",
        f"sky130_fd_pr__nfet_01v8_lvt__{CORNER}.corner.spice", "sky130_fd_pr__nfet_01v8_lvt__mismatch.corner.spice",
        f"sky130_fd_pr__pfet_01v8_lvt__{CORNER}.corner.spice", "sky130_fd_pr__pfet_01v8_lvt__mismatch.corner.spice",
        f"sky130_fd_pr__nfet_03v3_nvt__{CORNER}.corner.spice", "sky130_fd_pr__nfet_03v3_nvt__mismatch.corner.spice"))
    + f'.include "{os.path.join(PDK, "libs.tech", "ngspice", "all.spice")}"\n')
if not os.path.exists(LIB) or open(LIB).read() != _LIB_TEXT:
    with open(LIB, "w") as f:
        f.write(_LIB_TEXT)
W, L = 0.42, 0.15
AD, PD = W * 0.29, 2 * (W + 0.29)
N, P = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"
SPICEINIT = "set ngbehavior=hsa\nset skywaterpdk\nset ng_nomodcheck\noption noinit\noption klu\n"


# Guard devices (NMOS headers / PMOS footers): model, width and length. Defaults = the core devices.
# guard_speed.py changes these to study guard sizing and low-Vt guards.
GUARD = dict(n=N, p=P, wn=W, ln=L, wp=W, lp=L)
CORE = dict(n=N, p=P, wn=W, ln=L, wp=W, lp=L)  # pull-up PMOS / pull-down NMOS


def fet(name, typ, d, g, s, b, w=W, l=L):
    ad, pd = w * 0.29, 2 * (w + 0.29)
    return f"X{name} {d} {g} {s} {b} {typ} w={w} l={l} ad={ad:.4f} as={ad:.4f} pd={pd:.3f} ps={pd:.3f}\n"


# Isolated-well guards (wells="iso"): each NMOS header sits in its own p-well inside a deep n-well
# (DNW at VDD) with the p-well tied to the header's lower terminal (its source); each PMOS footer
# sits in its own n-well tied to its upper terminal (its source). This removes the body effect.
# Each well adds a reverse-biased junction: p-well -> DNW (pw2dn) for headers, p-substrate ->
# n-well (ps2nw) for footers. Assumed minimum well per guard: 1.5 um^2, 5 um perimeter.
# The SKY130 parasitic-diode models make the fA-level operating point fail to converge or converge
# to unphysical states (negative supply power, nodes above VDD), so each well junction enters the
# netlist as its zero-bias capacitance (C_PW, C_NW, from the TT model: cj*A + cjsw*P) and its
# reverse leakage is added afterwards (well_leakage, simulated on an isolated diode at full VDD,
# an upper bound).
# The DNW -> substrate junction is shared by the whole block and is added as block overhead
# (dnw_leakage). The shared VDD n-well of the ordinary PMOS is common to every variant and not counted.
# wells="dt": same isolated wells, but each guard's well is driven by its own gate signal (dynamic-
# threshold MOS): low threshold while the guard is on, high (as when tied) while it is off.
WELL_A, WELL_P = 1.5, 5.0
C_PW = 0.00038945 * 0.982 * WELL_A * 1e-12 + 3.743e-10 * 0.96304 * WELL_P * 1e-6
C_NW = 9.155e-5 * 0.98286 * WELL_A * 1e-12 + 5.822e-10 * 0.98954 * WELL_P * 1e-6
DIO_PW, DIO_NW, DIO_DN = ("sky130_fd_pr__model__parasitic__diode_" + d for d in ("pw2dn", "ps2nw", "ps2dn"))


def flsl_inv(x, i, ib, q, qb, k, wells="tied"):
    # wells: "tied" | "iso" (both guards isolated) | "isoh" (headers only) | "isof" (footers only) | "dt"
    iso_h = wells in ("iso", "isoh", "dt")
    iso_f = wells in ("iso", "isof", "dt")
    out = ""
    for tag, a, ab, y in (("d", i, ib, q), ("i", ib, i, qb)):
        top = "vdd"
        for j in range(k):  # NMOS header stack
            nxt = f"{x}_h{tag}{j+1}"
            bh = (ab if wells == "dt" else nxt) if iso_h else "0"
            out += fet(f"{x}{tag}h{j}", GUARD["n"], top, ab, nxt, bh, GUARD["wn"], GUARD["ln"])
            if iso_h:
                out += f"C{x}{tag}h{j} {bh} vdd {C_PW:.4g}\n"
            top = nxt
        bot = "0"
        nodes = [f"{x}_f{tag}{j}" for j in range(k)]  # nodes[0] = N_LD
        nld = nodes[0] if k else "0"
        for j in range(k):  # PMOS footer stack, N_LD -> ... -> GND
            lo = nodes[j + 1] if j + 1 < k else "0"
            bf = (ab if wells == "dt" else nodes[j]) if iso_f else "vdd"
            out += fet(f"{x}{tag}f{j}", GUARD["p"], nodes[j], ab, lo, bf, GUARD["wp"], GUARD["lp"])
            if iso_f:
                out += f"C{x}{tag}f{j} 0 {bf} {C_NW:.4g}\n"
        out += fet(f"{x}{tag}pu", CORE["p"], y, a, top, "vdd", CORE["wp"], CORE["lp"])
        out += fet(f"{x}{tag}pd", CORE["n"], y, a, nld, "0", CORE["wn"], CORE["ln"])
    return out


def run(net, files):
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, ".spiceinit"), "w").write(SPICEINIT)
        open(os.path.join(d, "t.cir"), "w").write(net.replace("@DIR@", d))
        r = subprocess.run(["ngspice", "-b", "t.cir"], cwd=d, capture_output=True, text=True, timeout=3600)
        try:
            return [np.loadtxt(os.path.join(d, f), ndmin=2) for f in files]
        except OSError:
            raise RuntimeError(r.stdout[-2500:] + r.stderr[-2500:])


HEAD = ("* flsl k-sweep\n.include {lib}\n.options gmin=1e-22 abstol={abstol} vntol=1e-9 reltol=1e-5 temp=" + f"{TEMP:g}" + " tnom=25 "
        "itl1=3000 itl4=300\nvdd vdd 0 {vdd}\n")


# --------------------------------------------------------------------------- leakage
def leakage(k, vdd, nstage=50, wells="tied"):
    body = f"vin s0 0 0\nvinb sb0 0 {vdd}\n"
    for n in range(nstage):
        body += flsl_inv(f"x{n}", f"s{n}", f"sb{n}", f"s{n+1}", f"sb{n+1}", k, wells)
    devs = [l.split()[:6] for l in body.splitlines() if l.startswith("X")]
    nodes = sorted({t for dv in devs for t in dv[1:5]} - {"0"})
    probe = lambda dv, p: f"@m.{dv[0].lower()}.m{dv[5]}[{p}]"
    vec = ["i(vdd)", "i(vin)", "i(vinb)"] + [f"v({n})" for n in nodes] + \
          [probe(dv, p) for dv in devs for p in ("id", "ibd", "ibs", "igidl", "igisl", "isub")]
    net = HEAD.format(lib=LIB, vdd=vdd, abstol=1e-22) + body + f".control\nop\nwrdata @DIR@/o.txt {' '.join(vec)}\n.endc\n.end\n"
    r = run(net, ["o.txt"])[0][0][1::2]
    psup = -(vdd * r[0] + vdd * r[2])
    V = {"0": 0.0, **{n: r[3 + j] for j, n in enumerate(nodes)}}
    I = r[3 + len(nodes):].reshape(len(devs), 6)
    ch = jn = gi = 0.0
    for (_, d, g, s, b, _m), (idd, ibd, ibs, igidl, igisl, isub) in zip(devs, np.abs(I)):
        ch += idd * abs(V[d] - V[s])
        jn += ibd * abs(V[b] - V[d]) + ibs * abs(V[b] - V[s])
        gi += (igidl + isub) * abs(V[d] - V[b]) + igisl * abs(V[s] - V[b])
    # levels at a converged stage (stage 20 input low -> output high)
    vh, vl = V["s21"], V["s22"]
    return dict(total=psup / nstage, channel=ch / nstage, btbt=(psup - ch) / nstage, junction=jn / nstage, gidl=gi / nstage, vh=vh, vl=vl,
                check=(ch + jn + gi) / psup)


# --------------------------------------------------------------------------- delay
def _cross(t, v, level, rising):
    s = (v > level) if rising else (v < level)
    i = np.argmax(s)
    if not s[i] or i == 0:
        return np.nan
    return t[i - 1] + (t[i] - t[i - 1]) * (level - v[i - 1]) / (v[i] - v[i - 1])


def delay(k, vdd, vh, vl, nstage=18, meas=(12, 13, 14), wells="tied"):
    """Returns (delay per stage, raw crossings, switching energy per FO4 gate event).

    Energy: supply energy over the run minus the static power (mean of the settled start and end
    values) times the run length, divided by the number of chain stages that switched. It therefore
    includes charging the three load-gate inputs and the load gates' own switching."""
    vm = 0.5 * (vh + vl)
    res = {}
    for edge in ("rise", "fall"):
        a, b = (0, vdd) if edge == "rise" else (vdd, 0)
        tstop = 2e-9
        for _ in range(18):
            t0 = tstop * 0.02
            tr = min(t0, 20e-12)
            body = (f"vin s0 0 pwl(0 {a} {t0} {a} {t0+tr} {b})\nvinb sb0 0 pwl(0 {b} {t0} {b} {t0+tr} {a})\n")
            for n in range(nstage):
                body += flsl_inv(f"x{n}", f"s{n}", f"sb{n}", f"s{n+1}", f"sb{n+1}", k, wells)
                for j in range(3):
                    body += flsl_inv(f"l{n}_{j}", f"s{n+1}", f"sb{n+1}", f"lq{n}_{j}", f"lqb{n}_{j}", k, wells)
            save = "i(vdd) " + " ".join(f"v(s{n})" for n in range(nstage + 1))
            # gear integration: trapezoidal rings on the supply current over the multi-second FLSL
            # windows and corrupts the energy integral (delays agree to 0.1 %)
            net = HEAD.replace(".options", ".options method=gear").format(lib=LIB, vdd=vdd, abstol=1e-18) + body + \
                f".control\ntran {tstop/20000} {tstop} 0 {tstop/20000}\nwrdata @DIR@/w.txt {save}\n.endc\n.end\n"
            w = run(net, ["w.txt"])[0]
            t = w[:, 0]
            p = -vdd * w[:, 1]
            v = w[:, 3::2]
            ds = []
            for n in meas:
                rin = (edge == "rise") == (n % 2 == 0)  # stage-n input direction
                ti = _cross(t, v[:, n], vm, rin)
                to = _cross(t, v[:, n + 1], vm, not rin)
                ds.append(to - ti)
            if np.all(np.isfinite(ds)) and (t[-1] > 3 * (max(ds) * (max(meas) + 2) + t0)):
                break
            tstop *= 10
        res[edge] = dict(zip(meas, ds))
        # trapezoidal integration rings sample-to-sample once the chain has settled, so the settled
        # end power is the time-average over the last 10 % of the window (the start is the DC point)
        e_tot = float(np.sum(0.5 * (p[1:] + p[:-1]) * np.diff(t)))
        tail = t >= t[0] + 0.9 * (t[-1] - t[0])
        p_end = float(np.sum(0.5 * (p[1:] + p[:-1]) * np.diff(t) * tail[1:]) / (t[-1] - t[tail][0]))
        e_stat = 0.5 * (p[0] + p_end) * (t[-1] - t[0])
        res[edge]["energy"] = (e_tot - e_stat) / nstage
    per_stage = [0.5 * (res["rise"][n] + res["fall"][n]) for n in meas]
    e_sw = 0.5 * (res["rise"]["energy"] + res["fall"]["energy"])
    return float(np.mean(per_stage)), res, e_sw


def well_leakage(k, vdd, wells):
    """Reverse-leakage power of the guard wells of one FLSL inverter (2 rails x k guards), at full VDD."""
    nh = 2 * k * (wells in ("iso", "isoh", "dt"))
    nf = 2 * k * (wells in ("iso", "isof", "dt"))
    if not nh + nf:
        return 0.0
    net = HEAD.format(lib=LIB, vdd=vdd, abstol=1e-22) + \
        f"D1 0 vdd {DIO_PW} area={WELL_A} pj={WELL_P}\nD2 0 vdd {DIO_NW} area={WELL_A} pj={WELL_P}\n" + \
        ".control\nop\nwrdata @DIR@/o.txt @d1[id] @d2[id]\n.endc\n.end\n"
    r = run(net, ["o.txt"])[0][0]
    return vdd * (nh * abs(r[1]) + nf * abs(r[3]))


def dnw_leakage(area, perim, vdd):
    """Leakage power of one deep-n-well (at VDD) to p-substrate junction of the given size (um)."""
    net = HEAD.format(lib=LIB, vdd=vdd, abstol=1e-22) + f"D1 0 vdd {DIO_DN} area={area} pj={perim}\n" + \
        ".control\nop\nwrdata @DIR@/o.txt i(vdd)\n.endc\n.end\n"
    return float(-vdd * run(net, ["o.txt"])[0][0][1])


def main():
    """python3 flsl_k.py [--wells tied,iso] [--k 0,1,2,3] [--out file.json] VDD [VDD ...]"""
    args, vdds, opt = sys.argv[1:], [], {"--wells": "tied", "--k": "0,1,2,3", "--out": "results_k.json"}
    while args:
        a = args.pop(0)
        if a in opt:
            opt[a] = args.pop(0)
        else:
            vdds.append(float(a))
    vdds = vdds or [1.8]
    jobs = [(w, k, v) for w in opt["--wells"].split(",") for v in vdds for k in map(int, opt["--k"].split(","))
            if not (w != "tied" and k == 0)]

    def one(j):
        w, k, v = j
        lk = leakage(k, v, wells=w)
        lk["well"] = well_leakage(k, v, w)
        lk["total"] += lk["well"]
        functional = (lk["vh"] - lk["vl"]) > 0.1 * v
        d, raw, e = delay(k, v, lk["vh"], lk["vl"], wells=w) if functional else (float("nan"), {}, float("nan"))
        print(f"{w:4s} VDD={v} k={k}: leak {lk['total']*1e12:.4g} pW (channel {lk['channel']*1e12:.3g}), "
              f"levels {lk['vl']:.3f}-{lk['vh']:.3f} V, delay {d*1e9:.4g} ns, E_sw {e*1e15:.4g} fJ, "
              f"LDP {lk['total']*d*1e21:.4g} zJ", flush=True)
        return dict(wells=w, k=k, vdd=v, delay=d, energy=e, functional=bool(functional),
                    raw={ed: {str(n): x for n, x in r.items()} for ed, r in raw.items()}, **lk)

    with ThreadPoolExecutor(int(os.environ.get("JOBS", 8))) as ex:
        out = list(ex.map(one, jobs))
    json.dump(out, open(os.path.join(HERE, opt["--out"]), "w"), indent=1)


if __name__ == "__main__":
    main()
