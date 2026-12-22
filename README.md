# FLSL: FDSOI reproduction and SKY130 guard-count study

Two ngspice studies of **feedforward leakage suppression logic (FLSL)**:

1. **`repro/`**: behavioural reproduction of arXiv:2608.13189, *Enabling Ultra-Low-Power
   Always-On Feedforward Leakage Suppression Logic Circuits with FDSOI*. It uses BSIM4 cards
   calibrated to the paper's device data for 22 nm FDSOI (LVT/HVT/UHVT) and 28 nm bulk.
2. **`sky130/`**: an FLSL inverter in the open SkyWater 130 nm PDK with k = 0–3 guards
   (series NMOS headers and PMOS footers) per path, sweeping leakage, delay and leakage × delay.

The full write-up is **[`report/FLSL_report.pdf`](report/FLSL_report.pdf)**.

## Main results

| | |
|---|---|
| FDSOI FLSL vs HVT CMOS inverter leakage | 7.8× lower (paper: 5.8×) |
| Supply with lowest FLSL leakage | 0.30 V (paper: ≈0.3 V) |
| Forward body bias on FLSL | 35× faster for 1.6× leakage (paper: >30×, ≈3×) |
| FIR leakage vs HVT / UHVT CMOS | 5.9× / 2.4× lower (paper: 6.9× / 1.83×) |
| SKY130: leakage vs k | 229× drop from k = 0 to 1, then flat (÷1.38, ÷1.25 at 1.8 V); k = 3 non-functional |
| SKY130: leakage × delay | lowest at k = 0; among guarded variants k = 1 at every V<sub>DD</sub> |

![SKY130 k-sweep](sky130/flsl_k_sweep.png)

## Layout

```
repro/            paper reproduction
  flsl/           models.py (BSIM4 cards), cells.py (FLSL/CMOS netlists), sim.py (leakage, delay)
  run_all.py      runs every experiment -> results/results.json   (~45 min)
  plot.py         figures -> figs/, results/system.json
  site/           HTML report page
sky130/           SKY130 k-sweep
  flsl_k.py       netlists, leakage and delay sweep -> results_k.json   (~25 min)
  plot_k.py       -> flsl_k_sweep.png
  get_pdk.sh      copies the SKY130A ngspice models out of the iic-osic-tools Docker image
report/           make_report.py -> FLSL_report.pdf
```

## Running

You need ngspice ≥ 42 on your PATH, plus Python 3 with numpy and matplotlib (and reportlab for the report).

```bash
cd repro && python3 run_all.py && python3 plot.py
cd ../sky130 && ./get_pdk.sh            # or: export SKY130A=/path/to/sky130A
python3 flsl_k.py 1.8 1.2 0.9 && python3 plot_k.py
cd .. && python3 report/make_report.py
```

The paper PDF and the SKY130 PDK are not checked in. Get the paper from
<https://arxiv.org/abs/2608.13189>.

## Caveats

- Part A uses calibrated behavioural models, not a foundry PDK. The leakage temperature
  coefficient does not match the paper.
- Part B uses the TT corner, 25 °C, minimum-size devices and bodies tied to the rails.
  The GIDL/junction split is taken by difference from the exact supply power.
