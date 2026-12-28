# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small-signal models of a board's parts, built from comprehension (haslam.circuit brief + netlist).

Each part becomes impedances between its pads (or to its internal nodes). Values are the part's
own (C, R, L from its value field) plus parasitics by package; where a part's data is unknown the
model is a class stand-in, recorded in `Board.assumptions`. The stand-ins set how the circuit's
high-frequency current divides between parts; they never decide geometry rankings (an error in
them scales a structure's price, see docs/topics/architecture/physics-driven-design.md §3).

Ports: a connector, or a module (a board of its own soldered onto this one), is where the board's
copper meets circuitry the board does not model. A port's pins carry what arrives from or leaves to
that circuitry, returning through the port's own ground pin nearest to the pin (the cable's return, or
the module's ground): a clock arriving or leaving there (haslam.excite.sources), and a rail that only the
port supplies (`_port_supplies`: the cable from the host's decoupling, or the module's own). A port is
never modelled as an IC.

Integrated circuits: every ground pin reaches one internal ground node, every supply pin of one
rail an internal supply node, each through its package (1 nH, 5 mOhm); the die holds a
decoupling capacitance between the two. Signal pins load the internal ground: outputs through a
driver resistance, inputs as their pin capacitance, analog inputs also high resistance.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from haslam.circuit import capacitors, values as V
from haslam.circuit.roles import normally_open
from .dc import GND_FN, ground_terminals

from haslam.parts import generic, packages
from haslam.parts.packages import CHIP_LW

from . import generics
from .circuit import Circuit

# package parasitics of chip passives (ESL, H) by imperial size; MLCC values from vendor data
# (Murata/TDK SPICE models put 0402 at 0.3-0.5 nH, 0805 at 0.6-1 nH), the larger end used
ESL = {"0201": 0.3e-9, "0402": 0.45e-9, "0603": 0.6e-9, "0805": 0.8e-9, "1206": 1.0e-9, "1210": 1.1e-9,
       "1812": 1.3e-9, "2512": 2.0e-9}
ESL_DEFAULT = 1.0e-9
ESL_THT = 7e-9                  # a through-hole disc or film capacitor: "a small 0.1 uF disc ... as low as 7 nH"
#                                 (Bogatin, Smith & Sandler, SIJ 2020); Murata: ~10 nH with 10 mm of lead
# MLCC capacitance under DC bias (docs/research/physics/component-priors.md). Class-2 ceramics lose
# capacitance with the DC field in their layers (Zednicek, EPCI "High CV MLCC DC/AC bias, ageing:
# capacitance loss explained", 2019: "proportional to the DC field (V/mm)"). A footprint gives the body,
# not the layer thickness t; at fixed permittivity C/volume ~ 1/t^2, so the field V/t ~ V sqrt(C/volume)
# (z, V sqrt(F/mm^3)) for a part that fills its body, as high-value parts do. C(V)/C = 1/(1 + (z/Z0)^P),
# fitted to vendor bias curves (10 uF X5R 0402/0603/0805 and 100 nF X7R 0402/0603 at 3.3 and 5 V;
# decoupling-pdn.md: 10 uF 6.3 V 0402 ~ 1.5 uF at 5 V; EPCI: 10 uF 6.3 V 0805 keeps 68-88 % at 3.3 V):
# within about 0.15 of the curves, which spread 2x between vendors for one nominal part.
DCB_Z0 = 0.011
DCB_P = 1.3
# body width = height of a full chip (mm), for its volume L x W x H with H = W (capped at 2.5 mm)
CLASS2_FROM_C = generics.CLASS2_FROM_UF * 1e-6      # an unmarked ceramic below 1 nF is taken as C0G (no bias loss)
DIELECTRIC_RE = re.compile(r"\b(X5R|X7R|X7S|X7T|X6S|X8R|X8L|Y5V|Z5U|C0G|COG|NP0|NPO|U2J|X5S)\b", re.I)
# MLCC ESR at self-resonance falls with capacitance (more electrodes in parallel): 10 mOhm x (C/1 uF)^-1/2
# gives 32 mOhm at 100 nF, 3 mOhm at 10 uF, typical of vendor impedance curves (a class stand-in, stated
# in the assumptions), clamped to 2 mOhm .. 0.5 Ohm.
ESR_1UF = 0.01
# Polarized capacitors (docs/research/physics/component-priors.md), ESL (H) and ESR (Ohm) at 100 kHz:
# - tantalum chips by EIA case: ESL of molded MnO2 parts from Vishay's tantalum FAQ (doc 40110: A 1.2,
#   B 1.6, C 2.4, D 2.7, E 2.9, V 2.5 nH); ESR from AVX TAJ maxima at 6.3-16 V (A 3-4, B 2.5-3, C 1-2,
#   D 0.4-1.1, E 0.9 Ohm), taken near the low end (typicals sit below the maxima). Polymer parts share
#   the case ESL; ESR 40 mOhm (Vishay polymer guide: 5-200 mOhm; KEMET T520 25-40 mOhm).
# - SMD aluminium (V-chip) by can diameter: ESL 4 nH (Chemi-Con: "4nH for miniature radial"); ESR from
#   Panasonic FK impedance at 100 kHz (6.3 mm 0.36, 10 mm 0.08 Ohm).
# - radial aluminium by can diameter: ESL from TDK B41858 ("8...12.5 mm -> 20 nH; 16 mm -> 26 nH; 18 mm ->
#   34 nH"), 10 nH below 8 mm (Chemi-Con 4 nH to Vishay's 5-25 nH range); ESR of low-impedance series at
#   100 kHz (TDK B41858, Panasonic FR: 5 mm 0.3, 6.3 mm 0.13, 8 mm 0.15, 10 mm 0.08 Ohm). A general-purpose
#   series runs higher. The "47 uF electrolytic ~30 nH" of decoupling-pdn.md is Bogatin's upper bound.
TANT_CASE = {"A": (1.2e-9, 3.0), "B": (1.6e-9, 2.0), "C": (2.4e-9, 1.0), "D": (2.7e-9, 0.5), "E": (2.9e-9, 0.5),
             "V": (2.5e-9, 0.5), "W": (2.6e-9, 0.5), "R": (1.2e-9, 4.0), "P": (1.2e-9, 4.0), "T": (1.6e-9, 2.0)}
TANT_CHIP = {"0805": "R", "1206": "A", "1210": "B", "2312": "C", "2917": "D"}
TANT_EIA = {"2012": "R", "3216": "A", "3528": "B", "6032": "C", "7343": "D", "7360": "E", "7361": "V"}
# the case letter of a tantalum chip: named, or behind the series in its part number (TAJB106K010, T491D107M016)
TANT_LETTER_RX = re.compile(r"(?<![a-z])(?:(?:case|size)[-_ ]?|(?:kemet|avx|eia)[-_]?)([a-evwrpt])(?![a-z0-9])|"
                            r"(?<![a-z0-9])(?:TAJ|TPS|TPM|TRJ|TCJ|TCN|NOJ|NOS|T49\d|T5[12]\d)([a-evwrpt])\d{3}", re.I)
POLYMER_ESR = 0.04
SMD_ALU = ((4.0, 1.35), (5.0, 0.8), (6.3, 0.36), (8.0, 0.17), (10.0, 0.08), (99.0, 0.05))     # (<= D mm, ESR)
SMD_ALU_ESL = 4e-9
RADIAL = ((5.0, 10e-9, 0.3), (6.3, 10e-9, 0.13), (8.0, 20e-9, 0.15), (12.5, 20e-9, 0.08), (16.0, 26e-9, 0.05),
          (999.0, 34e-9, 0.04))                                                         # (<= D mm, ESL, ESR)
AXIAL = (20e-9, 0.3)
# a regulator's output pin (power_out) as seen by its rail (a stand-in): R + L, 0.2 uH reaching 0.13 Ohm at
# 100 kHz, about where a regulator's loop stops holding its output (AMD UG933: "DC to a few hundred kHz")
REG_R = 0.05
REG_L = 0.2e-6
PKG_L = 1.0e-9                  # IC pin: bond wire plus lead
R_MIN = 1e-4                    # ohm, the least a resistive part has: the solve needs one
FUSE_R = 0.1                    # ohm, a fuse's or resettable PTC's cold resistance (class prior), rating unknown
FUSE_R_RANGE = (0.01, 1.0)      # ohm, from a cartridge's tens of mOhm to a small polyfuse's 0.1-1 Ohm
FUSE_V = 0.1                    # V, a fuse's drop at its rated current: its element melts at a set power per length, so its
                                # resistance falls as 1 / rating (ATO blade, 5x20 and chip fuses of 1-30 A: 60-150 mV)
FUSE_V_RANGE = (0.06, 0.15)     # V, the same fuses' range
FERRITE_R = 0.05                # ohm, a ferrite bead's DC resistance (class prior)
PKG_R = 5e-3
DIE_C = {"logic": 1e-9, "memory": 5e-9, "mcu": 5e-9, "fpga": 50e-9, "opamp": 20e-12, "regulator_linear": 1e-9,
         "regulator_switching": 1e-9, "adc_dac": 1e-9, "reference": 50e-12, "motor_driver": 2e-9, "": 1e-9}
R_DRIVER = 40.0                 # CMOS output, ohm
C_PIN = 5e-12                   # input pin capacitance
R_ANALOG_IN = 10e6
SUP_FN = re.compile(r"^(A|D|P)?(VDD|VCC|VIN|VBAT|VBUS|VS|VDDIO|VDDA|AVDD|DVDD|PVDD|VCCA|VCCIO|VDD\d|VCC\d|V\+|PVIN|VM)\w*$")
SW_FN = re.compile(r"^(SW|LX|PH|PHASE|SWN?\d?)$")
# a part the brief left unclassified, or called a jumper, that is a connector by its value or footprint:
# an Eagle pin header (1X07, 2X05, with a JP refdes), a card holder, a display's FPC socket
PORT_FN = re.compile(r"conn|header|socket|holder|receptacle|(?<![a-z])sim(?![a-z])|fpc|ffc|(?<![a-z0-9])\d{1,2}x\d{2}", re.I)
L_CABLE = 50e-9                 # a rail supplied through a connector: the cable's loop to the host's decoupling,
R_CABLE = 5.0                   # damped (wire, the host capacitor's ESR, the line's loss); stand-ins
C_MODULE = 1e-6                 # a rail supplied by a module's pin: the module's own decoupling


# An inductor's winding resistance (DCR) without a stated value: DCR = K L / a^2, a the body's side (sqrt of its length
# x width, mm). Physics: for one core shape scaled by a, L ~ N^2 a and R ~ N^2 a / a^2 (turn length over the wire's share
# of the window), so R / L ~ 1 / a^2 at any turn count. K (ohm mm^2 / H: 5 %, median, 95 %) fitted on the manufacturers'
# series tables of 375 shielded SMD power inductors, 22 series, 2.2-12 mm, 0.1-330 uH (Bourns SRN2512, SRN3015,
# SRN4018, SRN5040, SRN6045, SRN8040, SRP2510A, SRP3020TA, SRP4012TA, SRP4020TA, SRP5030T, SRP6060FA, SRP6540,
# SRP7028A, SRP1038A, SRP1050WA, SRP1245A, SRP1265A, SRR0604, SRR1050A, SRR1260 datasheets,
# bourns.com/docs/Product-Datasheets/<series>.pdf; Murata DFE252012F; typical DCR where the table gives one, else its
# only DCR column; the fit: tools/research/power/inductor_dcr_fit.py). No trend with size (series medians 1.8e5 ..
# 3.6e5 from 2.2 to 12 mm); sigma of ln K 0.39. Ferrite, powder and metal-alloy cores are all in the spread.
DCR_K = (1.7e5, 2.9e5, 6.1e5)
DCR_TEXT = re.compile(r"\b(?:DCR|R_?DC)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(m|u|µ)?\s*(?:Ω|ohms?|R)(?![a-z])", re.I)
# the EIA "R" code of a power inductor's part number in uH: SRP7028A-1R8M, SRN6045-4R7M, 744383360R47 ("R" the
# decimal point, a tolerance letter after it), when the value field holds a part number instead of a value; a bare
# "R" with one digit (R1) is a reference designator, not a value
L_RCODE = re.compile(r"(?<![A-Za-z0-9.])(?:[A-Z]{2,}\w*?-)?(?:(\d{1,2})R(\d{1,2})|()R(\d\d))[MNKJLY]?(?![\w.])")
L_DEFAULT = 10e-6


def inductance_of(value, text=""):
    """(L in H, how it was read) of an inductor: its value field (haslam.circuit.values.inductance), else the "R" code of
    a part number in its value or fields (SRP7028A-1R8M: 1.8 uH); (None, '') when neither reads."""
    L = V.inductance(value)
    if L is not None:
        return L, "value"
    for t in (value or "", text or ""):
        for m in L_RCODE.finditer(t):
            a, b = (m.group(1), m.group(2)) if m.group(2) else (m.group(3), m.group(4))
            uh = float(f"{a or '0'}.{b}")
            if 0 < uh <= 1000:
                return uh * 1e-6, f"part number code '{m.group(0)}'"
    return None, ""


_IND_RX = re.compile(r"IND[A-Z]*(\d\d|\d{3})(\d\d|\d{3})X(\d+)", re.I)                  # IPC-7351 INDPM7366X300, INDPM108102X400
BODY_MM = (0.2, 40)             # what an inductor's body side can be: from an 01005 chip to the largest cores on a board


def _ipc_body(name):
    """(length, width) in mm by an IPC-7351 name IND..<l><w>X<h>, or None: l and w of two digits each, or of three, in 0.1 mm and h in 0.01 mm. Some write
    all three in 0.01 mm (INDP400400X250), which in 0.1 mm would be a body flatter than any the records hold."""
    m = _IND_RX.search(name)
    if not m or len(m[1]) != len(m[2]):
        return None
    l, w, h = int(m[1]) / 10, int(m[2]) / 10, int(m[3]) / 100
    return (l / 10, w / 10) if len(m[1]) == 3 and h and math.sqrt(l * w) / h > generic.flattest() else (l, w)


def body_side(lib_id, fp=None):
    """(a, basis): an inductor's body side in mm, sqrt(length x width), from its footprint's name: the dimensions it states (KiCad's
    L_<l>x<w>mm, <l><w>Metric, a chip's code, IPC-7351 IND..<l><w>X<h>), else those of the records whose numbers open with a word of it
    (SRN6045); else its courtyard's box (body plus clearance and pads: an upper bound, so DCR_K reads low there), else its fab outline's;
    (None, '') with nothing."""
    name = packages.footprint(lib_id)
    said = packages.body(name) or _ipc_body(name)
    if said and BODY_MM[0] <= min(said) and max(said) <= BODY_MM[1]:
        return math.sqrt(said[0] * said[1]), f"body {said[0]:g} x {said[1]:g} mm (footprint name)"
    if hit := generic.side_of(name):
        return hit[0], f"body {hit[0]:.3g} mm square, of the {hit[1]} records (footprint name)"
    if fp is not None:
        from shapely.ops import unary_union
        for g, what in ((getattr(fp, "courtyard", None), "courtyard box (an upper bound on the body)"),
                        (getattr(fp, "body", None), "fab outline box")):
            if g:
                x0, y0, x1, y1 = unary_union(g).bounds
                if x1 > x0 and y1 > y0:
                    return math.sqrt((x1 - x0) * (y1 - y0)), f"{what} {x1 - x0:.3g} x {y1 - y0:.3g} mm"
    return None, ""


def inductor_dcr(L, text, side=None, side_basis="", height=None, span=None):
    """The winding's DC resistance: dict(DCR, lo, hi, source, basis). A DCR written in the part's value or fields
    ("DCR 30mOhm") is the board's; else that of the part's record; else DCR_K L / a^2, without a body size at a 4 mm body (the
    series tables' most common size), a prior whose 5-95 % range is that of comparable records (haslam.excite.generics.inductor), and where
    those refuse, that of DCR_K. A record adds the current ratings `Irms` and `Isat` (typ, lo, hi), comparable records `Isat`; a missing
    Isat is unknown. span: (low, high) of an inductance that is itself assumed (_with_span)."""
    if span:
        return _with_span(lambda x: inductor_dcr(x, text, side, side_basis, height), L, span)
    k_lo, k, k_hi = DCR_K
    own = k * L / (side or 4.0) ** 2
    known = generics.inductor(L, text or "", side, height, generics.amps(text), own)
    ratings = {q: known[q] for q in ("Irms", "Isat", "note") if q in known}
    m = DCR_TEXT.search(text or "")
    if m:
        R = float(m.group(1)) * {"m": 1e-3, "u": 1e-6, "µ": 1e-6}.get((m.group(2) or "").lower(), 1.0)
        if R > 0:
            # (no Irms: the heating of a known resistance bounds the rating closer than a record's does)
            return dict(DCR=R, lo=R, hi=R, source="board", basis=f"DCR in its value or fields ('{m.group(0)}')",
                        **{q: v for q, v in ratings.items() if q != "Irms"})
    from .beliefs import lookup
    model = {} if "note" in known else lookup(text or "")         # (a record that the board's own value contradicts is of another part)
    if "DCR_ohm" in model or "DCR_max_ohm" in model:
        most = model.get("DCR_max_ohm")
        typ, lo, hi, src = model.get("DCR_ohm") or most
        return dict(DCR=typ, lo=lo, hi=most[0] if most else hi, source="part_table", **ratings, basis="; ".join(filter(None, (known.get("basis"), "" if "DCR_ohm" in model else "worst-case DCR only", src))))
    law = f"DCR = K L / a^2 for {L * 1e6:.3g} uH and a "
    if "DCR" in known:
        R, lo, hi = known["DCR"]
        own = "" if R != own else f"; typical: {law}{side:.3g} mm body" if side else f"; typical: {law}4 mm body, its size unknown"
        return dict(DCR=R, lo=lo, hi=hi, source=known["source"], **ratings,
                    basis=known["basis"] + (f" ({side_basis})" if side and side_basis else "") + own + "; state parts.<ref>.DCR_ohm")
    if side:
        return dict(DCR=own, lo=k_lo * L / side ** 2, hi=k_hi * L / side ** 2, source="prior", **ratings,
                    basis=f"{law}{side:.3g} mm ({side_basis}); K {k_lo:.2g} .. {k_hi:.2g} ohm mm^2/H from 375 power inductors' datasheets "
                          f"(haslam.excite.models.DCR_K); state parts.<ref>.DCR_ohm")
    return dict(DCR=own, lo=k_lo * L / 144.0, hi=k_hi * L / 5.0, source="prior", **ratings,
                basis=f"DCR = K L / a^2 for {L * 1e6:.3g} uH, body size unknown (a 4 mm typical, 2.2 .. 12 mm range); "
                      f"state parts.<ref>.DCR_ohm")


def _with_span(at, L, span):
    """at(L), an inductor_dcr answer, whose inductance is itself assumed, within `span`: its typical values at both ends of that range say how far
    they move with it. That is independent of the spread at one inductance, so the logarithms add as squares. A record's or a stated value stays."""
    d = at(L)
    if d["source"] != "prior":
        return d
    ends, out = [at(x) for x in span], {}
    for q in ("DCR", "Irms", "Isat"):
        got = [e["DCR"] if q == "DCR" else e[q][0] for e in ends if q in e]
        if q in d and len(got) == 2:
            v, lo, hi = (d["DCR"], d["lo"], d["hi"]) if q == "DCR" else d[q]
            out[q] = v, v * math.exp(-math.hypot(math.log(v / lo), math.log(v / min(v, *got)))), v * math.exp(math.hypot(math.log(hi / v), math.log(max(v, *got) / v)))
    dcr = dict(zip(("DCR", "lo", "hi"), out.pop("DCR")))
    return dict({k: v for k, v in d.items() if k not in ("Irms", "Isat")}, **dcr, **out, basis=d["basis"] + "; the range of the assumed inductance is added to the winding's")


def inductance_questions(bd):
    """The evaluation's questions for the inductors whose value field states no inductance (bd.L_unstated): the part, what
    its field says, and the value assumed. haslam.intent status lists them first."""
    v = L_DEFAULT
    return [dict(subject=ref, name="L", lo=v, hi=v, unit="H", basis=f"{ref}: {why}; assumed", kind="unstated_inductance",
                 field=f"value field of {ref}", converter="converter" in why,
                 ask=f"What is the inductance of {ref}? {why[0].upper()}{why[1:]}, so {v * 1e6:g} uH is assumed; state it in the "
                     f"part's value field.")
            for ref, why in sorted(bd.L_unstated.items())] + unstated_questions(bd.unstated)


def unstated_questions(unstated):
    """The questions for the parts whose value field holds a part number or a body size instead of a value (ref -> the brief's
    attrs['value_unstated']): one for all parts of one text, with what the evaluation takes meanwhile."""
    out = {}
    for ref, u in sorted(unstated.items()):
        out.setdefault((u["quantity"], u["why"], u["value"]), (u, []))[1].append(ref)
    return [dict(subject=", ".join(refs), name=u["quantity"], value=u["value"], lo=u["lo"], hi=u["hi"], unit=u["unit"], kind="unstated_value",
                 basis=f"{u['why']}; {V.si(u['value'], u['unit'])} assumed, as boards fit in that body",
                 field=[f"value field of {r}" for r in refs],
                 ask=f"What is the {u['quantity']}{' at 100 MHz' * (u['quantity'] == 'impedance')} of {', '.join(refs)}? "
                     f"{u['why'][0].upper()}{u['why'][1:]}, so {V.si(u['value'], u['unit'])} is assumed (boards fit {V.si(u['lo'], u['unit'])} "
                     f"to {V.si(u['hi'], u['unit'])} in that body); state it in the value field.")
            for u, refs in out.values()]


def set_inductor_dcr(bd, ref, d):
    """Give the circuit model's inductor `ref` the winding resistance d (inductor_dcr's dict) in place."""
    for e in bd.circuit.elems:
        if e.name == ref and e.kind == "L":
            L = (bd.inductors.get(ref) or {}).get("L", L_DEFAULT)
            e.z = _par(_rl(d["DCR"], L), _rlc(0, 0, 5e-12))
            bd.inductors[ref] = dict(d, L=L)
            return True
    return False


def _rl(R, L):
    return lambda w: R + 1j * w * L


def _rlc(R, L, C):
    def z(w):
        return R + 1j * w * L + (1 / (1j * w * C) if C else 0)
    # above its self-resonance a capacitor part is its ESR and ESL: the edge band's model (Circuit.edge_model, which
    # uses it for kind "C" only)
    z.hf = lambda w: R + 1j * w * L
    return z


def _par(z1, z2):
    return lambda w: z1(w) * z2(w) / (z1(w) + z2(w))


@dataclass
class Board:
    """The circuit of one board plus what was assumed to build it."""
    circuit: Circuit
    ground: str
    grounds: set
    rails: dict
    pads_of: dict                 # net -> [pad tokens]
    net_of: dict                  # pad -> net
    part_kind: dict               # ref -> (kind, subtype, role)
    assumptions: list = field(default_factory=list)
    L_unstated: dict = field(default_factory=dict)  # inductor ref -> why its value field states no inductance
    unstated: dict = field(default_factory=dict)    # ref -> the brief's attrs['value_unstated']: a part number in the value field
    ic_nodes: dict = field(default_factory=dict)   # ref -> {"g": node, rail: node}
    module_nodes: dict = field(default_factory=dict)  # ref -> {"g": node, rail: node}: a clocked module's inside
    radios: dict = field(default_factory=dict)     # ref -> kind: radios the operating facts name (haslam.excite.observe)
    pin_type: dict = field(default_factory=dict)   # pad -> the schematic's pin type ('' when absent)
    pin_fn: dict = field(default_factory=dict)     # pad -> the schematic's pin name ('' when absent)
    pad_xy: dict = field(default_factory=dict)     # pad -> (x, y) mm on the board
    port: dict = field(default_factory=dict)       # ref -> "connector" | "module": where the copper meets
    #                                                circuitry off this board's model
    cell_refs: dict = field(default_factory=dict)  # commutation cell id -> the refs of its own hot loop (controller,
    #                                                switches, its loop's parts, hot-side caps, inductor, snubbers)
    inductors: dict = field(default_factory=dict)  # ref -> its winding's DC resistance (inductor_dcr's dict: DCR, lo,
    #                                                hi, source, basis, L), the circuit's R of the part; its current
    #                                                ratings Irms and Isat (typ, lo, hi) where the library gives them
    stated_R: dict = field(default_factory=dict)   # ref -> (typ, lo, hi): the resistance the operating facts state (build)
    switch_returns: dict = field(default_factory=dict)  # (controller, SW net) -> (ground net, emitter node, pins)


R_SHUNT, L_SHUNT = 0.02, 5e-9   # a jumper shunt on a 2.54 mm header: contact resistance, its loop over the pins


def rail_v(bd, net, what=""):
    """A rail's volts from the brief (bd.rails), which haslam.circuit.resolve guarantees for every rail."""
    v = bd.rails.get(net)
    if v is None:
        from haslam.circuit.resolve import MissingValue
        raise MissingValue(f"{what or 'evaluator'}: no volts for rail {net} in the brief (a brief bug)")
    return v


def header_link(bd, kind, pins):
    """(pin, pin) of a connector that is a jumper between two rails: exactly two pins with distinct numbers, no ground
    pin, on two rails of the brief whose voltages are known and equal (within 1 %); else None."""
    if kind != "connector" or len(pins) != 2 or pins[0].number == pins[1].number:
        return None
    a, b = pins
    if a.net == b.net or a.net in bd.grounds or b.net in bd.grounds:
        return None
    va, vb = bd.rails.get(a.net), bd.rails.get(b.net)
    if not va or not vb or abs(va - vb) > 0.01 * max(abs(va), abs(vb)):
        return None
    return a, b


def port_kind(kind, part, pads):
    """"connector" or "module" when the part is a port (module docstring), else None. pads: its pad count."""
    if kind in ("connector", "module"):
        return kind
    text = f"{part.value} {part.lib_id.split(':')[-1]}"
    if kind == "jumper" and pads > 3 and PORT_FN.search(text) or kind == "unknown" and PORT_FN.search(text):
        return "connector"
    return None


def build(board, brief=None, intent=None):
    """Board from a loaded haslam.board model (and its brief, built if absent). intent: the operating facts; a resistance they state
    for a part in series (parts.<ref>.R_on_ohm) is its circuit element's, so every solve has it. An inductor's DCR_ohm comes with the
    board's fields (haslam.intent.facts.name_parts)."""
    from haslam.circuit import brief as B
    from haslam.circuit.netlist import Netlist
    from haslam.intent import facts
    if brief is None:
        brief = B.build(board)
    nl = Netlist.from_board(board)
    by_ref = {p["ref"]: p for p in brief["parts"].values()}
    nets = brief["nets"]
    grounds = {n for n, d in nets.items() if d.get("role") == "ground"}
    rails = {n: d.get("volts") for n, d in nets.items() if d.get("role") == "rail"}
    # the reference ground: the ground net with the most pins, the first by name among equals (grounds is a set: its
    # order is the hash seed's)
    ground = max(sorted(grounds), key=lambda g: len(nl.nets[g].pins) if g in nl.nets else 0) if grounds else "GND"
    c = Circuit(ground)
    bd = Board(c, ground, grounds, rails, {}, {}, {})
    from haslam.intent.facts import facts_of
    from .beliefs import intent_value
    intent = facts_of(intent)
    for ref in intent.get("parts") or {}:
        iv = intent_value(intent, "parts", ref, "R_on_ohm")
        if iv:
            bd.stated_R[ref] = tuple(max(x, R_MIN) for x in iv)
            if iv[0] < R_MIN:
                bd.assumptions.append(f"{ref}: {iv[0]:g} ohm stated, {R_MIN * 1e3:g} mOhm taken (the circuit's least resistance)")
    bd._alike = {}                   # assumption text -> refs it holds for
    cell_parts = {}
    for s in brief.get("structures") or []:
        if s.get("kind") == "commutation_cell":
            for k in ("controller", "inductor"):
                if s.get(k):
                    cell_parts[s[k]] = s
            for u, _ in s.get("loop") or []:
                cell_parts.setdefault(u, s)
    # inductors' body sides (body_side) from the board's own footprints: the name, else the courtyard
    bd._sides = {fp.ref: body_side(fp.lib_id, fp) for fp in getattr(board, "footprints", []) or []
                 if (by_ref.get(fp.ref) or {}).get("kind") == "inductor"}
    uuid_of = {p["ref"]: u for u, p in brief["parts"].items()}
    ref_of = {u: p["ref"] for u, p in brief["parts"].items()}
    for s in brief.get("structures") or []:
        if s.get("kind") == "commutation_cell" and s.get("id"):
            us = [s.get(k) for k in ("controller", "inductor", "bootstrap_cap")]
            us += list((s.get("switches") or {}).values())
            us += [u for u, _ in s.get("loop") or []] + list(s.get("caps") or []) + list(s.get("snubbers") or [])
            bd.cell_refs[s["id"]] = {ref_of[u] for u in us if isinstance(u, str) and u in ref_of}
    for ref, part in nl.parts.items():
        if part.dnp:
            continue
        rec = by_ref.get(ref) or {}
        kind, sub, role = rec.get("kind") or "unknown", rec.get("subtype"), rec.get("role") or ""
        facts.check_fit(ref, kind, part.fields)
        if against := (part.fields or {}).get(facts.NAMED + "against"):
            bd.assumptions.append(f"{ref}: {against}")
        if rec.get("told"):
            bd.assumptions.append(f"{ref}: {rec['told']}")
        bd.part_kind[ref] = (kind, sub, role)
        pins = [p for p in part.active_pins()]
        for p in pins:
            tok = f"{ref}.{p.number}"
            bd.net_of[tok] = p.net
            bd.pin_type[tok] = p.ptype
            bd.pin_fn[tok] = p.fn or ""
            bd.pads_of.setdefault(p.net, []).append(tok)
        in_cell = uuid_of.get(ref) in cell_parts
        st = cell_parts.get(uuid_of.get(ref), {})
        if (st.get("class") == "boost" and st.get("controller") == uuid_of.get(ref)
                and st.get("integrated_switches") is not False and st.get("sw")):
            from haslam.circuit.roles import switch_emitter
            gnd = st.get("gnd") or bd.ground
            pins_e = sorted({p.number for p in pins if p.net == gnd and switch_emitter(p.fn)})
            if pins_e and any(p.net == st["sw"] for p in pins):
                bd.switch_returns[ref, st["sw"]] = (gnd, f"{ref}:emitter", pins_e)
        if kind == "jumper" and (sub == "normally_open" or normally_open(part)):
            bd.assumptions.append(f"{ref}: normally open jumper, no bridge fitted")
            continue
        link = header_link(bd, kind, pins)
        if link:
            # a 2-pin header between two rails of one voltage, no ground pin: a jumper (duanestorey's J10, 12V_OUT ->
            # 12V). As a port it joined nothing: the rail behind it lost its converter at AC (the DC band already reads
            # it as a series link, haslam.excite.dc). A cable cannot bring a rail in on it (no return pin), and two
            # rails of different voltages are never jumpered, so the link is safe to assume
            a, b_ = link
            c.z(ref, a.net, b_.net, _rl(R_SHUNT, L_SHUNT), f"{ref}.{a.number}", f"{ref}.{b_.number}", "short")
            bd.assumptions.append(f"{ref}: a 2-pin header between {a.net} and {b_.net} (one voltage, no ground pin): a "
                                  f"jumper shunt, {R_SHUNT * 1e3:g} mOhm and {L_SHUNT * 1e9:g} nH")
            continue
        pk = port_kind(kind, part, len(pins))
        if pk:
            bd.port[ref] = pk
            if pk != kind:
                bd.assumptions.append(f"{ref} ({kind} in the brief) is named '{part.value} {part.lib_id}': taken as a connector")
            continue                 # no circuit inside the board: the world is outside
        _part(bd, ref, part, pins, kind, sub, role, rec, in_cell, rec.get("attrs"))
    for ref, part in nl.parts.items():
        if ref not in bd.inductors and "facts.parts.DCR_ohm" in (getattr(part, "fields", None) or {}):
            kind = bd.part_kind.get(ref, ("part that is not fitted",))[0]
            bd.assumptions.append(f"{ref}: the stated parts.{ref}.DCR_ohm is not used: the circuit has no inductor {ref} between two nets "
                                  f"(it reads {ref} as: {kind})")
    from haslam.board import transform
    for fp in board.footprints:
        for p in fp.pads:
            bd.pad_xy.setdefault(f"{fp.ref}.{p.number}", transform.pad_xy(fp, p))
    # each part's largest drill (mm): a connector's class rating where its name gives none (haslam.excite.loads)
    bd._drill = {fp.ref: max([float(p.drill or 0.0) for p in fp.pads if isinstance(p.drill, (int, float))] or [0.0])
                 for fp in board.footprints}
    _port_supplies(bd)
    # parts of one value, body and bias share one assumption: said once, with all their refs
    bd.assumptions += [f"{', '.join(refs)}: {what}" for what, refs in bd._alike.items()]
    return bd


def nearest_ground(bd, ref, pad):
    """The part's ground pin nearest to its pad (the return path of a signal it drives or receives); among pins at
    the same distance, the first in ground-net name order, then the net's pad order (never bd.grounds' set order,
    which is the hash seed's)."""
    import math
    gs = [t for nt in sorted(bd.grounds) for t in bd.pads_of.get(nt, []) if t.rsplit(".", 1)[0] == ref]
    if not gs:
        return None
    x, y = bd.pad_xy.get(pad, (0.0, 0.0))
    return min(gs, key=lambda t: math.dist(bd.pad_xy.get(t, (x, y)), (x, y)) if t in bd.pad_xy else math.inf)


SINKS = ("pkg", "in", "die")    # elements that draw from a rail, but cannot supply its AC current


def _port_supplies(bd):
    """A rail whose only parts on the board draw from it (IC supply and input pins) is supplied, at AC as at
    DC, by what feeds it through a port: the cable to the host's decoupling (a connector) or the module's
    own decoupling. Each such port pin becomes that supply, to the port's nearest ground pin (a module's pins
    only, when one is on the rail: a connector beside it exports the rail). A rail with
    any other part on it (a capacitor, a regulator's output, a series part to another net) is supplied on
    the board and keeps its model unchanged."""
    c = bd.circuit
    for net in bd.rails:
        toks = bd.pads_of.get(net, [])
        pins = [t for t in toks if bd.port.get(t.rsplit(".", 1)[0])]
        mods = [t for t in pins if bd.port[t.rsplit(".", 1)[0]] == "module"]
        pins = mods or pins          # a module on the rail is its supplier; the connectors beside it export it
        if not pins or any(e.kind not in SINKS for e in c.elems if net in (e.a, e.b)):
            continue
        for t in pins:
            ref = t.rsplit(".", 1)[0]
            g = nearest_ground(bd, ref, t)
            if g is None:
                bd.assumptions.append(f"{net}: supplied through {t}, which has no ground pin beside it; left open")
                continue
            if bd.port[ref] == "module":
                par = dict(R=0.01, L=PKG_L + ESL_DEFAULT, C=C_MODULE)
                z, what = _rlc(0.01, PKG_L + ESL_DEFAULT, C_MODULE), f"the module's decoupling ({C_MODULE * 1e6:g} uF)"
            else:
                par = dict(R=R_CABLE, L=L_CABLE)
                z, what = _rl(R_CABLE, L_CABLE), f"a cable of {L_CABLE * 1e9:g} nH to the host's decoupling"
            c.z(f"{t}:supply", net, bd.net_of[g], z, t, g, "port", par=par)
            bd.assumptions.append(f"{net}: nothing on the board supplies it but {t}: {what}, returning at {g}")


def legacy_parts():
    """HASLAM_PART_MODELS=legacy: the capacitor models before the 2026-11 priors (nominal C, 10 mOhm for every
    MLCC, 4 nH / 0.3 Ohm for every polarized part): an A/B arm for the methods that price with these models
    (haslam.em.spectral's router); the evaluators should keep the default."""
    import os
    return os.environ.get("HASLAM_PART_MODELS", "").strip().lower() == "legacy"


def dielectric(text):
    """The ceramic dielectric named in a part's text ('C0G' for NP0/COG) or coded in its part number, or None."""
    m = DIELECTRIC_RE.search(text or "")
    if not m:
        return capacitors.dielectric_of_number(text)
    d = m.group(1).upper()
    return "C0G" if d in ("COG", "NP0", "NPO", "U2J") else d


def mlcc_bias_factor(C, v_bias, size, diel=None):
    """(C(V)/C, basis) of a ceramic chip capacitor of nominal C (F) at DC bias v_bias (V), body `size`
    (imperial code) and dielectric (None: unknown). See DCB_Z0."""
    if diel == "C0G" or (diel is None and C < CLASS2_FROM_C * (1 - 1e-6)):
        return 1.0, "class 1 (C0G): no DC-bias loss"
    if not v_bias or v_bias <= 0:
        return 1.0, "no DC bias known"
    lw = CHIP_LW.get(size or "", CHIP_LW["0603"])
    vol = lw[0] * lw[1] * min(lw[1], 2.5)
    z = v_bias * math.sqrt(C / vol)
    z0 = DCB_Z0 / (2.0 if diel in ("Y5V", "Z5U") else 1.0)
    k = 1.0 / (1.0 + (z / z0) ** DCB_P)
    return k, (f"DC bias {v_bias:g} V on {V.si(C, 'F')} {diel or 'class 2'} {size or '0603 (size unknown)'}: "
               f"C x {k:.2f} (field proxy V sqrt(C/volume))")


def mlcc_esr(C):
    return min(max(ESR_1UF * (C / 1e-6) ** -0.5, 2e-3), 0.5)


def ceramic(C, v_bias=None, size=None, text="", diel=None):
    """A ceramic chip capacitor of nominal C (F) at DC bias v_bias (V): dict(ESR, ESL, k = C(V)/C, basis, curve (whether a record's
    bias curve gives k), ranges {quantity: (lo, hi)}). What the parts library knows of it (haslam.excite.generics: its record, else the range over comparable records), and for what
    the library refuses the class values above (mlcc_esr, ESL, mlcc_bias_factor), as points without a range."""
    lw = CHIP_LW.get(size or "")
    diel = diel or dielectric(text)
    k, why = mlcc_bias_factor(C, v_bias, size, diel)
    own = dict(ESR=mlcc_esr(C), ESL=ESL.get(size or "", ESL_DEFAULT), k=k)
    known = generics.ceramic(C, v_bias or None, lw and lw[0] * lw[1], f"{text} {diel or ''}".strip(), V.rated_voltage(text), own["ESL"])
    said = [x for x in (known.get("basis"), known.get("note")) if x]
    if "k" not in known and k < 0.97:
        said.append(f"{why}; ESR {own['ESR'] * 1e3:.3g} mOhm (class stand-in)" if "ESR" not in known else why)
    out = {q: known[q][0] if q in known else v for q, v in own.items()}
    if v_bias and v_bias > known.get("k_to", math.inf):       # past the end of the part's curve: on by the class formula's fall
        out["k"] *= k / mlcc_bias_factor(C, known["k_to"], size, diel)[0]
    return dict(out, basis="; ".join(said), curve="k_to" in known, ranges={q: known[q][1:] for q in own if q in known})


def polar_model(pkg, tech, text, C=None):
    """A polarized capacitor of `tech` (haslam.circuit.capacitors): dict(ESL H, ESR ohm, basis, note, ranges {"ESR": (lo, hi)}). Its ESR is that of its
    record, else that of comparable records with their range (haslam.excite.generics.polar), else the class value (TANT_CASE, SMD_ALU, RADIAL)
    without one; its ESL is always the class value."""
    t = f"{pkg.text} {text}"
    poly = "polymer" in tech or "hybrid" in tech
    body = generics.can(pkg.text)
    if tech.startswith("tantalum"):
        m = TANT_LETTER_RX.search(t)
        e = generics.EIA_RX.search(t)
        lw = CHIP_LW.get(pkg.size or "")
        case = (m[1] or m[2]).upper() if m else TANT_EIA.get(e[1] + e[2]) if e else TANT_CHIP.get(pkg.size)
        esl, esr = TANT_CASE.get(case or "B", TANT_CASE["B"])
        esr = POLYMER_ESR if poly else esr
        what = f"{'polymer' if poly else 'MnO2 tantalum'} chip, case {case or 'B (unknown)'}"
        area, tall = (int(e[1]) * int(e[2]) / 100, e[3] and int(e[3]) / 10) if e else (lw and lw[0] * lw[1], None)
    else:
        kind = "polymer" if poly else "electrolytic"
        dia, tall = body or (None, None)
        area = dia and dia ** 2
        said = f"D {f'{dia:g}' if dia else '6.3 (unknown)'} mm"
        if re.search(r"Axial", t, re.I):
            (esl, esr), what, area = AXIAL, f"axial aluminium {kind}", None          # (no record is of an axial can)
        elif pkg.through_hole or re.search(r"Radial", t, re.I):
            _, esl, esr = next(r for r in RADIAL if (dia or 6.3) <= r[0])
            esr, what = POLYMER_ESR if poly else esr, f"radial aluminium {kind}, {said}"
        else:
            esr = POLYMER_ESR if poly else next(r for r in SMD_ALU if (dia or 6.3) <= r[0])[1]
            esl, what = SMD_ALU_ESL, f"SMD aluminium {kind}, {said}"
    known = generics.polar(C, tech, text, area, tall) if C and "axial" not in what else {}
    note = known.get("note", "")
    if "ESR" in known:
        esr, *span = known["ESR"]
        return dict(ESL=esl, ESR=esr, ranges={"ESR": tuple(span)}, note=note, basis=f"{what}, {known['basis']}; ESL {esl * 1e9:.2g} nH (class stand-in)")
    return dict(ESL=esl, ESR=esr, ranges={}, note=note, basis=f"{what}: ESL {esl * 1e9:.2g} nH, ESR {esr * 1e3:.3g} mOhm (class stand-in, its range unknown)")


def _bias(bd, a, b):
    """The DC voltage across two nets from the brief's rail voltages (grounds at 0), or None."""
    def v(n):
        if n in bd.grounds:
            return 0.0
        return bd.rails.get(n)
    va, vb = v(a), v(b)
    if va is None or vb is None:
        return None
    return abs(va - vb)


def _two(pins):
    nets = {}
    for p in pins:
        nets.setdefault(p.net, p)
    return list(nets.values())


def _part(bd, ref, part, pins, kind, sub, role, rec, in_cell, attrs=None):
    c = bd.circuit
    tw = _two(pins)
    pkg = V.package(part.lib_id)
    esl = ESL_THT if pkg.through_hole else ESL.get(pkg.size or "", ESL_DEFAULT)
    said = bd.stated_R.get(ref)

    def series_R(cls=None, what=""):
        """The element's par: its resistance (typ, lo, hi) where that is stated or a class value, and how it is known. The heat band samples
        it (haslam.excite.heat.params); an edit of the element changes it with the element (haslam.excite.evaluate.apply_edit)."""
        return dict(R=said, R_source="intent", R_basis="the intent file") if said else \
            dict(R=cls, R_source="prior", R_basis=f"DC resistance of {what}, no record of it: state parts.{ref}.R_on_ohm") if cls else {}

    def tok(p):
        return f"{ref}.{p.number}"
    said_by, unknown = (attrs or {}).get("value_stated"), (attrs or {}).get("value_unstated")
    if unknown:
        bd.unstated[ref] = unknown
        bd.assumptions.append(f"{ref}: {unknown['why']}; {V.si(unknown['value'], unknown['unit'])} assumed "
                              f"({V.si(unknown['lo'], unknown['unit'])} to {V.si(unknown['hi'], unknown['unit'])}); state it")
    if kind == "capacitor" and len(tw) == 2:
        text = part.text() if hasattr(part, "text") else f"{part.value} {part.lib_id}"
        C = V.capacitance(part.value)
        origin, own = "board", generic.named("capacitor", part.value or "")
        if said_by:
            C = said_by["value"]
            bd.assumptions.append(f"{ref}: {C * 1e6:g} uF from its {said_by['where']}")
        elif unknown:
            C, origin = unknown["value"], "fallback"
        elif C is None or own and own[1]["mpn"].upper() == part.value.strip().upper():    # a part number for a value: its record's, not what its digits read as
            C, how = generics.value_of("capacitor", part.value if own else text)
            if C:
                origin = "part_table"
                bd.assumptions.append(f"{ref}: {V.si(C, 'F')} from its {how}")
        if not C or C < 0:              # unread, or no capacitance at all ('0pF': a placeholder)
            C = 100e-9
            origin = "fallback"
            bd.assumptions.append(f"{ref}: value '{part.value}' unread; 100 nF assumed")
        C0, ranges = C, {}
        a, b = tw
        is_a = capacitors.of(text, part.lib_id)
        tech = is_a.tech if is_a.polarized else None
        curve_used = False
        if legacy_parts():
            esl, esr = (4e-9, 0.3) if tech else (6e-9 if pkg.through_hole else esl, 0.01)
        elif tech:
            m = polar_model(pkg, tech, text, C)
            esr, esl, ranges = m["ESR"], m["ESL"], m["ranges"]
            for said in filter(None, (m["basis"], m["note"])):
                bd._alike.setdefault(said, []).append(ref)
        else:
            vb = _bias(bd, a.net, b.net)
            if pkg.through_hole:
                esr, k = mlcc_esr(C), 1.0
                if is_a.ambiguous:
                    bd._alike.setdefault(f"AMBIGUOUS: {is_a.ambiguous}; class values of a ceramic taken", []).append(ref)
            else:
                m = ceramic(C, vb, pkg.size, text)
                esr, esl, k, ranges = m["ESR"], m["ESL"], m["k"], m["ranges"]
                curve_used = m["curve"]
                if m["basis"]:
                    bd._alike.setdefault(m["basis"], []).append(ref)
            vr = V.rated_voltage(text)
            if vr and vb and vb > vr:
                bd.assumptions.append(f"{ref}: {vb:g} V across a part rated {vr:g} V")
            C *= k
        c.z(ref, a.net, b.net, _rlc(esr, esl, C), tok(a), tok(b), "C",
            par=dict(C=C, C_nominal=C0, ESR=esr, ESL=esl, polarized=bool(tech), nominal_source=origin, bias_curve=curve_used, ranges=ranges))
    elif kind == "resistor" and len(tw) == 2:
        R = said[0] if said else V.resistance(part.value)
        if R is None and unknown:
            R = unknown["value"]
        if R is None:
            R = 1e3
            two = V.e_ohms(part.value)[1]
            bd.assumptions.append(f"{ref}: value '{part.value}' unread" + (f" ({two[0]:g} or {two[1]:g} ohm: the text does not say which)"
                                                                          if two else "") + "; 1 kOhm assumed")
        a, b = tw
        c.z(ref, a.net, b.net, _rl(max(R, R_MIN), 0.5e-9), tok(a), tok(b), "R", par=series_R())
    elif kind == "fuse" and len(tw) == 2:
        # a fuse or resettable PTC conducts: its cold resistance (class prior: tens of mOhm for a cartridge, 0.1-1 Ohm
        # for a small polyfuse); left out, it opened every rail fed through it
        a, b = tw
        amps = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(m?)A(?![a-zA-Z])", str(part.value or ""))
        amps = float(amps.group(1)) * (1e-3 if amps.group(2) else 1.0) if amps else 0.0
        cls = tuple(v / amps for v in (FUSE_V, *FUSE_V_RANGE)) if amps else (FUSE_R, *FUSE_R_RANGE)
        how = f"{FUSE_V * 1e3:g} mV at its {amps:g} A rating" if amps else "class prior"
        c.z(ref, a.net, b.net, _rl(said[0] if said else cls[0], 2e-9), tok(a), tok(b), "R", par=series_R(cls, f"a fuse ({how})"))
        if not said:
            bd.assumptions.append(f"{ref}: fuse at {cls[0] * 1e3:.3g} mOhm cold resistance ({how})")
    elif kind == "inductor" and len(tw) == 2:
        text = part.text() if hasattr(part, "text") else f"{part.value} {part.lib_id}"
        L, how = (said_by["value"], said_by["where"]) if said_by else inductance_of(part.value, text)
        from .beliefs import lookup
        model = lookup(text)
        if "L_H" in model and how!="value" and not said_by:
            L,how = model["L_H"][0],"part_table"
        if L is None and not unknown:
            L, how = generics.value_of("inductor", text)
        if L is None and unknown:
            L = unknown["value"]
        elif L is None:
            # a part number for a value with no "R" code and no record reads as nothing: the stand-in sets the
            # cell's ripple and so its peak current and AC losses, and was assumed without a word
            L = L_DEFAULT
            why = (attrs or {}).get("L_unstated")
            bd.assumptions.append(f"{ref}: value '{part.value}' unread; 10 uH assumed" + (f": {why}; state its inductance" if why else ""))
            if why:
                bd.L_unstated[ref] = why
        elif how != "value":
            bd.assumptions.append(f"{ref}: {L * 1e6:.3g} uH from its {how}")
        a, b = tw
        side, sbasis = (getattr(bd, "_sides", None) or {}).get(ref) or body_side(part.lib_id)
        d = inductor_dcr(L, text, side, sbasis, generics.height(part.lib_id), unknown and not how and (unknown["lo"], unknown["hi"]))
        field = (getattr(part, "fields", None) or {}).get("facts.parts.DCR_ohm")     # haslam.intent.facts.name_parts
        key = "R_on_ohm" if said else "DCR_ohm"
        if not said and field is not None:
            from haslam.intent.facts import interval
            said = tuple(max(x, R_MIN) for x in interval(field, f"facts.parts.{ref}.DCR_ohm"))
        if said:
            d.pop("Irms", None)                  # (the heating of a known resistance bounds the rating closer)
            d = dict(d, DCR=said[0], lo=said[1], hi=said[2], source="intent", basis=f"parts.{ref}.{key} (the intent file)")
        bd.inductors[ref] = dict(d, L=L, nominal_source=how or "fallback")
        if d["source"] not in ("board", "intent"):
            bd.assumptions.append(f"{ref}: winding {d['DCR'] * 1e3:.3g} mOhm ({d['lo'] * 1e3:.3g} .. {d['hi'] * 1e3:.3g}): "
                                  f"{d['basis']}")
        if d.get("note"):
            bd.assumptions.append(f"{ref}: {d['note']}")
        # an inductor is open at the edges of a switching cell: winding capacitance carries it. Its winding: the 50 mOhm
        # stand-in it replaced had no source and read 6x a 1.8 uH 7 mm part's datasheet DCR (and 1/3 of a 10 uH 4 mm one)
        c.z(ref, a.net, b.net, _par(_rl(d["DCR"], L), _rlc(0, 0, 5e-12)), tok(a), tok(b), "L", par=series_R())
    elif kind == "ferrite" and len(tw) == 2:
        a, b = tw
        R100 = 600.0
        m = re.search(r"(?<![\d.])" + V.NUM + r"\s*(R|ohm|Ω)", part.value or "", re.I)
        if m:
            R100 = float(m.group(1))
        else:
            e, two = V.e_ohms(part.value)
            if e:
                R100 = e
            elif two:
                bd.assumptions.append(f"{ref}: impedance '{part.value}' unread ({two[0]:g} or {two[1]:g} ohm: the text does not say "
                                      f"which); {R100:g} ohm at 100 MHz assumed")
            elif unknown:
                R100 = unknown["value"]
        Lb = R100 / (2 * 3.14159 * 50e6)
        c.z(ref, a.net, b.net, _par(_rl(said[0] if said else FERRITE_R, Lb), _rl(R100, 0)), tok(a), tok(b), "FB",
            par=series_R((FERRITE_R,) * 3, "a ferrite bead (one class value, its spread not known)"))
    elif kind == "diode" and len(tw) == 2:
        a, b = tw
        if in_cell:
            c.z(ref, a.net, b.net, _rl(0.05, 1e-9), tok(a), tok(b), "D_on")      # the commutation partner
        else:
            c.z(ref, a.net, b.net, _rlc(1.0, 1e-9, 30e-12), tok(a), tok(b), "D")
    elif kind == "transistor":
        nets = _two(pins)
        if in_cell and len(nets) >= 2:
            _switch_fet(bd, ref, pins)
        else:
            for i in range(len(nets)):
                for j in range(i + 1, len(nets)):
                    c.z(f"{ref}:{i}{j}", nets[i].net, nets[j].net, _rlc(1.0, 1e-9, 20e-12), tok(nets[i]), tok(nets[j]), "Q")
    elif kind in ("led", "crystal", "transformer", "optocoupler") and len(tw) >= 2:
        for i in range(len(tw)):
            for j in range(i + 1, len(tw)):
                c.z(f"{ref}:{i}{j}", tw[i].net, tw[j].net, _rlc(1.0, 1e-9, 10e-12), tok(tw[i]), tok(tw[j]), kind)
    elif kind in ("jumper", "switch", "net_tie") and len(tw) == 2 or (kind == "resistor" and len(tw) != 2):
        # a net tie is copper that joins two nets by design (an analog ground to the power ground at one point)
        if len(tw) == 2:
            c.z(ref, tw[0].net, tw[1].net, _rl(0.01, 1e-9), tok(tw[0]), tok(tw[1]), "short")
    elif kind == "jumper" and len(tw) > 2:
        # a 3-way solder jumper (1-2 or 2-3 bridged): which pair is closed is the board's build option, not in its
        # copper; nothing is assumed closed, and that is said (its nets may then be open in the DC band)
        bd.assumptions.append(f"{ref}: a {len(tw)}-way jumper ({', '.join(p.net for p in tw)}); which pads are bridged "
                              f"is not known, so none is")
    elif kind == "battery" and len(tw) == 2:
        c.z(ref, tw[0].net, tw[1].net, _rl(0.1, 10e-9), tok(tw[0]), tok(tw[1]), "batt")
    elif kind == "ic" or (kind == "unknown" and len(pins) > 3 and (
            any(p.net in bd.rails and (p.ptype == "power_in" or SUP_FN.match(p.fn or "")) for p in pins)
            or not any(p.ptype or p.fn for p in pins))):
        # an unclassified part is an IC only when a pin says it draws supply (typed power_in or named VDD, VCC...):
        # by pad count alone a 4-pad switch, crystal or button footprint between a rail and ground became a die
        # capacitance across the rail. A board whose pads carry neither type nor name (KiCad 5 and Eagle imports)
        # says nothing either way and keeps the pad-count rule
        if kind == "unknown":
            bd.assumptions.append(f"{ref}: unclassified, with a supply pin: modelled as an IC")
        if sub == "load_switch":
            from haslam.circuit.roles import cells_flag
            if cells_flag("HASLAM_CELLS_EXTBB"):
                _pass_element(bd, ref, pins)
        _ic(bd, ref, part, pins, sub or "", role)
    # connectors, test points, holes, fiducials: no circuit inside the board (the world is outside)


PASS_R = 0.03                   # ohm, a load switch's or eFuse's on-resistance (class prior: TPS22xxx, TPS259x 10-60 mOhm)
PASS_IN = re.compile(r"^(P?VIN\d*|IN\d*|VI|VBUS_?IN)$", re.I)
PASS_OUT = re.compile(r"^(P?VOUT\d*|OUT\d*|VO|VBUS_?OUT)$", re.I)


def _pass_element(bd, ref, pins):
    """A load switch or eFuse conducts from its input pins to its output pins (closed in operation): PASS_R, no
    inductance of its own (its pins' copper carries that), so a converter leg's capacitor behind it is in the loop.
    With HASLAM_CELLS_EXTBB only for now (it changes every board with a load switch's field solve); the DC band keeps
    the switch as its own feed."""
    ins = [p for p in pins if PASS_IN.match(p.fn or "") and p.net]
    outs = [p for p in pins if PASS_OUT.match(p.fn or "") and p.net]
    if not ins or not outs or ins[0].net == outs[0].net:
        return
    bd.circuit.z(f"{ref}:pass", ins[0].net, outs[0].net, _rl(PASS_R, 0.0), f"{ref}.{ins[0].number}",
                 f"{ref}.{outs[0].number}", "pass")      # not a DC element: the DC band keeps its own feeds
    bd.assumptions.append(f"{ref}: a load switch / eFuse, closed, at {PASS_R * 1e3:g} mOhm (class prior)")


def _ic(bd, ref, part, pins, sub, role):
    c = bd.circuit
    g = f"{ref}:gnd"
    nodes = {"g": g}
    emitters = []
    for (ctrl, _), (net, node, numbers) in bd.switch_returns.items():
        if ctrl == ref:
            for n in numbers:
                c.z(f"{ref}.{n}:pkg", net, node, _rl(PKG_R, PKG_L), f"{ref}.{n}", None, "pkg")
            emitters.extend(numbers)
    # Keep explicit reference pins on floating supplies as candidates, but
    # never turn a grounded input into a parallel low-impedance package lead.
    gpins = ground_terminals((p, p.ptype, p.fn) for p in pins if p.number not in emitters and
                             (p.net in bd.grounds or GND_FN.match(p.fn or "")))
    if not gpins:
        bd.assumptions.append(f"{ref}: no ground pin found; its signal pins reference the board ground")
        g = bd.ground
        nodes["g"] = g
    for p in gpins:
        c.z(f"{ref}.{p.number}:pkg", p.net, g, _rl(PKG_R, PKG_L), f"{ref}.{p.number}", None, "pkg")
    dc = DIE_C.get(sub, DIE_C[""])
    for p in pins:
        if p in gpins or p.number in emitters:
            continue
        t = f"{ref}.{p.number}"
        fn = p.fn or ""
        if (ref, p.net) in bd.switch_returns:
            # The off-state switch capacitance closes at its emitter, not logic ground.
            emitter = bd.switch_returns[ref, p.net][1]
            c.z(f"{t}:sw", p.net, emitter, _rlc(1.0, PKG_L, 200e-12), t, None, "sw_off")
        elif p.net in bd.rails and (p.ptype in ("power_in", "") or SUP_FN.match(fn)) and not SW_FN.match(fn):
            v = f"{ref}:{p.net}"
            if v not in nodes.values():
                nodes[p.net] = v
                c.z(f"{ref}:{p.net}:die", v, g, _rlc(0.1, 0, dc), None, None, "die")
            c.z(f"{t}:pkg", p.net, v, _rl(PKG_R, PKG_L), t, None, "pkg")
        elif p.ptype == "power_out":
            c.z(f"{t}:out", p.net, g, _rl(REG_R, REG_L), t, None, "reg_out", par=dict(R=REG_R, L=REG_L))
        elif SW_FN.match(fn):
            c.z(f"{t}:sw", p.net, g, _rlc(1.0, PKG_L, 200e-12), t, None, "sw_off")     # switch node C (off)
        elif p.ptype in ("output", "tri_state", "open_collector", "open_emitter"):
            c.z(f"{t}:drv", p.net, g, _rl(R_DRIVER, PKG_L), t, None, "drv")
        else:
            an = bd.part_kind and p.net and False
            c.z(f"{t}:in", p.net, g, _par(_rl(R_ANALOG_IN, PKG_L), _rlc(0, PKG_L, C_PIN)), t, None, "in")
    bd.ic_nodes[ref] = nodes


def _switch_fet(bd, ref, pins):
    """Discrete switch parasitics. haslam.excite.sources adds the driven
    channel and, for a proven synchronous pair, its conducting partner."""
    c = bd.circuit
    by = {}
    for p in pins:
        by.setdefault(p.net, p)
    nets = list(by.values())
    for i in range(len(nets)):
        for j in range(i + 1, len(nets)):
            c.z(f"{ref}:{i}{j}", nets[i].net, nets[j].net, _rlc(1.0, 1e-9, 100e-12),
                f"{ref}.{nets[i].number}", f"{ref}.{nets[j].number}", "Q_cell")
