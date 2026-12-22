# FLSL in SKY130: what I did, why, and what it shows

This folder holds three ngspice studies of the **feedforward leakage suppression logic (FLSL)**
inverter in the open SkyWater 130 nm process. They follow on from the 22 nm FDSOI paper
reproduction in [`../repro`](../repro). The full write-up, with both parts, is
[`../report/FLSL_report.pdf`](../report/FLSL_report.pdf).

All three studies use the same setup:

| Setting | Value |
|---|---|
| Transistors | `sky130_fd_pr__{n,p}fet_01v8`, TT corner, 25 °C |
| Size | every device W/L = 0.42/0.15 µm |
| Simulator | ngspice 45 |
| gmin | 10⁻²² S |

The gmin setting matters. At ngspice's default of 10⁻¹² S, the solver injects pA of fake
current, which is far more than the fW-level leakage being measured.

## Background in one paragraph

An FLSL gate is dual-rail. Each rail is a CMOS gate with two extra "guard" transistors: an NMOS
**header** between VDD and the pull-up, and a PMOS **footer** between the pull-down and ground.
The opposite rail drives both guards. When a rail's network is off, its guard is off too. The
node between them then drifts until the guard's gate-source voltage goes negative
(*super-cutoff*), and its subthreshold leakage falls by orders of magnitude. There are two
costs. The output swing is degraded: the high level is about VDD − V<sub>th</sub>. And the
gate switches only on subthreshold current, so it is very slow.

---

## Study 1: how many guards per path? (`flsl_k.py`, `plot_k.py`)

**Question.** If one header and one footer remove most of the leakage, do more help?

**What I built.** Each rail gets **k** NMOS headers and **k** PMOS footers in series:
- k = 0 is plain dual-rail CMOS.
- k = 1 is standard FLSL.
- k = 2 and k = 3 stack more guards.

**How it is measured.**

| Quantity | Method |
|---|---|
| Leakage | DC supply power of a 50-stage chain, per gate. Total is exact. |
| Leakage split | Channel (subthreshold) part from each transistor's current × voltage; the rest is GIDL + junction, by difference. |
| Delay | 18-stage FO4 chain started from its idle steady state. Time between a stage's input and output crossing the middle of the settled logic levels, averaged over rising and falling edges. |
| Functional | Settled swing > 10% of VDD. |

The simulation window grows ×10 at a time until every crossing appears, because guarded gates
take milliseconds to switch.

**Result** ([`flsl_k_sweep.png`](flsl_k_sweep.png)). At 1.8 V:

| k | Leakage/gate | Delay/stage | Logic levels |
|---|---|---|---|
| 0 | 22.8 pW | 72 ps | 0 – 1.8 V |
| 1 | 0.10 pW (÷229) | 90 ms | 0.02 – 0.74 V |
| 2 | 0.072 pW (÷1.38) | 438 ms | 0.08 – 0.30 V |
| 3 | 0.058 pW | fails | 0.153 – 0.156 V |

- **Leakage flattens after k = 1.** The first guard pair cuts channel leakage from 91% of the
  total to about 2%. What remains is GIDL and junction leakage, mostly in the PMOS footers. That
  current flows *around* the stack, not through it, so more guards can't stop it. At 1.2 V,
  k = 2 even leaks more than k = 1.
- **Leakage × delay is lowest for plain CMOS (k = 0),** by 5–7 orders of magnitude. Among
  guarded designs, k = 1 is best. Guards in SKY130 are very slow for three reasons: the
  thresholds are high, the body effect (bodies tied to the rails) raises them further, and each
  guard is driven by the previous stage's degraded swing.

After Study 1, the open questions were whether the guards could be made faster (Study 2), and
whether leakage × delay is even the right yardstick for an always-on block (Study 3).

---

## Study 2: remove the body effect from the guards? (`wells_check.py`, `plot_wells.py`)

**Idea.** In SKY130 every NMOS body sits on ground and every PMOS body on VDD. A header's source
sits well above ground, so the body effect raises its threshold. That is one reason the guards
are slow. With a **deep n-well**, each guard can sit in its own isolated well, tied to its own
source. This removes the body effect, and it is the closest a bulk process gets to FDSOI's
back-gate control.

**Variants simulated** (option `wells=` in `flsl_k.flsl_inv`):

