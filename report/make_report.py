"""Build report/FLSL_report.pdf from the results and figures in this repo.

    pip install reportlab
    python3 report/make_report.py
"""
import json
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "report", "FLSL_report.pdf")
FONTDIR = "/usr/share/fonts/truetype/dejavu"
for name, f in [("Sans", "DejaVuSans.ttf"), ("Sans-Bold", "DejaVuSans-Bold.ttf"),
                ("Sans-It", "DejaVuSans-Oblique.ttf"), ("Mono", "DejaVuSansMono.ttf")]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(FONTDIR, f)))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans-It",
                              boldItalic="Sans-Bold")

INK, MUTED, ACCENT, RULE = (colors.HexColor(c) for c in ("#1d1d1f", "#5b5b63", "#0b4a94", "#d0d0d6"))
S = dict(
    title=ParagraphStyle("t", fontName="Sans-Bold", fontSize=19, leading=24, textColor=INK),
    sub=ParagraphStyle("s", fontName="Sans", fontSize=10.5, leading=14, textColor=MUTED),
    h1=ParagraphStyle("h1", fontName="Sans-Bold", fontSize=13.5, leading=18, textColor=ACCENT,
                      spaceBefore=12, spaceAfter=5),
    h2=ParagraphStyle("h2", fontName="Sans-Bold", fontSize=11, leading=15, textColor=INK,
                      spaceBefore=8, spaceAfter=3),
    body=ParagraphStyle("b", fontName="Sans", fontSize=9.4, leading=13.6, textColor=INK, spaceAfter=5),
    bullet=ParagraphStyle("bl", fontName="Sans", fontSize=9.4, leading=13.6, textColor=INK,
                          leftIndent=12, bulletIndent=2, spaceAfter=2.5),
    cap=ParagraphStyle("c", fontName="Sans", fontSize=8.2, leading=11, textColor=MUTED,
                       spaceBefore=2, spaceAfter=9),
    cell=ParagraphStyle("cl", fontName="Sans", fontSize=8.2, leading=10.5, textColor=INK),
    cellb=ParagraphStyle("cb", fontName="Sans-Bold", fontSize=8.2, leading=10.5, textColor=INK),
    code=ParagraphStyle("cd", fontName="Mono", fontSize=8, leading=11, textColor=INK, leftIndent=8,
                        spaceAfter=5),
    box=ParagraphStyle("bx", fontName="Sans", fontSize=9.4, leading=13.6, textColor=INK),
)
CONTENT_W = A4[0] - 40 * mm


def P(text, style="body"):
    return Paragraph(text, S[style])


def bullets(items):
    return [Paragraph(t, S["bullet"], bulletText="•") for t in items]


def fig(path, caption, width=CONTENT_W):
    p = os.path.join(ROOT, path)
    w, h = ImageReader(p).getSize()
    return KeepTogether([Image(p, width=width, height=width * h / w), P(caption, "cap")])


