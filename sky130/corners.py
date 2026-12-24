"""Process-corner and temperature robustness of the guard_speed.py variants.

Runs guard_speed.py (one variant, one VDD per job) under CORNER in {tt, ff, ss} and TEMP in {25, 85},
then the block analysis of fclk_devices.py for each condition (lowest-power choice by required clock).

    python3 corners.py            -> corners.json (+ prints a summary)
    python3 corners.py --report   -> summary from an existing corners.json
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CONDS = [("tt", 25), ("tt", 85), ("ff", 25), ("ff", 85), ("ss", 25), ("ss", 85)]
VARS = ["base", "lvt_guard", "nat_head_lvt", "cmos", "cmos_lvt"]
VDDS = [1.2, 0.9, 0.6]
OUT = os.path.join(HERE, "corners.json")
PART = os.path.join(HERE, "corners_partial.jsonl")  # one line per finished job, so a restart resumes


def job(j):
    c, t, v, vdd = j
    env = dict(os.environ, CORNER=c, TEMP=str(t))
    p = subprocess.run([sys.executable, os.path.join(HERE, "guard_speed.py"), v, str(vdd)], cwd=HERE, env=env,
                       capture_output=True, text=True)
    rows = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
    if not rows:
        print(f"{c} {t}C {v} {vdd}: FAILED {p.stderr[-400:]}", flush=True)
        return None
    r = dict(rows[0], corner=c, temp=t)
    with open(PART, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(f"{c} {t:2d}C {v:13s} {vdd}: leak {r['leak']*1e15:10.4g} fW  levels {r['vl']:.3f}-{r['vh']:.3f}"
          f"  delay {r['delay']:.3g} s", flush=True)
    return r


def report(rows):
    import fclk
    import fclk_devices as FD
    FD.fclk.name = lambda d: f"{d['style']}, {d['vdd']:g} V"
    summary = {}
    for c, t in CONDS:
        sel = [dict(r) for r in rows if r and r["corner"] == c and r["temp"] == t and r["functional"]]
        for d in sel:
            d["style"] = FD.KEEP[d["variant"]]
            d["total"] = d["leak"]
            win = d["delay"] * 18 * 3
            d["energy_measured"] = d["k"] == 0 or (0 < d["energy"] < 1e-12 and win < 10e-3)
            if not d["energy_measured"]:
                d["energy"] = 113e-15 * (d["vdd"] / 1.2) ** 2
        if not sel:
            continue
        _, best, ok = fclk.envelope(sel)
        bands = fclk.bands(sel, best, ok)
        flsl_to = max([b for lab, a, b in bands if lab.startswith("FLSL")], default=0.0)
        ratios = {}
        for f in (0.01, 1, 10, 100):
            ps = [(float(fclk.block_power(d, np.array([f]))[0][0]), d["style"]) for d in sel]
            ps = [p for p in ps if p[0] == p[0]]
            fl = [p[0] for p in ps if p[1].startswith("FLSL")]
            cm = [p[0] for p in ps if p[1].startswith("CMOS")]
            ratios[f] = (min(cm) / min(fl)) if fl and cm else None
        summary[f"{c} {t}C"] = dict(flsl_wins_up_to_Hz=flsl_to, cmos_over_flsl=ratios,
                                    bands=[dict(config=l, f_from=a, f_to=b) for l, a, b in bands])
        print(f"\n== {c} {t} C: FLSL lowest-power up to {flsl_to:.3g} Hz;  CMOS/FLSL at 0.01/1/10/100 Hz: "
              + " / ".join("-" if x is None else f"{x:.3g}" for x in ratios.values()))
        for l, a, b in bands:
            if a < 1e7:
                print(f"     {a:9.3g} – {b:9.3g} Hz : {l}")
    return summary


def main():
    if "--report" in sys.argv:
        rows = json.load(open(OUT))["rows"]
    else:
        done = [json.loads(l) for l in open(PART)] if os.path.exists(PART) else []
        have = {(r["corner"], r["temp"], r["variant"], r["vdd"]) for r in done}
        jobs = [(c, t, v, vdd) for c, t in CONDS for v in VARS for vdd in VDDS if (c, t, v, vdd) not in have]
        print(f"{len(have)} jobs already done, {len(jobs)} to run", flush=True)
        # slow variants first so the pool stays busy
        jobs.sort(key=lambda j: VARS.index(j[2]) > 2)
        with ThreadPoolExecutor(int(os.environ.get("JOBS", 14))) as ex:
            rows = done + [r for r in ex.map(job, jobs)]
        json.dump({"rows": rows}, open(OUT, "w"), indent=1)
    s = report(rows)
    d = json.load(open(OUT))
    d["summary"] = s
    json.dump(d, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
