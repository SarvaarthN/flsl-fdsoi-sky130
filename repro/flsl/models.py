"""Behavioural BSIM4 model cards approximating a 22nm FDSOI and a 28nm bulk process.

The real 22FDX PDK is proprietary, so these cards are PTM-style BSIM4 cards calibrated
against the anchor numbers published in the paper (Fig. 2 leakage totals/breakdown).

FDSOI is emulated by:
  * junction leakage suppressed (buried oxide -> no drain/source-to-substrate PN junction),
  * negligible bulk body effect (k1 ~ 0); back-gate bias modelled as a linear Vth shift
    of BG_COEF volts per volt of back-gate bias (70 mV/V, typical for thin-BOX FDSOI).
Bulk is emulated by a normal body effect plus significant junction / GIDL leakage.
"""

BG_COEF = 0.070
# Reverse body bias on the regular-well HVT/UHVT devices. The paper's own PDK simulation
# (Fig. 3b) shows high RBB buys only ~1.3x leakage on HVT-CMOS (other leakage floors take
# over); this effective coefficient is calibrated to reproduce that observation.
BG_COEF_RBB_RW = 0.0065
ETA0_FDSOI = 0.006  # DIBL coefficient
GATE_TOXREF = 1.45e-9 * 0.37  # sets gate-tunnelling magnitude via (toxref/toxe)^ntox

# |Vth0| per flavour (nmos, pmos) in volts
VTH = {
    ("fdsoi", "LVT"): (0.45, 0.45),
    ("fdsoi", "HVT"): (0.545, 0.545),
    ("fdsoi", "UHVT"): (0.585, 0.585),
    ("bulk", "LVT"): (0.35, 0.35),
    ("bulk", "EHVT"): (0.61, 0.61),
}

# Junction saturation current density (A/m^2) - bulk only. LVT devices carry heavier
# halo doping -> much higher band-to-band / junction leakage.
JSS_BULK = {"LVT": 75.0, "EHVT": 25.0}

L_DRAWN = {"fdsoi": 20e-9, "bulk": 30e-9}
W_MIN = 80e-9


