# FLSL in SKY130: what I did, why, and what it shows

This folder holds five ngspice studies of the **feedforward leakage suppression logic (FLSL)**
inverter in the open SkyWater 130 nm process. They follow on from the 22 nm FDSOI paper
reproduction in [`../repro`](../repro). The full write-up, with both parts, is
[`../report/FLSL_report.pdf`](../report/FLSL_report.pdf).

Studies 1–3 use the same setup (Studies 4–5 change the devices, corner and temperature):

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
  guard is driven by the previous stage's degraded swing. Study 4 shows the last reason is the
  main one, and that it can be fixed with different devices.

After Study 1, the open questions were whether the guards could be made faster (Studies 2 and 4),
and whether leakage × delay is even the right yardstick for an always-on block (Study 3).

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

## Study 4: why is it so slow, and do other devices fix it? (`guard_speed.py`, `guard_check.py`, `fclk_devices.py`)

**Question.** Published bulk FLSL chips run at kHz, but Studies 1 and 3 found tens of ms per
stage. Is that a limit of FLSL in bulk, or of our device choice?

**What limits the speed.** I probed the node voltages inside the 18-stage chain at 1.2 V:
- The logic high settles at only **≈0.5 V**, about one threshold.
- Each pull-up PMOS takes its source from the NMOS header, so its gate-source voltage never
  exceeds that weak high.
- Each pull-down NMOS is gated by the same weak high.
- So every device in the switching path is subthreshold, and the drive is a few fA. Even the
  steep part of a transition is slow: 0.05 → 0.2 V takes about 30 ms.
- That is also why the delay barely changes with VDD (56 / 53 / 61 ms at 1.2 / 0.9 / 0.6 V): the
  levels, not the supply, set the drive.

**Variants simulated.** `flsl_k.py` gained `GUARD` and `CORE` settings for device type and size;
the defaults reproduce Studies 1–3 exactly. Results at TT, 25 °C, 1.2 V:

| Variant | Logic levels | Leakage/gate | Delay/stage | vs standard |
|---|---|---|---|---|
| Standard FLSL | 0.006 – 0.55 V | 4.0 fW | 56 ms | 1× |
| Guards 4× / 10× wider | up to 0.65 / 0.90 V | 14 / 28 fW | 42 / 20 ms | 1.3× / 2.7× |
| LVT core only | 0.006 – 0.32 V | 5.2 fW | 29 ms | fails at ≤ 0.9 V |
| Native-Vt NMOS headers only | 0.03 – 1.20 V | 17.5 fW | 0.69 ms | 81× |
| LVT guards / all-LVT | 0 – 1.18 V | 7.1 / 6.4 fW | 2.7 / 2.6 ms | ≈21× |
| **Native headers + LVT footers and core** | **0 – 1.20 V** | **5.3 fW** | **4.0 µs** | **≈14,000×** |
| CMOS / LVT CMOS | 0 – 1.20 V | 7.6 pW / 2.6 nW | 0.20 ns | |

The native NMOS is `nfet_03v3_nvt` (1.0/0.5 µm). The LVT PMOS minimum length is 0.35 µm.
Full results for all supplies are in [`guard_speed.json`](guard_speed.json) and
[`guard_speed.log`](guard_speed.log).

- **Wider guards barely help.** The high level only partly recovers.
- **Each low-threshold change fixes one side.**
  - Native headers lift the high level, but the standard PMOS footer still pulls down slowly.
  - LVT devices restore the swing, but the header keeps a real threshold.
  - Together they put the whole switching path in strong inversion, which is why the gains
    multiply.

**Checks** ([`guard_check.log`](guard_check.log)):
- **Physical-solution check.** Every variant passes: the DC solution is identical at gmin
  10⁻²² and 10⁻²⁰ S, supply power is positive, and all nodes are within the rails. A comparison
  at 10⁻¹⁶ S is meaningless here, because that gmin itself injects fW.