def table(rows, widths, header_rows=1, highlight=()):
    data = [[Paragraph(str(c), S["cellb" if r < header_rows else "cell"]) for c in row]
            for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * CONTENT_W for w in widths], repeatRows=header_rows)
    style = [("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.8, INK),
             ("LINEBELOW", (0, header_rows), (-1, -1), 0.3, RULE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    for r in highlight:
        style.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#eef4fc")))
    t.setStyle(TableStyle(style))
    return t


def callout(flowables):
    t = Table([[flowables]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f3f6fa")),
                           ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


def footer(c, doc):
    c.saveState()
    c.setFont("Sans", 7.5)
    c.setFillColor(MUTED)
    c.drawString(20 * mm, 12 * mm, "FLSL in FDSOI: reproduction and SKY130 studies")
    c.drawRightString(A4[0] - 20 * mm, 12 * mm, str(doc.page))
    c.restoreState()


def fmt_sky(r):
    """SKY130 table rows from results_k.json."""
    rows = [["V<sub>DD</sub>", "k", "Leakage / inverter", "vs k−1", "Logic levels (V)", "Delay / stage",
             "Leakage × delay"]]
    hl = []
    prev = {}
    for d in r:
        k, v = d["k"], d["vdd"]
        tot = d["total"]
        r_ = max(prev[v], tot) / min(prev[v], tot) if k else 0
        step = "" if k == 0 else ("÷" if prev[v] >= tot else "×") + (f"{r_:.0f}" if r_ >= 10 else f"{r_:.2f}")
        prev[v] = tot
        lv = f"{d['vl']:.3f} – {d['vh']:.3f}"
        if d["functional"]:
            dl = d["delay"]
            ds = f"{dl * 1e12:.0f} ps" if dl < 1e-9 else f"{dl * 1e3:.0f} ms"
            pd = f"{tot * dl:.1e} J".replace("e-", "×10<super>−").replace(" J", "</super> J")
        else:
            ds, pd = "fails", "—"
        ts = f"{tot * 1e12:.2f} pW" if tot >= 1e-12 else f"{tot * 1e15:.1f} fW"
        rows.append([f"{v:.1f} V" if k == 0 else "", str(k), ts, step, lv, ds, pd])
        if k == 1:
            hl.append(len(rows) - 1)
    return rows, hl


def build():
    sky = json.load(open(os.path.join(ROOT, "sky130", "results_k.json")))
    st = []

    st += [P("Feedforward Leakage Suppression Logic: reproduction in 22 nm FDSOI models "
             "and follow-up studies in SKY130", "title"), Spacer(1, 4),
           P("Behavioural ngspice reproduction of arXiv:2608.13189 (<i>Enabling Ultra-Low-Power "
             "Always-On Feedforward Leakage Suppression Logic Circuits with FDSOI</i>), followed by a "
             "SkyWater 130 nm study: the number of guards per path, isolated-well guards, the lowest-power gate style for a required clock rate, and how device choice, process corner and temperature change the answer.", "sub"),
           Spacer(1, 10)]

    st.append(callout([
        P("<b>Summary</b>", "box"), Spacer(1, 3),
        *bullets([
            "<b>Part A, paper reproduction.</b> With BSIM4 models calibrated to the paper's device data, "
            "the headline claims come back. An FLSL inverter in 22 nm FDSOI leaks <b>7.8×</b> less than an "
            "HVT CMOS inverter (paper: 5.8×). Its leakage is lowest at <b>0.3 V</b>, as in the paper. "
            "Forward body bias makes it <b>35×</b> faster for <b>1.6×</b> more leakage (paper: >30×, 3×). "
            "A FIR filter built from it leaks <b>5.9× / 2.4×</b> less than HVT / UHVT CMOS "
            "(paper: 6.9× / 1.83×).",
            "<b>Part B, SKY130 k-sweep.</b> Leakage drops <b>229×</b> from k = 0 to k = 1 at 1.8 V. "
            "After that the curve <b>flattens</b> (÷1.38, then ÷1.25), and at 1.2 V k = 2 even leaks more "
            "than k = 1. k = 3 cannot hold distinct logic levels. Leakage × delay is lowest at "
            "<b>k = 0</b> by 5–7 orders of magnitude. Among the guarded variants, <b>k = 1</b> is best at "
            "every supply.",
            "<b>Part C, faster guards in SKY130?</b> Putting each guard in its own isolated well to remove "
            "the body effect keeps a logic swing. But the low level sits at 0.2–0.5 V, so every gate "
            "leaks <b>0.5–8 nW</b>, 120–340× <i>more</i> than plain CMOS. The body effect is part of how "
            "bulk FLSL holds its guards off.",
            "<b>Part D, lowest power at a required clock.</b> For a block the size of the paper's FIR, "
            "FLSL k = 1 at 0.6 V draws the least power below <b>≈0.12 Hz</b>: about 57 pW, against 40 nW "
            "for the best CMOS option, a <b>≈700×</b> saving. Above that clock, CMOS at 0.6 V wins. The "
            "crossover is set by FLSL's maximum clock rate and barely moves with switching energy or "
            "activity.",
            "<b>Part E, why bulk FLSL was so slow, and the fix.</b> With standard devices the logic high "
            "settles at about one threshold (0.55 V at V<sub>DD</sub> = 1.2 V), so every device in the "
            "switching path stays subthreshold. Native-V<sub>t</sub> NMOS headers with LVT footers and "
            "core devices restore full swing. They make each stage <b>≈14,000×</b> faster (4 µs instead "
            "of 56 ms at 1.2 V) while leakage stays near 5 fW. A clocked chain now runs at "
            "<b>≈10 kHz</b>, and FLSL becomes the lowest-power choice up to <b>≈1.4 kHz</b> instead of "
            "0.12 Hz.",
            "<b>Part E, corners and temperature.</b> The improved design works at the TT, FF and SS corners at 25 and 85 °C. "
            "Standard FLSL fails at SS. FLSL's advantage depends on the corner: 8–44,000× at TT and FF, but it "
            "<i>loses</i> by 2.5–7× at SS, where the SKY130 PMOS barely leaks. On a worst-case basis (FF, 85 °C), FLSL "
            "leaks <b>≈1700×</b> less than the best CMOS (1.6 pW vs 2.75 nW per gate). Its guaranteed clock, "
            "set by SS at 25 °C, is ≈136 Hz.",
            "<b>What it means.</b> One guard per path removes almost all subthreshold leakage. What is "
            "left is junction/GIDL leakage that more guards cannot reduce. FLSL is then worth using up to "
            "the clock rate its guards can support. That rate depends mostly on device choice. Guards "
            "and core devices with low enough thresholds to restore full swing turn bulk FLSL from a "
            "sub-Hz curiosity into a kHz-class option. Its clearest value is bounding worst-case leakage "
            "of slow always-on logic.",
        ])]))

    # ------------------------------------------------------------------ background
    st += [P("1. Background", "h1"),
           P("FLSL is a dual-rail logic style for always-on circuits that spend most of their life idle. "
             "Each rail is a CMOS gate with two extra guard devices. An NMOS <i>header</i> sits between "
             "V<sub>DD</sub> and the pull-up network, and a PMOS <i>footer</i> sits between the pull-down "
             "network and ground. Both are driven by the complementary rail. When a network is off, its "
             "guard turns off too, and the node between them is pulled to the opposite rail. That drives "
             "the guard's gate-source voltage negative (<i>super-cutoff</i>), which cuts its subthreshold "
             "current by orders of magnitude. The cost is a reduced output swing (V<sub>OH</sub> ≈ "
             "V<sub>DD</sub> − V<sub>th,n</sub>) and slow, subthreshold-limited transitions."),
           P("The paper argues that FDSOI suits FLSL better than bulk CMOS for two reasons. The buried "
             "oxide removes the drain/source junction leakage that sets the leakage floor of bulk FLSL. "
             "And back-gate (body) bias can speed the guards up on demand without much extra leakage.")]

    # ------------------------------------------------------------------ part A
    st += [P("2. Part A: reproducing the paper", "h1"), P("2.1 Method", "h2"),
           *bullets([
               "No foundry 22FDX or 28 nm PDK is public. Each flavour was therefore modelled with a "
               "PTM-style BSIM4 card: FDSOI LVT, HVT and UHVT, plus 28 nm bulk LVT and EHVT. Threshold, "
               "DIBL, body-bias coefficient, gate-tunnelling and junction parameters were calibrated "
               "against the paper's device-level data (Figs. 2–3).",
               "The cells follow the paper's schematics: an FLSL inverter and NAND2, and CMOS reference "
               "cells. Leakage is the DC operating point of a cell inside a chain. It is split into "
               "subthreshold, gate and junction parts using a Tellegen-style |I|·|ΔV| sum over each "
               "device's BSIM4 current components. Delay uses the paper's node-crossing definition "
               "(its Eqs. 1–3) on FO4 chains.",
               "System-level figures (FIR filter power, f<sub>max</sub>) use the paper's own scaling "
               "approach. Equivalent inverter count, logic depth and activity factor were calibrated "
               "once, then applied unchanged to all variants.",
           ]),
           P("Because the models were tuned to the paper's device data, agreement at device level is "
             "partly built in. The cell- and system-level results are the real test: chain behaviour, "
             "the optimal supply, header/footer sizing, FIR ratios and f<sub>max</sub>. Those were not "
             "fitted."),
           P("2.2 Results versus the paper", "h2"),
           table([
               ["Quantity", "Reproduction", "Paper", "Agreement"],
               ["FDSOI FLSL vs HVT CMOS inverter leakage", "2.65 vs 20.7 pW (7.8×)", "5.8×", "same direction, larger"],
               ["Supply with lowest FLSL leakage (V<sub>opt</sub>)", "0.30 V (0.166 pW)", "≈0.3 V", "matches"],
               ["High FBB on FLSL: speed-up / leakage cost", "35× / 1.6×", ">30× / ≈3×", "speed matches; cost lower"],
               ["Leakage-dominant term, 28 nm bulk LVT FLSL", "junction, 94%", "junction", "matches"],
               ["Leakage-dominant term, FDSOI LVT FLSL", "gate, 91%", "gate", "matches"],
               ["FIR leakage, FLSL vs HVT / UHVT CMOS", "5.9× / 2.4× lower", "6.9× / 1.83×", "close"],
               ["FLSL FIR leakage at 0.6 V", "19.7 nW", "22.6 nW", "close"],
               ["FLSL f<sub>max</sub>, medium / high FBB", "43 / 160 kHz", "≈45 / ≈180 kHz", "close"],
               ["PDP-optimal header / footer width (INV)", "276 / 450 nm, 0.43 aJ", "276 / 276 nm", "header matches"],
               ["Leakage temperature coefficient 85/25 °C, FLSL / HVT", "1.3 / 5.5", "6.7 / 4.5", "FLSL does not match"],
           ], [0.40, 0.23, 0.16, 0.21]),
           Spacer(1, 4),
           P("Most cell- and system-level numbers land within about 25% of the paper. The one clear "
             "miss is temperature. The reproduced FLSL leakage barely changes from 25 to 85 °C because "
             "the models attribute it mostly to gate tunnelling, which hardly depends on temperature. "
             "The paper measures a coefficient of 6.7. The real devices therefore probably carry more "
             "thermally activated leakage (subthreshold or junction) in the guarded state than the "
             "calibrated models do. The lower FBB leakage cost (1.6× vs 3×) has the same cause."),
           fig("repro/figs/fig2_leakage_breakdown.png",
               "Fig. A1 — Inverter leakage by mechanism (paper Fig. 2). FLSL removes subthreshold leakage. "
               "What remains is junction leakage in 28 nm bulk and gate tunnelling in FDSOI.", width=0.62 * CONTENT_W),
           fig("repro/figs/fig3_body_bias.png",
               "Fig. A2 — Leakage versus delay under body bias (paper Fig. 3). FBB moves FLSL 35× faster "
               "for a small leakage increase. Reverse body bias barely helps HVT CMOS."),
           fig("repro/figs/fig7_leak_vs_vdd.png",
               "Fig. A3 — FLSL inverter leakage versus V<sub>DD</sub> (paper Fig. 7). The minimum at "
               "0.3 V: below it the guards' super-cutoff weakens, above it DIBL and gate leakage grow."),
           fig("repro/figs/fig10_inv_map.png",
               "Fig. A4 — Header/footer width sweep for the inverter (paper Fig. 10): leakage, delay and "
               "PDP maps. The optimum is near W<sub>NH</sub> = 276 nm."),
           fig("repro/figs/fig16_fir_power_model.png",
               "Fig. A5 — FIR filter leakage/power for FLSL and CMOS variants (paper Fig. 16)."),
           fig("repro/figs/fig18_fmax_model.png",
               "Fig. A6 — Maximum clock frequency of the FLSL FIR with body bias (paper Fig. 18).",
               width=0.62 * CONTENT_W),
           ]

    # ------------------------------------------------------------------ part B
    rows, hl = fmt_sky(sky)
    st += [P("3. Part B: how many guards? A SKY130 k-sweep", "h1"),
           P("3.1 Question and setup", "h2"),
           P("If one guard per path removes most subthreshold leakage, do more guards help? The sweep "
             "puts <b>k</b> NMOS headers in series above each rail's pull-up and <b>k</b> PMOS footers "
             "in series below its pull-down, all driven by the complementary input. k = 0 is a plain "
             "dual-rail CMOS inverter, k = 1 is standard FLSL, and k = 2 and 3 stack more guards."),
           *bullets([
               "Technology: SkyWater SKY130 (open PDK), <font face='Mono'>sky130_fd_pr__{n,p}fet_01v8</font>, "
               "TT corner, 25 °C, every device at W/L = 0.42/0.15 µm. Bodies are tied to the rails "
               "(p-substrate to ground, n-well to V<sub>DD</sub>), as in a standard bulk layout. Simulator: "
               "ngspice 45.",
               "Leakage: DC operating point of a 50-stage chain, total supply power per inverter. gmin is "
               "set to 10<super>−22</super> S. At the default 10<super>−12</super> S the solver itself "
               "adds pA of fake current, which would swamp the fW-level result.",
               "Delay: 18-stage FO4 chain started from its idle DC steady state. The delay of a stage is "
               "the time between its input and output crossing the midpoint of the settled logic levels. "
               "It is averaged over rising and falling edges and over stages 12–14. The simulation "
               "window grows ×10 at a time until every crossing appears.",
               "A configuration counts as functional if the settled swing exceeds 10% of V<sub>DD</sub>. "
               "Supplies tested: 1.8, 1.2 and 0.9 V.",
           ]),
           P("3.2 Results", "h2"),
           table(rows, [0.08, 0.05, 0.17, 0.09, 0.19, 0.14, 0.18], highlight=hl),
           P("Table B1 — SKY130 k-sweep (shaded: k = 1, standard FLSL). “vs k−1” is the leakage change "
             "from one fewer guard (÷ = lower, × = higher).", "cap"),
           P("3.3 Where the leakage curve flattens", "h2"),
           P("It flattens right after <b>k = 1</b>. At 1.8 V the first guard pair cuts leakage 229×, "
             "from 22.8 pW to 0.10 pW, and channel current falls from 91% of the total to about 2%. "
             "What remains is GIDL and junction leakage, mostly from the PMOS footers, whose drains sit "
             "near V<sub>DD</sub> while their bodies are tied there too. A second and third guard trim it "
             "only by ÷1.38 and ÷1.25, because each added device brings junctions of its own. At 1.2 V "
             "k = 2 leaks <i>more</i> than k = 1 (16 fW vs 4 fW), and at 0.9 V the two are equal. Extra "
             "guards also degrade the logic levels: at 1.8 V the high level falls from 0.74 V (k = 1) "
             "to 0.30 V (k = 2). At k = 3 the two levels collapse to within a few mV, and the chain no "
             "longer carries a logic value."),
           fig("sky130/flsl_k_sweep.png",
               "Fig. B1 — (a) Leakage per inverter vs k; orange × marks non-functional points. (b) Delay per "
               "stage. (c) Leakage × delay; circle = overall minimum, square = minimum among k ≥ 1. "
               "(d) Leakage composition at 1.8 V: channel (subthreshold) versus the remainder "
               "(GIDL + junction).", width=0.9 * CONTENT_W),
           P("3.4 Where leakage × delay is lowest", "h2"),
           P("Overall it is lowest at <b>k = 0</b>: about 1.5–3.4 × 10<super>−21</super> J, against "
             "2 × 10<super>−16</super> J or more for any guarded variant. Guards are slow in SKY130 for "
             "three reasons. The thresholds are high. The body effect from tied bodies pushes the stacked "
             "NMOS headers' threshold above 1 V. And the guards' gates are driven only to the degraded "
             "swing of the previous stage. So every transition completes on sub-pA currents, at 50–90 ms "
             "per stage for k = 1 and roughly four times that for k = 2. The leakage gain (≈10<super>2"
             "</super>–10<super>3</super>) cannot cover a delay penalty of ≈10<super>8</super>–10<super>9"
             "</super> (6 × 10<super>7</super> at 0.9 V). Among guarded variants, <b>k = 1</b> has the lowest product at every supply. The "
             "best value is 2.2 × 10<super>−16</super> J at 1.2 V, which is also where FLSL leakage is "
             "lowest (4 fW per inverter)."),
           ]

    # ------------------------------------------------------------------ part C
    st += [P("4. Part C: can isolated wells make the guards faster?", "h1"),
           P("The guards are slow partly because of the body effect. A header's source sits well above "
             "its grounded body, which raises its threshold. With a deep n-well, each guard can sit in its "
             "own isolated well, tied to its own source. This removes the body effect, and it is the "
             "closest bulk gets to FDSOI's back-gate control. I simulated five options: bodies on the "
             "rails (standard), both guards isolated, headers only, footers only, and wells driven by each "
             "guard's own gate signal (dynamic-threshold MOS). Each isolated well adds its junction "
             "capacitance (2.4–3.0 fF, from the SKY130 diode model). Its reverse leakage (≈0.1 fW per "
             "gate) is added separately."),
           P("Instantiating the SKY130 well-diode models directly made the fA-level operating point fail. "
             "It sometimes converged to impossible states: negative supply power, or nodes above V"
             "<sub>DD</sub>. Even with the diodes replaced, several variants still solve that way. I "
             "therefore accept a 16-stage DC solution only if it converges, draws positive supply power, "
             "keeps every node between the rails, and agrees at two gmin values."),
           fig("sky130/wells.png",
               "Fig. C1 — (a, b) Output of each stage of a 16-stage k = 1 chain driven by an ideal logic "
               "input, standard versus isolated-well guards. (c) Leakage per gate, for the cases that pass "
               "the physical checks."),
           P("Only the fully isolated option passes the checks, at 1.8 V and 0.9 V. It keeps a logic swing "
             "(0.51–1.32 V at 1.8 V), but the low level never gets near 0 V. The logic transistors are "
             "therefore never fully off, and every gate draws <b>7.8 nW</b> at 1.8 V and <b>0.49 nW</b> at "
             "0.9 V. That is about 10<super>5</super>× standard FLSL and 120–340× plain CMOS. Where the "
             "single-sided variants do solve cleanly, the level collapses to mid-rail. The other variants "
             "are non-physical with these models. Conclusion: in bulk FLSL the body effect is not just a "
             "speed penalty. It is part of what holds an off guard in super-cutoff and pulls the low level "
             "to the rail. No cheap well trick in SKY130 buys speed without giving up the leakage "
             "advantage."),
           ]

    # ------------------------------------------------------------------ part D
    st += [P("5. Part D: lowest power at a required clock rate", "h1"),
           P("Leakage × delay weighs leakage and speed equally. An always-on block instead has a clock "
             "rate f it must meet, and the best gate is the lowest-power one that is fast enough. For a "
             "block of N gates, D FO4 stages deep, with activity α: f<sub>max</sub> = 1/(D·t<sub>stage"
             "</sub>) and P(f) = N·(P<sub>leak</sub> + α·E<sub>sw</sub>·f) for f ≤ f<sub>max</sub>. N ≈ "
             "20,600, D ≈ 134 and α ≈ 0.22 are taken from the reproduced FIR (Part A). t<sub>stage</sub>, "
             "P<sub>leak</sub> and E<sub>sw</sub> (supply energy of one FO4 gate event, including "
             "supply-to-ground current during the transition) come from new SKY130 simulations at 1.8, "
             "1.2, 0.9 and 0.6 V."),
           P("Switching energy is supply energy minus leakage over the simulated window. For FLSL that "
             "window lasts seconds, and the leakage subtracted is tens to hundreds of pJ, far more than "
             "the switching energy. FLSL energy therefore resolved cleanly only for k = 1 at 1.2 V "
             "(113 fJ) and 0.6 V (15 fJ). The rest use an estimate. Trapezoidal integration also rang "
             "badly on these windows, so the transients use gear integration, which matches the CMOS "
             "energies to 0.1%. The winner bands were recomputed with FLSL energy forced to 0 and to "
             "20 pJ (Fig. D1b), and they do not change."),
           fig("sky130/fclk.png",
               "Fig. D1 — (a) Block power versus required clock for every functional SKY130 option; each "
               "line ends at that option's f<sub>max</sub>. (b) Lowest-power option by clock rate, for "
               "this block and for four sensitivity cases."),
           table([
               ["Required clock", "Lowest-power option", "Block power"],
               ["below ≈0.12 Hz", "FLSL k = 1, 0.6 V", "≈57–64 pW"],
               ["0.14 Hz – 0.2 MHz", "CMOS, 0.6 V", "≈40 nW, rising above ≈1 kHz"],
               ["0.2 – 9 MHz", "CMOS, 0.9 V", "≈5–215 µW"],
               ["9 – 100 MHz", "CMOS, 1.2 V then 1.8 V", "≈0.4–11 mW"],
           ], [0.28, 0.36, 0.36]),
           Spacer(1, 6),
           P("Below about 0.1 Hz, FLSL cuts block power by <b>≈700×</b> against the best CMOS choice. "
             "Above it, FLSL simply cannot keep up: 134 stages × 61 ms per stage is about 8 s per clock "
             "edge. k = 2 never wins. A shallower block (20 stages) moves the crossover to ≈0.9 Hz. "
             "Activity and switching energy don't move it, because even at f<sub>max</sub> an FLSL gate "
             "leaks about as much energy per clock period (≈30 fJ) as it spends switching (≈25 fJ). "
             "Leakage × delay hides this window entirely, because it ranks CMOS first at every supply."),
           ]

    # ------------------------------------------------------------------ part E
    st += [P("6. Part E: why bulk FLSL is slow, and what device choice changes", "h1"),
           P("6.1 The cause", "h2"),
           P("Published bulk FLSL silicon runs at kHz, while Parts B and D found tens of ms per stage. "
             "Probing the 18-stage chain at 1.2 V shows why. The logic high settles at only ≈0.5 V, about "
             "one threshold. Each pull-up PMOS takes its source from the NMOS header, so its gate-source "
             "voltage never exceeds that weak high. Each pull-down NMOS is driven by the same weak high. "
             "Every device in the switching path is therefore subthreshold, and the drive is a few fA. "
             "Even the steep part of a transition takes tens of ms (0.05 → 0.2 V in ≈30 ms). This is also "
             "why the delay barely moves with V<sub>DD</sub> (56 / 53 / 61 ms at 1.2 / 0.9 / 0.6 V): the "
             "levels, not the supply, set the drive."),
           P("6.2 Device-choice variants", "h2"),
           P("<font face='Mono'>guard_speed.py</font> reruns the k = 1 inverter with the same leakage and "
             "delay methods, changing only the guard and core devices: wider guards, LVT guards, LVT core, "
             "all-LVT, native-V<sub>t</sub> NMOS headers (<font face='Mono'>nfet_03v3_nvt</font>, "
             "1.0/0.5 µm), and native headers with LVT footers and core. Plain and LVT CMOS are the "
             "references."),
           table([
               ["Variant (1.2 V)", "Logic levels", "Leakage / gate", "Delay / stage", "vs standard"],
               ["Standard FLSL", "0.006 – 0.55 V", "4.0 fW", "56 ms", "1×"],
               ["Guards 4× / 10× wider", "up to 0.65 / 0.90 V", "14 / 28 fW", "42 / 20 ms", "1.3× / 2.7×"],
               ["LVT core only", "0.006 – 0.32 V", "5.2 fW", "29 ms", "fails ≤ 0.9 V"],
               ["Native headers only", "0.03 – 1.20 V", "17.5 fW", "0.69 ms", "81×"],
               ["LVT guards / all-LVT", "0 – 1.18 V", "7.1 / 6.4 fW", "2.7 / 2.6 ms", "≈21×"],
               ["Native headers + LVT footers and core", "0 – 1.20 V", "5.3 fW", "4.0 µs", "≈14,000×"],
               ["CMOS / LVT CMOS", "0 – 1.20 V", "7.6 pW / 2.6 nW", "0.20 ns", ""],
           ], [0.36, 0.17, 0.16, 0.15, 0.16], highlight=(6,)),
           P("Table E1 — Device-choice variants at TT, 25 °C, 1.2 V. Shaded: the best variant.", "cap"),
           P("Wider guards barely help, because the high level only partly recovers. Each of the two "
             "low-threshold changes restores the swing on one side. Native headers lift the high level "
             "but leave the standard PMOS footer slow. LVT devices restore the swing but keep a real "
             "header threshold. Together they put every device in the switching path in strong "
             "inversion, which is why the gain multiplies to ≈14,000×. At 0.6 V the native-header "
             "variant's leakage rises to 0.86 pW, still ≈2× below CMOS. At 1.8 V its swing has a slow tail "
             "(see 6.3)."),
           P("6.3 Checks", "h2"),
           P("Every variant passes the physical-solution check: the DC solution is identical at gmin "
             "10<super>−22</super> and 10<super>−20</super> S, supply power is positive and all nodes are "
             "within the rails. A comparison at 10<super>−16</super> S is not meaningful, because that "
             "gmin itself injects fW. A clocked test drives the 18-stage chain with a square wave and "
             "requires stage 15 to cover 30 → 70% of its own settled swing every period. This test does "
             "not depend on the delay definition. Standard FLSL passes 0.3 Hz. LVT guards and all-LVT pass "
             "3–10 Hz. Native headers + LVT pass <b>10 kHz</b> at 0.6 and 0.9 V, and 1 kHz at 1.2 V. It "
             "fails 1 kHz at 1.8 V, where the swing has a slow final tail."),
           KeepTogether([P("6.4 Lowest power at a required clock, redone", "h2"),
                         fig("sky130/fclk_devices.png",
                             "Fig. E1 — As Fig. D1, with the device-choice variants and LVT CMOS added. Same "
                             "block (N ≈ 20,600, 134 FO4 deep, α = 0.22), TT, 25 °C.")]),
           P("FLSL is now the lowest-power choice up to <b>≈1.35 kHz</b>: LVT guards at 0.6 V below 1.5 Hz, "
             "then native headers + LVT at 1.2, 0.9 and 0.6 V. Compared with the best CMOS it draws 740× "
             "less at 0.01 Hz, 220× at 1 Hz, 52× at 10 Hz and 8× at 100 Hz, and about the same at 1 kHz. "
             "The crossover is unchanged with switching energy set to 0, low activity, or a 20-stage "
             "block. The old 20 pJ sensitivity bound no longer applies: the native + LVT switching energy "
             "is now measured at 5–46 fJ."),
           P("6.5 Process corners and temperature", "h2"),
           P("<font face='Mono'>corners.py</font> repeats the comparison at the TT, FF and SS corners, each "
             "at 25 and 85 °C (90 runs)."),
           table([
               ["Condition", "FLSL lowest-power up to", "CMOS ÷ FLSL at 0.01 / 1 / 10 / 100 Hz"],
               ["TT, 25 °C", "1.35 kHz", "737 / 223 / 52 / 7.7"],
               ["TT, 85 °C", "26 kHz", "86 / 86 / 86 / 81"],
               ["FF, 25 °C", "32 kHz", "44,000 / 18,000 / 3,900 / 550"],
               ["FF, 85 °C", "245 kHz", "1,770 / 1,760 / 1,750 / 1,640"],
               ["SS, 25 °C", "never", "0.38 / 0.15 / 0.18 / 0.27"],
               ["SS, 85 °C", "never", "0.41 / 0.41 / 0.40 / 0.37"],
           ], [0.2, 0.3, 0.5], highlight=(5, 6)),
           P("Table E2 — Lowest-power result per process corner and temperature. Shaded: corners where FLSL loses.", "cap"),
           P("The split comes from two different leakage mechanisms. FLSL's leakage floor (junction and "
             "GIDL) is ≈3–7 fW per gate at 25 °C and ≈1.5–3 pW at 85 °C, and barely changes with the corner. "
             "CMOS leakage is dominated by the off-current of the minimum PMOS. In the SKY130 model that "
             "current is 640 pA at FF, 6.3 pA at TT and 0.9 fA at SS (single device, 1.2 V). At SS, CMOS "
             "leaks only 1–6 fW per gate, so it is already as low-leakage as FLSL's floor. FLSL delays shrink at FF "
             "and at 85 °C (native + LVT: 30 ns per stage at FF, 85 °C; 55 µs at SS, 25 °C), so the "
             "winning range widens there."),
           table([
               ["Design", "Works at all six?", "Worst-case leakage / gate", "Worst-case delay / stage"],
               ["Standard FLSL", "no (fails at SS)", "4.8 pW", "—"],
               ["FLSL, LVT guards, 0.6 V", "yes", "1.6 pW (FF 85 °C)", "34 ms (SS 25 °C)"],
               ["FLSL, native + LVT, 1.2 V", "yes", "1.6 pW (FF 85 °C)", "55 µs (SS 25 °C)"],
               ["CMOS, 0.6 V", "yes", "2.75 nW (FF 85 °C)", "0.37 µs (SS 25 °C)"],
               ["CMOS, 1.2 V", "yes", "9.1 nW (FF 85 °C)", "0.4 ns"],
           ], [0.3, 0.2, 0.25, 0.25], highlight=(3,)),
           P("Table E3 — Worst case over all six conditions.", "cap"),
           P("For worst-case sign-off, native + LVT FLSL at 1.2 V leaks <b>≈1700×</b> less than the best "
             "CMOS. Its guaranteed clock for the 134-deep block, set by SS at 25 °C, is ≈136 Hz. A "
             "typical-case claim needs the SS caveat. A worst-case claim does not."),
           ]

    # ------------------------------------------------------------------ significance
    st += [P("7. What the results signify", "h1"),
           *bullets([
               "<b>One guard is the right number.</b> In both processes the guard's job is to suppress "
               "subthreshold current, and one series device in super-cutoff already does that. After "
               "that, leakage is set by mechanisms that sit in parallel with the stack: junction and GIDL "
               "in bulk, gate tunnelling in FDSOI. More guards cannot reduce them, they add devices that "
               "leak the same way, and they cost swing and speed. This explains why the paper, and FLSL "
               "designs in general, use exactly one header and one footer.",
               "<b>The residual mechanism decides which process is better.</b> The reproduction shows "
               "bulk FLSL is junction-limited (94% of 28 nm LVT FLSL leakage) and FDSOI FLSL is "
               "gate-limited. SKY130 shows the same bulk signature on its own: after k = 1, nearly all "
               "remaining leakage is GIDL/junction. The buried oxide removes exactly this floor, which "
               "is the paper's central argument.",
               "<b>Speed decides whether FLSL is usable.</b> FLSL can leak 10<super>2</super>–10<super>3"
               "</super>× less than CMOS, but only matters if the guards can still switch at the required "
               "rate. FDSOI provides a knob for this, forward back-gate bias: 35× speed for 1.6× leakage "
               "in the reproduction, enough for a 43–160 kHz FIR. A bulk process with tied bodies has no "
               "such knob. With standard-V<sub>t</sub> devices, a SKY130 k = 1 gate at 1.2 V needs ≈56 ms per "
               "stage. Part E shows this is mostly a device-choice problem, not a basic bulk limit. Native "
               "headers and LVT devices restore full swing and bring it to ≈4 µs, which is kHz-class at "
               "the FIR's logic depth.",
               "<b>The body effect is load-bearing in bulk.</b> Removing it with isolated wells (Part C) "
               "leaves the low level 0.2–0.5 V above ground, and leakage rises 10<super>5</super>×. Bulk "
               "cannot borrow FDSOI's trick of adjusting the guards' threshold through the back gate "
               "without losing super-cutoff.",
               "<b>Practical consequence.</b> Judged by the right metric, lowest power at a required clock "
               "(Parts D and E), standard-device FLSL in SKY130 is only worth it below ≈0.1 Hz. With native "
               "headers and LVT devices it is the lowest-power choice up to ≈1.4 kHz at TT, 25 °C, cutting "
               "block power 8–740×. Examples are wake-up timers, retention or watchdog logic, and slow sensor "
               "accumulators. Above that, CMOS at a reduced supply wins.",
               "<b>FLSL bounds worst-case leakage; it does not always win in the typical case.</b> "
               "FLSL's leakage floor (junction and GIDL) barely moves with the process corner. CMOS leakage is "
               "set by the minimum PMOS's off-current, which in the SKY130 models spans 6 pA (TT) to 640 pA "
               "(FF) to 0.9 fA (SS). At SS, CMOS is already as low-leakage as FLSL's floor, and FLSL loses. At "
               "the corner a designer budgets for, FF at 85 °C, FLSL leaks ≈1700× less. The honest claim is "
               "therefore a much lower worst-case leakage for slow always-on logic. FDSOI could add "
               "back-gate tuning on top of this, as the paper argues (Part A).",
           ]),
           P("8. Limitations", "h1"),
           *bullets([
               "Part A uses calibrated behavioural models, not the foundry 22FDX PDK. Device-level "
               "agreement is partly by construction, and the temperature behaviour is wrong (Section "
               "2.2). The system-level results reuse the paper's scaling method rather than a full "
               "synthesised netlist.",
               "Parts B–D cover one corner (TT, 25 °C) and minimum-size devices. Part E adds wider, LVT and "
               "native devices and the TT/FF/SS corners at 25 and 85 °C. These are global corners, not "
               "Monte Carlo, so within-die mismatch is not modelled. The native NMOS is a 3.3 V device "
               "(1.0/0.5 µm) and the LVT PMOS needs L ≥ 0.35 µm, so the best cell is larger than the "
               "standard one. In Part C several isolated-well variants could not be solved physically "
               "with the SKY130 models, and the well junctions use an assumed 1.5 µm² well.",
               "Part D's block parameters come from the reproduced FIR, not a synthesised SKY130 netlist. "
               "FLSL switching energy resolved only at 0.6 and 1.2 V (k = 1); elsewhere it is estimated, "
               "and the result is shown to be insensitive to it.",
               "In Part B the split between GIDL and junction leakage is taken by difference from the "
               "exact supply power. The SKY130 model's GIDL components did not add up reliably in stacked "
               "transistors. The totals are exact.",
               "Delays in the millisecond range come from fA–pA currents. They are sensitive to the "
               "model's deep-subthreshold and junction behaviour, so they show orders of magnitude rather "
               "than precise values.",
           ]),
           P("9. Reproducing these results", "h1"),
           P("Requirements: ngspice ≥ 42 on PATH, and Python 3 with numpy and matplotlib (plus "
             "reportlab for this report). The paper itself is not in the repository; get it from "
             "arxiv.org/abs/2608.13189."),
           P("cd repro &amp;&amp; python3 run_all.py &amp;&amp; python3 plot.py      # Part A, ≈45 min<br/>"
             "cd sky130 &amp;&amp; ./get_pdk.sh                               # or export SKY130A=/path/to/sky130A<br/>"
             "python3 flsl_k.py 1.8 1.2 0.9 &amp;&amp; python3 plot_k.py   # Part B, ≈25 min<br/>"
             "python3 wells_check.py &amp;&amp; python3 plot_wells.py       # Part C, ≈10 min<br/>"
             "python3 flsl_k.py --out results_tied_e.json 1.8 1.2 0.9 0.6 &amp;&amp; python3 fclk.py  # Part D<br/>"
             "python3 guard_speed.py all 1.8 1.2 0.9 0.6 &amp;&amp; python3 guard_check.py nat_head_lvt 1.2 1e3 3e3  # Part E<br/>"
             "python3 fclk_devices.py &amp;&amp; python3 corners.py                # Part E, corners ≈2 h<br/>"
             "python3 report/make_report.py                       # this PDF", "code"),
           ]

    doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=20 * mm,
                            title="FLSL: FDSOI reproduction and SKY130 studies")
    doc.build(st, onFirstPage=footer, onLaterPages=footer)
    print(OUT)


if __name__ == "__main__":
    build()