def _card(name, typ, vth0, tech, flavor, gate=True, junction=True, tox=1.0):
    sign = 1 if typ == "nmos" else -1
    is_bulk = tech == "bulk"
    jss = JSS_BULK.get(flavor, 0.0) if (is_bulk and junction) else 0.0
    u0 = 0.030 if typ == "nmos" else 0.012
    igc = 1 if gate else 0
    # gate tunnelling params (tuned so FLSL-FDSOI is gate-leakage dominated at 0.8V, Fig. 2)
    aigc = 0.0136 if typ == "nmos" else 0.0098
    bigc = 0.00171 if typ == "nmos" else 0.00075
    cigc = 0.075 if typ == "nmos" else 0.03
    k1 = 0.40 if is_bulk else 0.02
    gidl = 0.0 if not (is_bulk and junction) else (2e-8 if flavor == "LVT" else 1e-10)
    return f"""
.model {name} {typ} level=54 version=4.8
+ binunit=1 paramchk=0 mobmod=0 capmod=2 igcmod={igc} igbmod={igc} geomod=1 diomod=1
+ rdsmod=0 rbodymod=0 rgatemod=0 permod=1 acnqsmod=0 trnqsmod=0 tempmod=0 gidlmod=0
+ tnom=25 toxe={1.45e-9*tox:.5g} toxp={1.2e-9*tox:.5g} toxm=1.45e-9 dtox=0.25e-9 epsrox=3.9 toxref={GATE_TOXREF * (0.51 if is_bulk else 1.07):.4g}
+ wint=0 lint=0 xl=0 xw=0 dlc=0 dwc=0
+ vth0={sign*vth0:.4f} k1={k1} k2=0 k3=0 k3b=0 w0=2.5e-6 dvt0=1 dvt1=2 dvt2=0
+ dvt0w=0 dvt1w=0 dvt2w=0 dsub=0.1 minv=0.05 voffl=0 dvtp0=1e-11 dvtp1=0.1 lpe0=0 lpeb=0
+ xj=7e-9 ngate=1e23 ndep=3.4e18 nsd=2e20 phin=0 cdsc=0 cdscb=0 cdscd=0 cit=0
+ voff=-0.13 nfactor={1.5 if is_bulk else 1.25} eta0={0.012 if is_bulk else ETA0_FDSOI} etab=0
+ u0={u0} ua=6e-10 ub=1.2e-18 uc=0 vsat={2.5e5 if typ=='nmos' else 2.1e5}
+ a0=1 ags=0 a1=0 a2=1 b0=0 b1=0 keta=0.04 dwg=0 dwb=0 pclm=0.02 pdiblc1=0.001 pdiblc2=0.001
+ pdiblcb=-0.005 drout=0.5 pvag=1e-20 delta=0.01 pscbe1=8.14e8 pscbe2=1e-7 fprout=0.2
+ pdits=0.01 pditsd=0.23 pditsl=2.3e6 rsh=5 rdsw=150 rsw=80 rdw=80 rdswmin=0 rdwmin=0 rswmin=0
+ prwg=0 prwb=0 wr=1 alpha0=0 alpha1=0 beta0=30
+ agidl={gidl} bgidl=2.1e9 cgidl=0.0002 egidl=0.8 agisl={gidl} bgisl=2.1e9 cgisl=0.0002 egisl=0.8
+ aigbacc=0.012 bigbacc=0.0028 cigbacc=0.002 nigbacc=1 aigbinv=0.014 bigbinv=0.004 cigbinv=0.004
+ eigbinv=1.1 nigbinv=3 aigc={aigc} bigc={bigc} cigc={cigc} aigs={aigc} bigs={bigc} cigs={cigc}
+ aigd={aigc} bigd={bigc} cigd={cigc} nigc=1 poxedge=1 pigcd=1 ntox=4 dlcig=2.5e-9 dlcigd=2.5e-9
+ cgso=1.0e-10 cgdo=1.0e-10 cgbo=0 cgdl=2.0e-11 cgsl=2.0e-11 ckappas=0.03 ckappad=0.03
+ acde=1 moin=15 noff=0.9 voffcv=0.02
+ kt1=-0.11 kt1l=0 kt2=0.022 ute=-1.5 ua1=4.31e-09 ub1=7.61e-18 uc1=-5.6e-11 prt=0 at=33000
+ jss={jss} jsws={jss*1e-8} jswgs={jss*1e-8} njs=1 ijthsfwd=0.01 ijthsrev=0.001 bvs=10 xjbvs=1
+ pbs=1 cjs=0.0005 mjs=0.5 pbsws=1 cjsws=5e-10 mjsws=0.33 pbswgs=1 cjswgs=3e-10 mjswgs=0.33
+ xtis=3
"""


def model_lib(tech, flavor, bb=0.0, gate=True, junction=True, suffix="", dvn=0.0, dvp=0.0, tox=1.0):
    """Return (.model text, nmos name, pmos name).

    bb: back-gate bias magnitude in volts. bb>0 = forward body bias (lower |Vth|),
        bb<0 = reverse body bias. Applied symmetrically to NMOS (+bb) and PMOS (-bb).
    dvn, dvp, tox: global process shifts (|Vth| shift in V, relative oxide thickness).
    """
    vn, vp = VTH[(tech, flavor)]
    vn, vp = vn + dvn, vp + dvp
    if tech == "fdsoi":
        k = BG_COEF_RBB_RW if (bb < 0 and flavor in ("HVT", "UHVT")) else BG_COEF
        vn -= k * bb
        vp -= k * bb
    nn = f"n_{tech}_{flavor}{suffix}".lower()
    pn = f"p_{tech}_{flavor}{suffix}".lower()
    txt = _card(nn, "nmos", vn, tech, flavor, gate, junction, tox) + _card(pn, "pmos", vp, tech, flavor, gate, junction, tox)
    return txt, nn, pn
