"""Sanity checks for the guard_speed.py variants.

1. Physical-solution check (as in wells_check.py): the leakage operating point at gmin = 1e-22 and
   1e-20 must agree (1e-16 itself injects fW, the size of the leakage being measured), supply power must be positive and every node within the rails.
2. Clocked test: drive an 18-stage FO4 chain with a square wave of frequency f for 6 periods and
   check that stage 15 still covers 30 % -> 70 % of its own settled swing in every period from the
   third on (a throughput test, independent of the delay definition; latency may exceed a period).

python3 guard_check.py VARIANT VDD F1 [F2 ...]   -> one JSON line
"""
import json
import sys

import numpy as np

import flsl_k as F
import guard_speed as G


def phys(k, vdd):
    out = {}
    head0 = F.HEAD
    for g in ("1e-22", "1e-20"):
        F.HEAD = head0.replace("gmin=1e-22", f"gmin={g}")
        try:
            lk = F.leakage(k, vdd)
            out[g] = lk
        except RuntimeError:
            out[g] = None
    F.HEAD = head0
    a, b = out["1e-22"], out["1e-20"]
    ok = bool(a and b and a["total"] > 0 and abs(a["total"] - b["total"]) < 0.05 * abs(a["total"]) + 1e-17
              and -0.01 <= a["vl"] and a["vh"] <= vdd + 0.01)
    return dict(phys_ok=ok, leak_22=a and a["total"], leak_20=b and b["total"], vh=a and a["vh"], vl=a and a["vl"])


def clocked(k, vdd, f, vl, vh, nstage=18, nper=6, probe=15):
    T = 1 / f
    tr = min(T / 200, 1e-9)
    tstop = nper * T
    body = (f"vin s0 0 pulse(0 {vdd} {T/2} {tr} {tr} {T/2-tr} {T})\n"
            f"vinb sb0 0 pulse({vdd} 0 {T/2} {tr} {tr} {T/2-tr} {T})\n")
    for n in range(nstage):
        body += F.flsl_inv(f"x{n}", f"s{n}", f"sb{n}", f"s{n+1}", f"sb{n+1}", k)
        for j in range(3):
            body += F.flsl_inv(f"l{n}_{j}", f"s{n+1}", f"sb{n+1}", f"lq{n}_{j}", f"lqb{n}_{j}", k)
    net = F.HEAD.replace(".options", ".options method=gear").format(lib=F.LIB, vdd=vdd, abstol=1e-18) + body + \
        f".control\ntran {T/400} {tstop} 0 {T/400}\nwrdata @DIR@/w.txt v(s0) v(s{probe})\n.endc\n.end\n"
    w = F.run(net, ["w.txt"])[0]
    t, vin, vout = w[:, 0], w[:, 1], w[:, 3]
    # throughput test (latency may exceed a period: wave pipelining is fine): in every period from the
    # third on, the probed output must cover 30 % -> 70 % of its own settled swing (vl..vh)
    good, worst = True, 1.0
    for p in range(2, nper):
        m = (t >= p * T) & (t < (p + 1) * T)
        hi, lo = ((vout[m].max() - vl) / (vh - vl), (vout[m].min() - vl) / (vh - vl))
        worst = min(worst, hi - 0.7, 0.3 - lo)
        good &= hi > 0.7 and lo < 0.3
    return dict(f=f, pass_=bool(good), worst_margin=float(worst))


def main():
    v, vdd, fs = sys.argv[1], float(sys.argv[2]), [float(x) for x in sys.argv[3:]]
    k, g, c, _ = G.VARIANTS[v]
    F.GUARD.update(g)
    F.CORE.update(c)
    r = dict(variant=v, vdd=vdd, **phys(k, vdd))
    r["clock"] = []
    for f in fs:
        try:
            r["clock"].append(clocked(k, vdd, f, r["vl"], r["vh"]))
        except RuntimeError as e:
            r["clock"].append(dict(f=f, pass_=None, err=str(e)[-300:]))
    print(json.dumps(r), flush=True)


if __name__ == "__main__":
    main()