- **Clocked test.** A square wave drives the chain, and stage 15 must cover 30 → 70% of its own
  settled swing every period. This doesn't depend on how delay is defined. The fastest passing
  clock rates:

  | Variant | Passes |
  |---|---|
  | Standard FLSL | 0.3 Hz |
  | LVT guards / all-LVT | 3–10 Hz |
  | Native headers + LVT | **10 kHz** at 0.6 and 0.9 V; 1 kHz at 1.2 V |

  Native + LVT fails 1 kHz at 1.8 V, where the swing has a slow final tail.

**Lowest power at a required clock, redone** ([`fclk_devices.png`](fclk_devices.png),
[`fclk_devices.json`](fclk_devices.json)). This uses the same block as Study 3, with LVT CMOS
added as a fair rival.

- FLSL is now the lowest-power choice up to **≈1.35 kHz**, instead of 0.12 Hz. It wins by:

  | Required clock | FLSL power advantage over the best CMOS |
  |---|---|
  | 0.01 Hz | 740× |
  | 1 Hz | 220× |
  | 10 Hz | 52× |
  | 100 Hz | 8× |
  | 1 kHz | about equal |

- The crossover holds for a 20-stage block, for activity 0.01, and with FLSL switching energy set
  to 0.
- The old 20 pJ upper bound on switching energy no longer applies: for native + LVT it is now
  measured at 5–46 fJ.

![Lowest power vs clock, with device choice](fclk_devices.png)

---

## Study 5: process corners and temperature (`corners.py`)

**What was run.** The main variants, at 1.2, 0.9 and 0.6 V, under the TT, FF and SS corners at
25 °C and 85 °C: 90 runs. `flsl_k.py` reads `CORNER` (tt / ff / ss) and `TEMP` from the
environment. Results are in [`corners.json`](corners.json) and [`corners.log`](corners.log).

| Condition | FLSL is lowest-power up to | CMOS ÷ FLSL at 0.01 / 1 / 10 / 100 Hz |
|---|---|---|
| TT, 25 °C | 1.35 kHz | 737 / 223 / 52 / 7.7 |
| TT, 85 °C | 26 kHz | 86 / 86 / 86 / 81 |
| FF, 25 °C | 32 kHz | 44,000 / 18,000 / 3,900 / 550 |
| FF, 85 °C | 245 kHz | 1,770 / 1,760 / 1,750 / 1,640 |
| **SS, 25 °C** | **never** | 0.38 / 0.15 / 0.18 / 0.27 |
| **SS, 85 °C** | **never** | 0.41 / 0.41 / 0.40 / 0.37 |

**Why the corners split.**
- FLSL's leakage floor (junction and GIDL) is ≈3–7 fW/gate at 25 °C and ≈1.5–3 pW at 85 °C. It
  barely changes with the corner.
- CMOS leakage is dominated by the off-current of the minimum PMOS. In the SKY130 model at 1.2 V
  that current is 640 pA at FF, 6.3 pA at TT and 0.9 fA at SS.
- At SS, CMOS therefore leaks only 1–6 fW/gate, already as little as FLSL's floor, and FLSL's
  extra devices cost more than they save.
- FLSL delays shrink at FF and 85 °C (native + LVT: 30 ns/stage at FF, 85 °C; 55 µs at SS, 25 °C),
  so its winning range widens there.

**Worst case over all six conditions:**

| Design | Works everywhere? | Worst leakage/gate | Worst delay/stage |
|---|---|---|---|
| Standard FLSL | **no: levels collapse at SS** | 4.8 pW | — |
| FLSL, LVT guards, 0.6 V | yes | 1.6 pW (FF 85 °C) | 34 ms (SS 25 °C) |
| **FLSL, native + LVT, 1.2 V** | **yes** | **1.6 pW** (FF 85 °C) | **55 µs** (SS 25 °C) |
| CMOS, 0.6 V | yes | 2.75 nW (FF 85 °C) | 0.37 µs (SS 25 °C) |
| CMOS, 1.2 V | yes | 9.1 nW (FF 85 °C) | 0.4 ns |

