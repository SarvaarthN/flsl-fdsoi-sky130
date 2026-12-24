"""Why is SKY130 FLSL so slow, and can device choice fix it?

Diagnosis (see README): in a chain of FLSL gates the logic-high level settles near one threshold
voltage (about 0.5 V at VDD = 1.2 V). The pull-up PMOS takes its source from the NMOS header, so
its |Vgs| never exceeds that level and it stays in subthreshold; the pull-down NMOS is gated by
the same weak high. Every device in the switching path is subthreshold, so delay is tens of ms
and nearly independent of VDD.

This script reruns the k = 1 FLSL inverter (and CMOS references) with different device choices:
wider guards, low-Vt (LVT) guards and/or core devices, and native (zero-Vt) NMOS headers.

python3 guard_speed.py VARIANT [VDD ...]   -> prints one JSON line per VDD
python3 guard_speed.py all [VDD ...]       -> runs every variant in parallel, writes guard_speed.json
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import flsl_k as F

HERE = os.path.dirname(os.path.abspath(__file__))
NL, PL, NN = "sky130_fd_pr__nfet_01v8_lvt", "sky130_fd_pr__pfet_01v8_lvt", "sky130_fd_pr__nfet_03v3_nvt"
W, L = F.W, F.L
STD = dict(n=F.N, p=F.P, wn=W, ln=L, wp=W, lp=L)
LVT = dict(n=NL, p=PL, wn=W, ln=L, wp=W, lp=0.35)  # SKY130 LVT PMOS minimum L is 0.35 um

# name: (k, guard devices, core devices, description)
VARIANTS = {
    "base":        (1, STD, STD, "FLSL, standard devices (as in the k-sweep)"),
    "gw4":         (1, dict(STD, wn=4 * W, wp=4 * W), STD, "FLSL, guards 4x wider"),
    "gw10":        (1, dict(STD, wn=10 * W, wp=10 * W), STD, "FLSL, guards 10x wider"),
    "lvt_guard":   (1, LVT, STD, "FLSL, LVT guards"),
    "lvt_core":    (1, STD, LVT, "FLSL, LVT core (pull-up/pull-down)"),
    "lvt_all":     (1, LVT, LVT, "FLSL, all devices LVT"),
    "nat_head":    (1, dict(STD, n=NN, wn=1.0, ln=0.5), STD, "FLSL, native-Vt NMOS headers"),
    "nat_head_lvt": (1, dict(LVT, n=NN, wn=1.0, ln=0.5), LVT, "FLSL, native headers + LVT footers and core"),
    "cmos":        (0, STD, STD, "CMOS reference, standard devices"),
    "cmos_lvt":    (0, STD, LVT, "CMOS reference, LVT devices"),
}


def one(variant, vdd):
    k, g, c, desc = VARIANTS[variant]
    F.GUARD.update(g)
    F.CORE.update(c)
    lk = F.leakage(k, vdd)
    functional = (lk["vh"] - lk["vl"]) > 0.1 * vdd
    d, raw, e = F.delay(k, vdd, lk["vh"], lk["vl"]) if functional else (float("nan"), {}, float("nan"))
    return dict(variant=variant, desc=desc, k=k, vdd=vdd, leak=lk["total"], vh=lk["vh"], vl=lk["vl"],
                functional=bool(functional), delay=d, energy=e,
                raw={ed: {str(n): x for n, x in r.items()} for ed, r in raw.items()})


def main():
    name, vdds = sys.argv[1], [float(v) for v in sys.argv[2:]] or [1.2, 0.6]
    if name != "all":
        with ThreadPoolExecutor(len(vdds)) as ex:  # same variant in every thread: shared globals are safe
            for r in ex.map(lambda v: one(name, v), vdds):
                print(json.dumps(r), flush=True)
        return

    def sub(v):
        p = subprocess.run([sys.executable, __file__, v] + [str(x) for x in vdds], cwd=HERE,
                           capture_output=True, text=True)
        rows = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
        if not rows:
            print(v, "FAILED\n", p.stderr[-1500:], flush=True)
        for r in rows:
            print(f"{r['variant']:13s} VDD={r['vdd']}: leak {r['leak']*1e15:9.4g} fW  levels {r['vl']:.3f}-{r['vh']:.3f} V"
                  f"  delay {r['delay']*1e9:10.4g} ns", flush=True)
        return rows

    with ThreadPoolExecutor(int(os.environ.get("JOBS", 5))) as ex:
        out = [r for rows in ex.map(sub, VARIANTS) for r in rows]
    json.dump(out, open(os.path.join(HERE, "guard_speed.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
