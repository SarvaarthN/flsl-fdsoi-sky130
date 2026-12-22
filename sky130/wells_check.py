"""Experiment 2: can isolating the guards' wells (removing the body effect) speed up bulk FLSL?

For each well option (flsl_k.flsl_inv `wells`) and supply, solve the DC state of a 16-stage
k = 1 chain driven by an ideal logic input, at two gmin values. A feed-forward chain has exactly
one DC state for a given input, so the per-stage output levels show whether the logic level
regenerates (settles at distinct high/low values) or decays to mid-rail.

A solution is accepted as physical only if it converges, the supply power is positive, every
node stays within [-10 mV, VDD + 10 mV], and the two gmin values agree.

    python3 wells_check.py  -> wells_check.json
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import flsl_k as f

NST = 16


def chain(k, vdd, w, gmin):
    body = f"vin s0 0 0\nvinb sb0 0 {vdd}\n" + "".join(
        f.flsl_inv(f"x{n}", f"s{n}", f"sb{n}", f"s{n+1}", f"sb{n+1}", k, w) for n in range(NST))
    h = f.HEAD.replace("gmin=1e-22", f"gmin={gmin}").format(lib=f.LIB, vdd=vdd, abstol=1e-22)
    vec = " ".join(f"v(s{n})" for n in range(NST + 1)) + " " + " ".join(f"v(sb{n})" for n in range(NST + 1))
    r = f.run(h + body + f".control\nop\nwrdata @DIR@/o.txt i(vdd) i(vinb) {vec}\n.endc\n.end\n", ["o.txt"])[0][0][1::2]
    return float(-vdd * (r[0] + r[1]) / NST), [float(x) for x in r[2:2 + NST + 1]], [float(x) for x in r[3 + NST:]]


def one(job):
    vdd, w = job
    sols = {}
    for g in ("1e-22", "1e-16"):
        try:
            sols[g] = chain(1, vdd, w, g)
        except Exception:
            sols[g] = None
    a, b = sols["1e-22"], sols["1e-16"]
    physical = bool(a and b and a[0] > 0 and b[0] > 0
                    and min(a[1] + a[2]) > -0.01 and max(a[1] + a[2]) < vdd + 0.01
                    and abs(a[0] - b[0]) < 0.2 * abs(a[0]) + 1e-15)
    out = dict(vdd=vdd, wells=w, physical=physical, converged=bool(a))
    if a:
        lo_hi = sorted([a[1][-2], a[1][-1]])
        out.update(P_gate=a[0], levels=a[1], swing_end=lo_hi[1] - lo_hi[0])
    print(f"{w:5s} {vdd} V: physical={physical} " + (f"P/gate={a[0]:.3g} W, swing at stage 16 = {out['swing_end']:.2f} V"
                                                     if a else "no convergence"), flush=True)
    return out


if __name__ == "__main__":
    jobs = [(v, w) for v in (1.8, 1.2, 0.9, 0.6) for w in ("tied", "iso", "isoh", "isof", "dt")]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, jobs))
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wells_check.json"), "w"), indent=1)