| Name | Header body | Footer body |
|---|---|---|
| `tied` (standard) | ground | VDD |
| `iso` | its own source (isolated p-well in deep n-well) | its own source (own n-well) |
| `isoh` / `isof` | isolate only the headers / only the footers | |
| `dt` | its own gate signal (dynamic-threshold MOS) | its own gate signal |

Each isolated well also brings a junction to ground or VDD. I model that junction as its
capacitance from the SKY130 diode model (2.4 fF per header well, 3.0 fF per footer well, for an
assumed 1.5 µm² well). Its reverse leakage is added separately: about 0.1 fW per gate, which
turned out to be negligible.

**A modelling problem I had to work around.** Instantiating the SKY130 well-diode models
directly made the fA-level operating point fail to converge. Worse, it sometimes converged to
impossible states: negative supply power, or nodes above VDD. Substituting capacitance plus
separately added leakage avoids this. Even so, several variants still give non-physical
solutions. `wells_check.py` therefore accepts a result only if all of these hold:

- it converges;
- the supply power is positive;
- every node stays between the rails;
- two different gmin values agree.

**Result** ([`wells.png`](wells.png), [`wells_check.json`](wells_check.json)). These are the
cases that pass the checks:

| VDD | Standard FLSL | Isolated-well FLSL | Plain CMOS |
|---|---|---|---|
| 1.8 V | 0.27 pW/gate, levels 0.03 – 0.79 V | **7.8 nW/gate**, levels 0.51 – 1.32 V | 22.8 pW |
| 0.9 V | 3.4 fW/gate, levels 0.00 – 0.47 V | **0.49 nW/gate**, levels 0.23 – 0.68 V | 4.1 pW |

