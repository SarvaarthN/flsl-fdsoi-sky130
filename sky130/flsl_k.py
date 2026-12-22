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
LIB = os.path.join(HERE, "fet_tt.spice")
_REF = os.path.join(PDK, "libs.ref", "sky130_fd_pr", "spice")
_LIB_TEXT = (
    "* Minimal SKY130 TT corner: 1.8V nfet/pfet only (extracted from sky130.lib.spice tt)\n"
    ".param mc_mm_switch=0\n.param mc_pr_switch=0\n"
    + "".join(f'.include "{os.path.join(_REF, f)}"\n' for f in (
        "sky130_fd_pr__nfet_01v8__tt.pm3.spice", "sky130_fd_pr__nfet_01v8__mismatch.corner.spice",
        "sky130_fd_pr__pfet_01v8__tt.corner.spice", "sky130_fd_pr__pfet_01v8__mismatch.corner.spice"))
    + f'.include "{os.path.join(PDK, "libs.tech", "ngspice", "all.spice")}"\n')
if not os.path.exists(LIB) or open(LIB).read() != _LIB_TEXT:
    with open(LIB, "w") as f:
        f.write(_LIB_TEXT)
W, L = 0.42, 0.15
AD, PD = W * 0.29, 2 * (W + 0.29)
N, P = "sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"
SPICEINIT = "set ngbehavior=hsa\nset skywaterpdk\nset ng_nomodcheck\noption noinit\noption klu\n"


def fet(name, typ, d, g, s, b):
    return f"X{name} {d} {g} {s} {b} {typ} w={W} l={L} ad={AD:.4f} as={AD:.4f} pd={PD:.3f} ps={PD:.3f}\n"


def flsl_inv(x, i, ib, q, qb, k):
    out = ""
    for tag, a, ab, y in (("d", i, ib, q), ("i", ib, i, qb)):
        top = "vdd"
        for j in range(k):  # NMOS header stack
            nxt = f"{x}_h{tag}{j+1}"
            out += fet(f"{x}{tag}h{j}", N, top, ab, nxt, "0")
            top = nxt
        bot = "0"
        nodes = [f"{x}_f{tag}{j}" for j in range(k)]  # nodes[0] = N_LD
        nld = nodes[0] if k else "0"
        for j in range(k):  # PMOS footer stack, N_LD -> ... -> GND
            lo = nodes[j + 1] if j + 1 < k else "0"
            out += fet(f"{x}{tag}f{j}", P, nodes[j], ab, lo, "vdd")
        out += fet(f"{x}{tag}pu", P, y, a, top, "vdd")
        out += fet(f"{x}{tag}pd", N, y, a, nld, "0")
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


HEAD = ("* flsl k-sweep\n.include {lib}\n.options gmin=1e-22 abstol={abstol} vntol=1e-9 reltol=1e-5 temp=25 tnom=25 "
        "itl1=3000 itl4=300\nvdd vdd 0 {vdd}\n")


# --------------------------------------------------------------------------- leakage
def leakage(k, vdd, nstage=50):
    body = f"vin s0 0 0\nvinb sb0 0 {vdd}\n"
    for n in range(nstage):
        body += flsl_inv(f"x{n}", f"s{n}", f"sb{n}", f"s{n+1}", f"sb{n+1}", k)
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


def delay(k, vdd, vh, vl, nstage=18, meas=(12, 13, 14)):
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
                body += flsl_inv(f"x{n}", f"s{n}", f"sb{n}", f"s{n+1}", f"sb{n+1}", k)
                for j in range(3):
                    body += flsl_inv(f"l{n}_{j}", f"s{n+1}", f"sb{n+1}", f"lq{n}_{j}", f"lqb{n}_{j}", k)
            save = " ".join(f"v(s{n})" for n in range(nstage + 1))
            net = HEAD.format(lib=LIB, vdd=vdd, abstol=1e-18) + body + \
                f".control\ntran {tstop/20000} {tstop} 0 {tstop/20000}\nwrdata @DIR@/w.txt {save}\n.endc\n.end\n"
            w = run(net, ["w.txt"])[0]
            t = w[:, 0]
            v = w[:, 1::2]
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
    per_stage = [0.5 * (res["rise"][n] + res["fall"][n]) for n in meas]
    return float(np.mean(per_stage)), res


def main():
    vdds = [float(x) for x in (sys.argv[1:] or ["1.8"])]
    jobs = [(k, v) for v in vdds for k in range(4)]

    def one(j):
        k, v = j
        lk = leakage(k, v)
        functional = (lk["vh"] - lk["vl"]) > 0.1 * v
        d, raw = delay(k, v, lk["vh"], lk["vl"]) if functional else (float("nan"), {})
        print(f"VDD={v} k={k}: leak {lk['total']*1e12:.4g} pW (channel {lk['channel']*1e12:.3g}, "
              f"junction {lk['junction']*1e12:.3g}, gidl {lk['gidl']*1e12:.3g}, check {lk['check']:.4f}), levels {lk['vl']:.3f}-{lk['vh']:.3f} V, "
              f"delay {d*1e9:.4g} ns, LDP {lk['total']*d*1e21:.4g} zJ", flush=True)
        return dict(k=k, vdd=v, delay=d, functional=bool(functional), raw={e: {str(n): x for n, x in r.items()} for e, r in raw.items()}, **lk)

    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(one, jobs))
    json.dump(out, open(os.path.join(HERE, "results_k.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
