# FLSL: FDSOI reproduction and SKY130 studies

Two ngspice studies of **feedforward leakage suppression logic (FLSL)**:

1. **`repro/`**: behavioural reproduction of arXiv:2608.13189, *Enabling Ultra-Low-Power
   Always-On Feedforward Leakage Suppression Logic Circuits with FDSOI*. It uses BSIM4 cards
   calibrated to the paper's device data for 22 nm FDSOI (LVT/HVT/UHVT) and 28 nm bulk.
2. **`sky130/`**: five follow-up studies of the FLSL inverter in the open SkyWater 130 nm PDK
   ([`sky130/README.md`](sky130/README.md) explains each one step by step):
   - **guards per path**: k = 0–3 series headers and footers; leakage, delay, leakage × delay;
   - **isolated-well guards**: can removing the body effect make bulk FLSL faster?
   - **lowest power at a required clock rate**: FLSL vs CMOS for an always-on block;
   - **why bulk FLSL is slow, and device choice**: wider, LVT and native-Vt guards and core devices;
   - **process corners and temperature**: TT/FF/SS at 25 and 85 °C.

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
| SKY130: isolated-well guards | levels stay 0.2–0.5 V off the rail; 0.5–8 nW/gate, 120–340× *worse* than CMOS |
| SKY130: lowest power at a required clock, standard devices | FLSL k = 1 at 0.6 V below ≈0.12 Hz (≈700× less than the best CMOS); CMOS above |
| SKY130: why FLSL is slow | logic high settles at ≈1 V<sub>th</sub> (0.55 V at V<sub>DD</sub> = 1.2 V), so every device switches in subthreshold |
| SKY130: native-Vt headers + LVT footers/core | full swing; 4 µs instead of 56 ms per stage (≈14,000×) at ≈5 fW/gate; clocked chain runs at ≈10 kHz |
| SKY130: lowest power at a required clock, best devices | FLSL wins up to ≈1.4 kHz (8–740× less than the best CMOS) at TT, 25 °C |
| SKY130: corners and temperature | FLSL wins at TT/FF (up to 245 kHz at FF, 85 °C) but loses 2.5–7× at SS; worst-case leakage (FF, 85 °C) ≈1700× below CMOS; standard FLSL fails at SS |

![SKY130 k-sweep](sky130/flsl_k_sweep.png)
![Lowest power vs required clock](sky130/fclk.png)
![Lowest power vs required clock, with device choice](sky130/fclk_devices.png)

## Layout

```
repro/            paper reproduction
  flsl/           models.py (BSIM4 cards), cells.py (FLSL/CMOS netlists), sim.py (leakage, delay)
  run_all.py      runs every experiment -> results/results.json   (~45 min)
  plot.py         figures -> figs/, results/system.json
  site/           HTML report page
sky130/           SKY130 studies (see sky130/README.md)
  flsl_k.py       netlists (k guards, well options), leakage, delay, switching energy
  plot_k.py       guard-count figure       -> flsl_k_sweep.png
  wells_check.py  isolated-well DC check   -> wells_check.json, plot_wells.py -> wells.png
  fclk.py         power vs required clock  -> fclk.png, fclk.json
  guard_speed.py  device-choice variants   -> guard_speed.json; guard_check.py (checks)
  fclk_devices.py power vs clock, variants -> fclk_devices.png, fclk_devices.json
  corners.py      corners x temperature    -> corners.json
  get_pdk.sh      copies the SKY130A ngspice models out of the iic-osic-tools Docker image
report/           make_report.py -> FLSL_report.pdf
```

## Running

You need ngspice ≥ 42 on your PATH, plus Python 3 with numpy and matplotlib (and reportlab for the report).

```bash
cd repro && python3 run_all.py && python3 plot.py
cd ../sky130 && ./get_pdk.sh            # or: export SKY130A=/path/to/sky130A
python3 flsl_k.py 1.8 1.2 0.9 && python3 plot_k.py
python3 wells_check.py && python3 plot_wells.py
python3 flsl_k.py --out results_tied_e.json 1.8 1.2 0.9 0.6 && python3 fclk.py
python3 guard_speed.py all 1.8 1.2 0.9 0.6 && python3 fclk_devices.py
python3 corners.py
cd .. && python3 report/make_report.py
```

The paper PDF and the SKY130 PDK are not checked in. Get the paper from
<https://arxiv.org/abs/2608.13189>.

## Caveats

- Part A uses calibrated behavioural models, not a foundry PDK. The leakage temperature
  coefficient does not match the paper.
- SKY130 Studies 1–4 use the TT corner at 25 °C. Study 5 adds global FF/SS corners and 85 °C, but no
  Monte Carlo. The best FLSL cell uses larger native and LVT devices. The GIDL/junction split
  is taken by difference from the exact supply power. Several isolated-well variants can't be
  solved physically with the SKY130 models. FLSL switching energy resolved only at 0.6 and
  1.2 V, and the clock-rate result is shown not to depend on it.