(This check uses a 16-stage chain, which is why the standard-FLSL numbers differ slightly from
Study 1's 50-stage values.)

- **Isolating the guards destroys the leakage benefit.** The isolated chain keeps a logic swing,
  but its low level sits at 0.2–0.5 V instead of near 0 V. At that level the logic transistors
  never fully turn off, so a steady current flows from VDD to ground through every gate. Each
  gate then leaks 120–340× *more than plain CMOS*.
- **Why it happens.** In standard FLSL, the body effect is not just a speed penalty: it is part
  of what holds an off guard in super-cutoff and pulls the low level down to the rail. Remove it
  and the guard stops cutting the leakage path.
- **The other variants** (`isoh`, `isof`, `dt`, and `iso` at 1.2 and 0.6 V) give non-physical or
  non-converged solutions with these models. Where `isof` at 0.9 V and `isoh` at 0.6 V do solve
  cleanly, the logic level collapses to mid-rail. **Conclusion:** in bulk SKY130 there is no
  cheap well trick that buys FLSL speed without giving up its leakage advantage. FDSOI's
  advantage is a real one.

---

## Study 3: lowest power at a required clock rate (`fclk.py`)

**Question.** Leakage × delay treats leakage and speed as equally important. An always-on block
doesn't work that way: it has a clock rate it must meet, and among the gates fast enough for
that rate, the one with the lowest total power wins.

**Model.** A block of N gates with a critical path D FO4 stages deep and activity α:

```
f_max = 1 / (D · t_stage)                         (block can't run faster than this)
P(f)  = N · (P_leak + α · E_sw · f)               for f ≤ f_max
```

- `t_stage`, `P_leak` and `E_sw` come from `flsl_k.py` at 1.8, 1.2, 0.9 and 0.6 V. `E_sw` is the
  supply energy of one FO4 gate event, including current that flows straight from supply to
  ground during the transition.
- N, D and α are taken from the FIR filter in the paper reproduction: N ≈ 20,600 equivalent
  gates, D ≈ 134 stages, α ≈ 0.22. That way Part A and Part B describe the same block.
- Sensitivity rows check a shallower block (D = 20), a quieter block (α = 0.01), and FLSL
  switching energy ×10.

**Measuring the switching energy needed care.** For FLSL the transitions last tens of
milliseconds. With trapezoidal integration, the supply current rings from sample to sample over
those long windows, and the energy integral came out wrong (negative, or pJ). Gear integration
removes the ringing. It reproduces the CMOS energy to 0.1%, and gives the FLSL energy
consistently for rising and falling edges (113 vs 114 fJ at 1.2 V, k = 1).

**Result** ([`fclk.png`](fclk.png), [`fclk.json`](fclk.json)):

| Required clock | Lowest-power choice | Block power |
|---|---|---|
| below ≈ 0.12 Hz | **FLSL k = 1 at 0.6 V** | ≈ 57–64 pW (2.8 fW/gate idle) |
| 0.14 Hz – 0.2 MHz | CMOS at 0.6 V | ≈ 40 nW idle, rising with f |
| 0.2 – 9 MHz | CMOS at 0.9 V | ≈ 5–215 µW |
| 9 – 100 MHz | CMOS at 1.2 V, then 1.8 V | ≈ 0.4–11 mW |

- **Below about 0.1 Hz, FLSL wins by about 700×**: 57 pW against 40 nW for the best CMOS
  option, plain CMOS at 0.6 V. Above that clock, FLSL is not fast enough: 134 stages × 61 ms per
  stage is about 8 s per clock edge. CMOS then takes over immediately, because its power stays
  flat (leakage-dominated) all the way up to kHz.
- **k = 2 never wins.** It is slower than k = 1, and its leakage is no lower.
- **The answer is robust.** The winner bands are identical when FLSL switching energy is set to
  0 or to 20 pJ, and when activity drops to 0.01. A shallower block (20 stages) moves the
  crossover up to about 0.9 Hz. The only thing that sets the crossover is FLSL's maximum clock
  rate.
- **Why energy hardly matters for FLSL.** Even at its maximum clock, the energy an FLSL gate
  leaks in one clock period (P_leak × D × t_stage ≈ 30 fJ at 1.2 V) is about the same as the
  energy it spends switching (α·E ≈ 25 fJ). Leakage and speed are the two
  numbers that matter. That is also why I couldn't resolve the FLSL switching energy except at
  0.6 and 1.2 V (k = 1): it is buried under seconds of leakage.

---

## What it all means

1. **One guard per path is the right design** (Study 1). The first guard pair removes the
   subthreshold leakage. The leakage that remains goes around the stack (GIDL and junction), so
   more guards add slowness and swing loss without reducing it.
2. **In bulk SKY130 the body effect is part of how FLSL works** (Study 2). Isolating the guard
   wells to make them faster leaves the logic levels short of the rails. The gates then never
   fully turn off and leak 10⁵× more. Bulk has no back-gate knob comparable to FDSOI's.
3. **FLSL is the right choice only for blocks clocked below about 0.1–1 Hz** (Study 3). There it
   cuts block power by about 700× versus the best CMOS supply. Examples are wake-up timers,
   retention or watchdog logic, and slow sensor accumulators. Above that rate, CMOS at a reduced
   supply (0.6 V) is better. Leakage × delay hides this window completely, because it ranks
   CMOS first at every supply.
4. **This is the paper's argument, seen from the bulk side.** FDSOI keeps FLSL's leakage
   advantage and adds forward back-gate bias, which in Part A sped it up 35× for 1.6× leakage.
   That stretches FLSL's useful range from sub-Hz to tens of kHz. In SKY130 there is no
   equivalent, so FLSL stays a sub-Hz specialist.

**Caveats.**
- One corner (TT, 25 °C) and minimum-size devices only.
- Block parameters come from the reproduced FIR, not a synthesised SKY130 netlist.
- FLSL switching energy is measured only at 0.6 and 1.2 V. Elsewhere it is estimated, and the
  result is shown not to depend on it.
- Several isolated-well variants could not be simulated reliably with these models.

---

## Files

| File | What it does |
|---|---|
| `flsl_k.py` | Netlists (`flsl_inv` with `k` and `wells`), leakage, delay, switching energy. `python3 flsl_k.py [--wells tied] [--k 0,1,2,3] [--out file.json] VDD ...` |
| `plot_k.py` | Study 1 figure, from `results_k.json` |
| `wells_check.py`, `plot_wells.py` | Study 2: DC check of the well variants, then its figure |
| `fclk.py` | Study 3: block power vs clock rate, from `results_tied_e.json` |
| `get_pdk.sh` | Copies the SKY130A ngspice models out of the `iic-osic-tools` Docker image (or set `SKY130A`) |
| `run_k.log`, `run_tied_e.log`, `wells_check.log` | Logs of the runs whose results are committed |

To reproduce:

```bash
./get_pdk.sh
python3 flsl_k.py 1.8 1.2 0.9 && python3 plot_k.py                                  # Study 1, ~25 min
python3 wells_check.py && python3 plot_wells.py                                     # Study 2, ~10 min
python3 flsl_k.py --k 0,1,2,3 --out results_tied_e.json 1.8 1.2 0.9 0.6 && python3 fclk.py   # Study 3, ~40 min
```
