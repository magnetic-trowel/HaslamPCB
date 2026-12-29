# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The operating load of a converter stage whose load the facts do not state.

A power stage priced at the sum of its rail's class priors ran at a few mA (a connector export at 1 % of its rating:
thermal and loss terms meaningless) or at several amperes (a processor's 1 A on each of its rails: 12 W of board
heat), and nothing kept it under its weakest part's rating (a buck put 1.8 A through an inductor rated 0.7 A because
only its controller's 3 A capped it). Without a stated load the evaluator now assumes

    I_out = f(role) x R,   R = min(ratings of the stage's current-carrying parts, as output current)

The ratings (each converted to the output current it allows, haslam.physics.converter, at the typical duty):
1. the controller's I_out max: the part table (haslam.parts.board, the datasheet library), else the switcher table
   (haslam.circuit.part_limits.SWITCHER_TABLE), else the library's class prior (CLASS_A, an interval);
   Not the class prior where the main switch is a transistor outside the controller: that one's rating (3) then bounds
   the current, which the controller never carries;
2. the inductor's current rating: an "<x> A" in its value, else estimated from its self-heating (inductor_rating);
3. its external switches' I_D max and its rectifier's I_F max (part table), the rectifier carrying I_L (1 - D);
4. the output connector's class rating (haslam.route.critical_rails.CONNECTOR_A, by name, else by drill), when the
   output leaves the board through it.
A controller with no datasheet or table rating takes a prior from the datasheet library's converters of its class and
package size (CLASS_A: median and 10-90 % of their I_out max), as an interval: the stage's band widens to f R_lo / 3 ..
min(3 f R_hi, R_hi), and the question says the controller's rating is a class prior. A cell whose controller is no
converter (a load switch, a motor driver: the brief read a switch as a cell) gets no stage load.

The role (role_of), from the circuit: a stage whose output rail has a power connector on it (the brief's power or
USB connector: a named power connector, or one with 60 % or more of its pins on rails and ground) is a power-
conversion stage whose output leaves the board: f = 0.6. Otherwise its output powers on-board parts (an MCU and a
few peripherals; a debug header's supply pin is no power output): f = 0.1. The band is x/3 .. x3 of the typical,
never above R (a corner above the weakest rating is no operating point of the board).

Inductor rating (inductor_rating). Bourns, Coilcraft and Murata rate a power inductor's I_rms as the DC current that
heats it 40 K above ambient, so I_rms = sqrt(40 K / (R_th DCR)). DCR: the part's (stated, or written on it), else the
prior K L / a^2 (haslam.excite.models.inductor_dcr). R_th = RTH_1MM a^-RTH_P, a the body's side: fitted on 370 rows
of 22 series tables (Bourns SRN/SRP/SRR, Murata DFE; tools/research/power/inductor_rating_fit.py). Against the tables'
own ratings the estimate is 0.57 .. 2.1 x (5-95 %) with the DCR prior and 0.67 .. 1.65 x with the table's DCR; that
spread is its interval.

Stated loads win: cells.<id>.I_out_A, I_A or I_switch_A (haslam.excite.params), nets.<rail>.I_A (the rail's whole
current, read here as the stage's I_out), and any load current the facts state on the stage's rail or below it
(haslam.excite.dc keeps them and does not assume the stage's load there). Every assumed load is said in the
evaluation's `questions` (kind "assumed_load": value, basis, the facts key to state) and in haslam.intent status.
"""
from __future__ import annotations

import math
import re

from haslam.circuit.part_limits import rated_output, table_row
from haslam.intent.facts import part_name, part_number, part_text
from haslam.physics import converter as CV

from . import generics

FRACTION = {"power": 0.6, "onboard": 0.1}
# A controller no datasheet or table rates: its output-current rating as a prior from the datasheet library's verified
# I_out max of switching regulators and chargers (tools/research/power/controller_rating_fit.py, Dec 2026), by class and
# package: (q10, median, q90, n). The class is the datasheet's own words, else its voltages (an output above the input's
# maximum: a boost). The package's pin count separates bucks (<= 6 pins, SOT-23-5/6, TSOT-26, DFN-6: median 1.0 A;
# > 6 pins: 2.0 A); a bin or class under 10 parts takes the class, or the pooled converters (buck-boost and
# inverting: 3 parts).
CLASS_A = {
    "buck": {"any": (0.501, 2.0, 4.9, 63), "<=6": (0.5, 1.0, 3.0, 25), ">6": (1.0, 2.0, 4.5, 19)},
    "boost": {"any": (0.2, 0.75, 1.3, 19), "<=6": (0.2, 0.65, 1.23, 15), ">6": (0.2, 0.75, 1.3, 19)},
    "buckboost": {"any": (0.5, 1.25, 4.3, 85), "<=6": (0.5, 1.25, 4.3, 85), ">6": (0.5, 1.25, 4.3, 85)},
}
CLASS_OF = {"buck": "buck", "inverting_buck": "buck", "boost": "boost", "boost_led": "boost",
            "inverting_buck_boost": "buckboost", "buck_boost_4switch": "buckboost"}
CLASS_NOTE = {"buckboost": " (buck-boost: 3 library parts, the pooled converters' prior)"}


def package_pins(text):
    """'<=6', '>6' or None: a package's pin count bin from its name (SOT-23-6, TSOT26, DFN-6, SOIC-8, QFN-16 ...), the
    binning controller_rating_fit.py fits by."""
    t = (text or "").upper()
    if re.search(r"SOT-?23-?[56]|TSOT|SC-?70|SOT-?563|SOT-?23\b|SOT-?89|TO-?92", t):
        return "<=6"
    m = re.search(r"(?:SO|SOIC|MSOP|DFN|QFN|SON|WSON|TSSOP|HTSSOP|VQFN|LGA|BGA|ESOP|SOP|HSOP|TO-220|TO-263|DDPAK)[-_ ]?(\d+)", t)
    if not m:
        return None
    return "<=6" if int(m.group(1)) <= 6 else ">6"


def controller_prior(top, text):
    """(lo, typ, hi, n, label) of an unrated controller's output-current rating (CLASS_A)."""
    cls = CLASS_OF.get(top, "buck")
    b = package_pins(text) or "any"
    lo, typ, hi, n = CLASS_A[cls][b]
    what = {"<=6": "<= 6-pin package", ">6": "> 6-pin package", "any": "package not read"}[b]
    return lo, typ, hi, n, f"{cls}, {what}: {n} library converters{CLASS_NOTE.get(cls, '')}"


# controller subtypes that convert no power: a cell the brief found around one (a load switch feeding a toroid, a motor
# driver's half bridge) is no converter stage, and gets no stage load
# (not an MCU or radio: RP2350, nRF52 and STM32U5 carry a buck of their own for their core)
NOT_CONVERTERS = ("load_switch", "regulator_linear", "memory", "logic", "sensor", "interface", "opamp", "audio_amp",
                  "motor_driver", "esd_array", "phy", "adc_dac", "reference", "current_sense")
BAND = 3.0                       # the assumed load's interval: x/3 .. x3 (never above the rating)
POWER_CONNECTORS = ("power", "usb")       # brief connector subtypes through which a stage's output leaves as power
T_RISE_K = 40.0                  # K: the I_rms rating definition (Bourns, Coilcraft, Murata)
RTH_1MM, RTH_P = 176.0, 0.577    # K/W at a 1 mm body, size exponent (inductor_rating_fit.py: 370 parts, 22 series)
# the estimate over the tables' ratings, 5 % and 95 %: with the DCR prior, and with a known DCR (stated or written)
I_EST_SPREAD = {"prior": (0.57, 2.1), "known": (0.67, 1.65)}
DCDC = ("buck", "boost", "boost_led", "inverting_buck_boost", "inverting_buck", "buck_boost_4switch")


def inductor_rating(ref, value, bd):
    """dict(I, lo, hi, source, basis) of inductor ref's current rating (the inductor's DC current): an "<x> A" in its
    value ("board"), else the 40 K rating of the parts library (its record, or the range over comparable ones, "prior"), else the
    40 K self-heating estimate from its DCR and body size ("prior"); None without either."""
    from haslam.circuit.values import current_rating
    v = current_rating(value)
    if v:
        return dict(I=v, lo=v, hi=v, source="board", basis=f"inductor {ref} {v:g} A (its value)")
    d = (getattr(bd, "inductors", None) or {}).get(ref) if bd is not None else None
    if not d or not d.get("DCR"):
        return None
    if d.get("Irms"):
        I, lo, hi = d["Irms"]
        return dict(I=I, lo=lo, hi=hi, source="prior" if lo < hi else "part_table",
                    basis=f"inductor {ref} {I:.3g} A for a 40 K rise ({lo:.3g} .. {hi:.3g} A), parts library: {d['basis']}")
    side, sbasis = (getattr(bd, "_sides", None) or {}).get(ref) or (None, "")
    a = side or 4.0
    rth = RTH_1MM * a ** -RTH_P
    I = math.sqrt(T_RISE_K / (rth * d["DCR"]))
    lo, hi = I_EST_SPREAD["prior" if d.get("source") == "prior" else "known"]
    return dict(I=I, lo=lo * I, hi=hi * I, source="prior",
                basis=(f"inductor {ref} {I:.3g} A est. from DCR and size (40 K self-heating, the I_rms definition: "
                       f"DCR {d['DCR'] * 1e3:.3g} mOhm {'prior K L/a^2' if d.get('source') == 'prior' else 'known'}, "
                       f"R_th {rth:.0f} K/W at a {a:.2g} mm body"
                       f"{'' if side else ' (size unknown: 4 mm typical)'}; {lo:g}-{hi:g} x)"))


def connector_rating(ref, text, bd):
    """(A, basis) of a connector's class rating: haslam.route.critical_rails.CONNECTOR_A by its name, else 5 A
    with a drill of 1 mm or more, else 1 A (critical_rails.connector_rating's rule, from the model's own drills)."""
    from haslam.route.critical_rails import CONNECTOR_A
    for pat, a in CONNECTOR_A:
        if re.search(pat, text or "", re.I):
            return a, f"connector {ref} {a:g} A (class rating, '{pat.split('|')[0]}')"
    dr = (getattr(bd, "_drill", None) or {}).get(ref, 0.0) if bd is not None else 0.0
    a = 5.0 if dr >= 1.0 else 1.0
    return a, f"connector {ref} {a:g} A (class rating by its {dr:g} mm drill)"


def role_of(st, brief, bd, sid):
    """(role, [output connectors], basis): 'power' when the stage's output rail leaves the board through a power or
    USB connector (the brief's connector subtype), else 'onboard'."""
    vout = st.get("vout")
    if not vout or bd is None:
        return "onboard", [], "output rail unknown: taken as powering on-board parts"
    mine = set((getattr(bd, "cell_refs", None) or {}).get(sid) or ())
    by_ref = {p["ref"]: p for p in (brief.get("parts") or {}).values()}
    on = sorted({t.rsplit(".", 1)[0] for t, n in (bd.net_of or {}).items() if n == vout} - mine)
    conns = [r for r in on if (by_ref.get(r) or {}).get("kind") == "connector"]
    power = [r for r in conns if (by_ref.get(r) or {}).get("subtype") in POWER_CONNECTORS]
    if power:
        return "power", power, f"output {vout} leaves the board through {', '.join(power)} (power connector)"
    other = f"; {', '.join(conns)} carry it on a signal header, not as power" if conns else ""
    return "onboard", [], f"output {vout} powers on-board parts only{other}"


def stated_rail_current(intent, vout):
    """(typ, lo, hi) of nets.<vout>.I_A in the facts, or None."""
    from .beliefs import intent_value
    return intent_value(intent, "nets", vout, "I_A") if vout else None


def at_duty(d, D):
    """The default load d (stage_default) of a stage that runs at duty D. d's part ratings were turned into output
    current at the duty known there, 0.5 where a rail's voltage was not: a boost's 3.25 A switch then passed for 1.6 A
    out, and the loads below it for real, where at a ratio of five it gives 0.6 A."""
    if d["source"] == "intent" or abs(D - d["D"]) <= 1e-3:
        return d
    def k(path):
        """Output current per ampere of the rated part at D, over that at d's duty."""
        out = lambda D: CV.output_from_inductor(d["topology"], 1.0, D) / (
            max(CV.rectifier_current(d["topology"], 1.0, D), 1e-3) if path == "rectifier" else 1.0)
        return 1.0 if path == "output" else out(D) / out(d["D"])
    ratings = sorted((dict(x, **{f: round(x[f] * k(x["path"]), 4) for f in ("A", "lo", "hi")}) for x in d["ratings"]),
                     key=lambda x: x["A"])
    R, R_hi = ratings[0]["A"], min(x["hi"] for x in ratings)
    if R == round(d["R"], 4) and R_hi == round(d["R_hi"], 4):
        return d
    typ, lo, hi = (x * R / d["R"] for x in d["I_out"])
    said = f"at the duty {D:.2g} the stage runs at"
    return dict(d, D=D, ratings=ratings, R=R, R_hi=R_hi, R_basis=f"{ratings[0]['what'].split(' = ')[0]}, {R:.3g} A out {said}",
                I_out=(typ, lo, min(hi, R_hi)), basis=f"{d['basis']}; {typ:.3g} A {said}",
                ask=f"{d['ask']} The assumption is {typ:.3g} A {said}.")


def stage_default(sid, st, brief, bd, intent, text, top, vi, vo, eta=None):
    """The operating load of cell sid without a stated one: dict(role, role_basis, connectors, fraction, R, ratings,
    I_out (typ, lo, hi), source, basis, ask, field), or None (not a DC-DC topology, or the model is missing).
    nets.<vout>.I_A in the facts is the stage's I_out (source intent)."""
    from .beliefs import lookup
    from .params import external_fets
    if top not in DCDC or bd is None:
        return None
    sub = ((brief.get("parts") or {}).get(st.get("controller")) or {}).get("subtype")
    if sub in NOT_CONVERTERS:
        return None              # the brief read a switch (a load switch into a toroid) as a cell: no stage to load
    vout = st.get("vout")
    parts = brief.get("parts") or {}
    ref = lambda u: (parts.get(u) or {}).get("ref")
    ptext = lambda u: part_text(parts.get(u) or {}, intent)            # with the part number the facts give, which goes first
    try:
        D = CV.duty(top, vi, vo) if vi and vo else 0.5
    except (ValueError, ZeroDivisionError):
        D = 0.5
    D = min(max(D, 0.02), 0.98)
    role, conns, rbasis = role_of(st, brief, bd, sid)
    stated = stated_rail_current(intent, vout)
    ratings = []                                     # (output A, label, detail, (lo, hi) output A)

    def add(I, I_out, label, detail, span=None, path="output"):
        conv = f" = {I_out:.3g} A out" if abs(I_out - I) > 0.005 * I else ""
        ratings.append((I_out, f"{label}{conv}", detail, span or (I_out, I_out), path))
    unrated = None
    fets = external_fets(st, brief, bd)
    outside = "main" in fets
    pvalue = lambda u: part_name(parts.get(u) or {}, intent)
    tab = lookup(text, value=pvalue(st.get("controller")) or None)
    c = ref(st.get("controller")) or "controller"
    rated = rated_output(pvalue(st.get("controller")) or "")
    if rated:
        v, lo_, hi_, why = rated
        add(v, v, f"controller {c} {v:.3g} A" + (f" ({lo_:g}-{hi_:g})" if lo_ < hi_ else ""), f"rated output ({why})", span=(lo_, hi_))
    elif "I_out_max_A" in tab:
        v = tab["I_out_max_A"][0]
        add(v, v, f"controller {c} {v:g} A", f"datasheet I_out max ({str(tab['I_out_max_A'][3])[:120]})")
    elif "I_sw_max_A" in tab:
        # no output current rated: the switch current limit bounds the inductor current, as a rating of the inductor does
        v = tab["I_sw_max_A"][0]
        add(v, CV.output_from_inductor(top, v, D), f"controller {c} switch limit {v:g} A",
            f"datasheet switch current limit, no output current rated ({str(tab['I_sw_max_A'][3])[:120]})", path="inductor")
    else:
        row = table_row(part_number(parts.get(st.get("controller")) or {}, intent) or text)
        if row and row[2]:
            add(row[2], row[2], f"controller {c} {row[2]:g} A",
                f"rated output in haslam.circuit.part_limits.SWITCHER_TABLE ({row[5]})")
        elif row and row[3]:
            add(row[3], CV.output_from_inductor(top, row[3], D), f"controller {c} switch limit {row[3]:g} A",
                f"switch current limit in haslam.circuit.part_limits.SWITCHER_TABLE ({row[5]})", path="inductor")
        elif st.get("controller") and not outside:
            # a controller no table knows still carries the stage's current (an integrated switch): its rating is a
            # prior from the library's converters of its class and package, an interval (CLASS_A)
            lo_, v, hi_, n_, why = controller_prior(top, ptext(st.get("controller")))
            unrated = (c, v, lo_, hi_, why)
            add(v, v, f"controller {c} {v:g} A (class prior {lo_:g}-{hi_:g})",
                f"no datasheet or table rating: the I_out max of {why} (10-90 %; haslam.excite.loads.CLASS_A)",
                span=(lo_, hi_))
    L = ref(st.get("inductor"))
    ind = inductor_rating(L, (parts.get(st.get("inductor")) or {}).get("value") or "", bd) if L else None
    if ind:
        add(ind["I"], CV.output_from_inductor(top, ind["I"], D),
            f"inductor {L} {ind['I']:.3g} A" + (" est. from its value and size" if ind["source"] == "prior" else ""),
            ind["basis"] + (f"; est. interval {ind['lo']:.2g}-{ind['hi']:.2g} A" if ind["source"] == "prior" else ""), path="inductor")
    sw = st.get("switches") or {}
    for k in ("high", "low"):
        u = sw.get(k)
        if u and u != st.get("controller"):
            t = lookup(ptext(u), value=pvalue(u))
            if "I_d_max_A" in t:
                refs = next((f[2] for f in fets.values() if f[0] == ref(u)), (ref(u),))
                v = len(refs) * t["I_d_max_A"][0]
                add(v, CV.output_from_inductor(top, v, D), f"switch {' and '.join(refs)} {v:g} A", "datasheet I_D max",
                    path="inductor")
    u = sw.get("rectifier")
    if u and u != st.get("controller"):
        t = lookup(ptext(u), value=pvalue(u))
        if "I_f_max_A" in t:
            v = t["I_f_max_A"][0]
            per = max(CV.rectifier_current(top, 1.0, D), 1e-3)
            add(v, CV.output_from_inductor(top, v / per, D), f"rectifier {ref(u)} {v:g} A",
                "datasheet I_F max; it carries I_L (1 - D)", path="rectifier")
    if role == "power":
        by_ref = {p["ref"]: p for p in parts.values()}
        best = max(((*connector_rating(r, " ".join(str(by_ref[r].get(k) or "") for k in ("value", "lib_id")), bd), r)
                    for r in conns), key=lambda x: (x[0], x[2]))
        add(best[0], best[0], f"connector {best[2]} {best[0]:g} A", best[1])
        conns = [best[2]]
    if not ratings:
        lo_, v, hi_, n_, why = controller_prior(top, "")
        unrated = ("the stage", v, lo_, hi_, why)
        ratings.append((v, f"class prior {v:g} A ({lo_:g}-{hi_:g})", f"no part rated: the I_out max of {why}",
                        (lo_, hi_), "output"))
    ratings.sort(key=lambda x: x[0])
    R, rb = ratings[0][0], ratings[0][1]
    R_lo, R_hi = min(x[3][0] for x in ratings), min(x[3][1] for x in ratings)
    if stated:
        typ, lo, hi = stated
        f = None
        src, basis = "intent", f"nets.{vout}.I_A (the facts)"
    else:
        f = FRACTION[role]
        typ = f * R
        # an unrated controller's interval widens the band: f R_lo / 3 .. min(3 f R_hi, R_hi), never above the weakest
        # rating's top (R_lo = R_hi = R when every rating is known)
        lo, hi = f * R_lo / BAND, min(f * R_hi * BAND, R_hi)
        src = "prior"
        basis = f"{f:g} x min({', '.join(x[1] for x in ratings)}); {rbasis}"
    # the facts that replace the assumption; a stage whose output net the brief did not find has no rail to name
    field = f"nets.{vout}.I_A" if vout else f"cells.{sid}.I_out_A"
    also = f"parts.<ref>.I_A_by_rail.{vout}" if vout else None
    ask = (f"The facts state no load for {sid} ({vout or 'output net unknown'}): assumed {typ:.3g} A "
           f"({lo:.3g}-{hi:.3g}) = {basis}. "
           f"State the real one: {field} (the {'rail' if vout else 'stage'}'s whole current, A: a value or [lo, hi])"
           + (f", or each load's {also}" if vout else "")
           + (f" (the export: parts.{conns[0]}.I_A_by_rail.{vout})" if conns and vout else "")
           + "."
           + (f" {unrated[0]}'s rating is not known: a class prior {unrated[1]:g} A ({unrated[2]:g}-{unrated[3]:g}; "
              f"{unrated[4]}), so the load is uncertain by that much; its datasheet's I_out max, or the load itself, "
              f"settles it." if unrated and not stated else "")
           + (f" Current limit not modelled: an external switch's limit is {c}'s sense voltage over the shunt; the load is "
              f"bounded by {rb}. The converter's output current ({field}), or its limit, settles it."
              if outside and not stated and not any(x[1].startswith(f"controller {c} ") for x in ratings) else ""))
    return dict(cell=sid, rail=vout, role=role, role_basis=rbasis, connectors=conns, fraction=f, R=R, R_hi=R_hi, R_basis=rb,
                D=D, topology=top,
                ratings=[dict(A=round(a, 4), lo=round(sp[0], 4), hi=round(sp[1], 4), what=w, basis=b, path=path)
                         for a, w, b, sp, path in ratings], I_out=(typ, lo, hi), source=src, unrated_controller=bool(unrated),
                basis=basis, field=field, also=also, ask=ask)