**Worst-case sign-off.** Leakage budgets are set at the worst case, here FF at 85 °C:
- Native + LVT FLSL leaks **≈1700× less** than the best CMOS.
- Its guaranteed clock for the 134-deep block, set by SS at 25 °C, is about **136 Hz**.
- A typical-case claim needs the SS caveat. A worst-case claim does not.

---

## What it all means

1. **One guard per path is the right design** (Study 1). The first guard pair removes the
   subthreshold leakage. The leakage that remains goes around the stack (GIDL and junction), so
   more guards add slowness and swing loss without reducing it.
2. **In bulk SKY130 the body effect is part of how FLSL works** (Study 2). Isolating the guard
   wells to make them faster leaves the logic levels short of the rails. The gates then never
   fully turn off and leak 10⁵× more. Bulk has no back-gate knob comparable to FDSOI's.
3. **Judge FLSL by power at a required clock, not leakage × delay** (Study 3). Leakage × delay
   ranks CMOS first at every supply and hides the range where FLSL wins.
4. **Bulk FLSL's slowness comes mostly from device choice** (Study 4). With standard devices the
   logic high sits at one threshold, so every device switches in subthreshold, limiting FLSL to
   below about 0.1 Hz. Native-Vt headers with LVT footers and core restore full swing. They make
   it ≈14,000× faster for about the same leakage, and FLSL becomes the lowest-power choice up to
   ≈1.4 kHz, saving 8–740× versus CMOS. Examples are wake-up timers, retention or watchdog logic,
   and slow sensor accumulators.
5. **FLSL bounds worst-case leakage; it doesn't always win in the typical case** (Study 5).
   - At the slow (SS) corner, SKY130 CMOS already leaks as little as FLSL's floor, and FLSL loses
     by 2.5–7×.
   - At FF and 85 °C, the worst case a designer must budget for, FLSL leaks ≈1700× less.
   - Standard FLSL fails at SS; native + LVT FLSL works at every condition tested.
6. **Relation to the paper.** FDSOI's forward back-gate bias (35× faster for 1.6× leakage in
   Part A) is one way to speed FLSL up. In bulk SKY130, choosing low-threshold and native
   devices is another, and a larger one.

**Caveats.**
- Studies 1–4 use TT, 25 °C. Study 5 covers global corners, not Monte Carlo, so within-die
  mismatch isn't modelled.
- The best cell uses a 3.3 V native NMOS (1.0/0.5 µm) and LVT PMOS (L ≥ 0.35 µm), so it is larger
  than the standard cell. Leakage and speed are compared at unequal area.
- The SS-corner result depends on the very wide spread of PMOS off-current in the SKY130 model.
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
| `guard_speed.py` | Study 4: device-choice variants (`GUARD`/`CORE` in `flsl_k.py`) → `guard_speed.json` |
| `guard_check.py` | Study 4: physical-solution check and clocked chain test |
| `fclk_devices.py` | Study 4: block power vs clock with the variants → `fclk_devices.png`, `.json` |
| `corners.py` | Study 5: TT/FF/SS × 25/85 °C sweep → `corners.json` (resumable through `corners_partial.jsonl`) |
| `get_pdk.sh` | Copies the SKY130A ngspice models out of the `iic-osic-tools` Docker image (or set `SKY130A`) |
| `run_k.log`, `run_tied_e.log`, `wells_check.log`, `guard_speed.log`, `guard_check.log`, `corners.log` | Logs of the runs whose results are committed |

To reproduce:

```bash
./get_pdk.sh
python3 flsl_k.py 1.8 1.2 0.9 && python3 plot_k.py                                  # Study 1, ~25 min
python3 wells_check.py && python3 plot_wells.py                                     # Study 2, ~10 min
python3 flsl_k.py --k 0,1,2,3 --out results_tied_e.json 1.8 1.2 0.9 0.6 && python3 fclk.py   # Study 3, ~40 min
python3 guard_speed.py all 1.8 1.2 0.9 0.6 && python3 fclk_devices.py                # Study 4, ~1.5 h
python3 guard_check.py nat_head_lvt 0.9 1e3 3e3 1e4 3e4                              # Study 4 checks (one example)
python3 corners.py                                                                  # Study 5, ~2 h
```
