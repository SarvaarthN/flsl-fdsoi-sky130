"""Netlist generators for FLSL and CMOS gates (flattened, unique node names).

FLSL inverter (paper Fig. 5): two rails.
  direct  : NH(nmos, d=VDD, g=IB, s=NHD) -> PL(pmos, g=I) -> Q -> NL(nmos, g=I) -> NLD -> PF(pmos, s=NLD, g=IB, d=GND)
  inverted: same with I<->IB, Q->QB, NHD->NHI, NLD->NLI
Header/footer are driven feed-forward by the complementary input.
"""
from .models import W_MIN

AD_EXT = 90e-9  # source/drain diffusion extension for junction area/perimeter


def mos(name, d, g, s, b, model, w, l):
    a = w * AD_EXT
    p = 2 * (w + AD_EXT)
    return (f"M{name} {d} {g} {s} {b} {model} w={w:.4g} l={l:.4g} "
            f"ad={a:.4g} as={a:.4g} pd={p:.4g} ps={p:.4g}\n")


class Ctx:
    def __init__(self, nmod, pmod, L, vdd="vdd", gnd="0", bn="0", bp="vdd"):
        self.n, self.p, self.L = nmod, pmod, L
        self.vdd, self.gnd, self.bn, self.bp = vdd, gnd, bn, bp


def cmos_inv(c, x, a, y, wn=2 * W_MIN, wp=2 * W_MIN):
    return (mos(f"{x}p", y, a, c.vdd, c.bp, c.p, wp, c.L) +
            mos(f"{x}n", y, a, c.gnd, c.bn, c.n, wn, c.L))


def flsl_inv(c, x, i, ib, q, qb, wnl=W_MIN, wpl=W_MIN, wnh=W_MIN, wpf=W_MIN):
    s = ""
    for tag, inp, inpb, out in (("d", i, ib, q), ("i", ib, i, qb)):
        nh, nl = f"{x}_nh{tag}", f"{x}_nl{tag}"
        s += mos(f"{x}{tag}h", c.vdd, inpb, nh, c.bn, c.n, wnh, c.L)
        s += mos(f"{x}{tag}pl", out, inp, nh, c.bp, c.p, wpl, c.L)
        s += mos(f"{x}{tag}nl", out, inp, nl, c.bn, c.n, wnl, c.L)
        s += mos(f"{x}{tag}f", c.gnd, inpb, nl, c.bp, c.p, wpf, c.L)
    return s


def flsl_nand2(c, x, a, ab, b, bb, q, qb, wnl=W_MIN, wpl=W_MIN, wnh=W_MIN, wpf=W_MIN):
    """Q = NAND(A,B) ; QB = AND(A,B) = NOR(AB,BB).
    Header network mirrors the pull-up topology, footer network mirrors the pull-down,
    both driven by complemented inputs."""
    s = ""
    # ---- direct path: NAND(A,B)
    nh, nl, m1, m2 = f"{x}_nhd", f"{x}_nld", f"{x}_md", f"{x}_fd"
    s += mos(f"{x}dh1", c.vdd, ab, nh, c.bn, c.n, wnh, c.L)       # parallel headers
    s += mos(f"{x}dh2", c.vdd, bb, nh, c.bn, c.n, wnh, c.L)
    s += mos(f"{x}dpa", q, a, nh, c.bp, c.p, wpl, c.L)            # parallel pull-up
    s += mos(f"{x}dpb", q, b, nh, c.bp, c.p, wpl, c.L)
    s += mos(f"{x}dna", q, a, m1, c.bn, c.n, wnl, c.L)            # series pull-down
    s += mos(f"{x}dnb", m1, b, nl, c.bn, c.n, wnl, c.L)
    s += mos(f"{x}df1", m2, ab, nl, c.bp, c.p, wpf, c.L)          # series footers
    s += mos(f"{x}df2", c.gnd, bb, m2, c.bp, c.p, wpf, c.L)
    # ---- inverted path: NOR(AB,BB)
    nh, nl, m1, m2 = f"{x}_nhi", f"{x}_nli", f"{x}_mi", f"{x}_hi"
    s += mos(f"{x}ih1", c.vdd, a, m2, c.bn, c.n, wnh, c.L)        # series headers
    s += mos(f"{x}ih2", m2, b, nh, c.bn, c.n, wnh, c.L)
    s += mos(f"{x}ipa", m1, ab, nh, c.bp, c.p, wpl, c.L)          # series pull-up
    s += mos(f"{x}ipb", qb, bb, m1, c.bp, c.p, wpl, c.L)
    s += mos(f"{x}ina", qb, ab, nl, c.bn, c.n, wnl, c.L)          # parallel pull-down
    s += mos(f"{x}inb", qb, bb, nl, c.bn, c.n, wnl, c.L)
    s += mos(f"{x}if1", c.gnd, a, nl, c.bp, c.p, wpf, c.L)        # parallel footers
    s += mos(f"{x}if2", c.gnd, b, nl, c.bp, c.p, wpf, c.L)
    return s
