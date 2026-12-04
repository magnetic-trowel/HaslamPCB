# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The operating load of a converter stage whose load the facts do not state.

A power stage priced at the sum of its rail's class priors ran at a few mA (a connector export at 1 % of its rating:
thermal and loss terms meaningless) or at several amperes (a processor's 1 A on each of its rails: 12 W of board
heat), and nothing kept it under its weakest part's rating (a buck put 1.8 A through an inductor rated 0.7 A because
only its controller's 3 A capped it). Without a stated load the evaluator now assumes

    I_out = f(role) x R,   R = min(ratings of the stage's current-carrying parts, as output current)

The ratings (each converted to the output current it allows, haslam.physics.converter, at the typical duty):
1. the controller's I_out max: the part table (parts.json, the datasheet library), else the switcher table
   (haslam.circuit.structures.SWITCHER_TABLE), else its class rating;
2. the inductor's current rating: an "<x> A" in its value, else estimated from its self-heating (inductor_rating);
3. its external switches' I_D max and its rectifier's I_F max (part table), the rectifier carrying I_L (1 - D);
4. the output connector's class rating (haslam.route.critical_rails.CONNECTOR_A, by name, else by drill), when the
   output leaves the board through it.
A controller with no datasheet or table rating takes its class rating (1 A buck, 0.5 A boost: the brief's class
default), so an unknown controller never leaves the inductor alone to cap the stage. A cell whose controller is no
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

from haslam.physics import converter as CV

FRACTION = {"power": 0.6, "onboard": 0.1}
# a controller's class rating (A) where no datasheet or table gives one: the brief's class default (structures._excite)
CLASS_A = {"buck": 1.0, "inverting_buck": 1.0, "boost": 0.5, "boost_led": 0.5, "inverting_buck_boost": 0.5,
           "buck_boost_4switch": 1.0}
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
RATING_TEXT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*A(?![a-zA-Z])")


def _num(text):
    m = RATING_TEXT.search(text or "")
    if m:
        v = float(m.group(1))
        if 0.05 <= v <= 100:
            return v
    return None


def inductor_rating(ref, value, bd):
    """dict(I, lo, hi, source, basis) of inductor ref's current rating (the inductor's DC current): an "<x> A" in its
    value ("board"), else the 40 K self-heating estimate from its DCR and body size ("prior"); None without either."""
    v = _num(value)
    if v:
        return dict(I=v, lo=v, hi=v, source="board", basis=f"inductor {ref} {v:g} A (its value)")
    d = (getattr(bd, "inductors", None) or {}).get(ref) if bd is not None else None
    if not d or not d.get("DCR"):
        return None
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


def stage_default(sid, st, brief, bd, intent, text, top, vi, vo, eta=None):
    """The operating load of cell sid without a stated one: dict(role, role_basis, connectors, fraction, R, ratings,
    I_out (typ, lo, hi), source, basis, ask, field), or None (not a DC-DC topology, or the model is missing).
    nets.<vout>.I_A in the facts is the stage's I_out (source intent)."""
    from .beliefs import lookup
    if top not in DCDC or bd is None:
        return None
    sub = ((brief.get("parts") or {}).get(st.get("controller")) or {}).get("subtype")
    if sub in NOT_CONVERTERS:
        return None              # the brief read a switch (a load switch into a toroid) as a cell: no stage to load
    vout = st.get("vout")
    parts = brief.get("parts") or {}
    ref = lambda u: (parts.get(u) or {}).get("ref")
    ptext = lambda u: " ".join(str((parts.get(u) or {}).get(k) or "") for k in ("value", "lib_id"))
    try:
        D = CV.duty(top, vi, vo) if vi and vo else 0.5
    except (ValueError, ZeroDivisionError):
        D = 0.5
    D = min(max(D, 0.02), 0.98)
    role, conns, rbasis = role_of(st, brief, bd, sid)
    stated = stated_rail_current(intent, vout)
    ratings = []                                     # (output A, label, detail)

    def add(I, I_out, label, detail):
        conv = f" = {I_out:.3g} A out" if abs(I_out - I) > 0.005 * I else ""
        ratings.append((I_out, f"{label}{conv}", detail))
    tab = lookup(text)
    c = ref(st.get("controller")) or "controller"
    if "I_out_max_A" in tab:
        v = tab["I_out_max_A"][0]
        add(v, v, f"controller {c} {v:g} A", f"datasheet I_out max ({str(tab['I_out_max_A'][3])[:120]})")
    else:
        from haslam.circuit.structures import SWITCHER_TABLE, _table
        pat, vals = _table(text, SWITCHER_TABLE)
        if vals and len(vals) > 1 and vals[1]:
            add(float(vals[1]), float(vals[1]), f"controller {c} {vals[1]:g} A",
                f"rated output in haslam.circuit.structures.SWITCHER_TABLE ({pat})")
        elif st.get("controller"):
            # a controller no table knows still carries the stage's current (an integrated switch): its class rating
            # stands for its own, as the cell's ledger current took it before
            v = CLASS_A.get(top, 1.0)
            add(v, v, f"controller {c} {v:g} A (class)", "no datasheet or table rating: the class rating (haslam.circuit."
                "structures._excite's default)")
    L = ref(st.get("inductor"))
    ind = inductor_rating(L, (parts.get(st.get("inductor")) or {}).get("value") or "", bd) if L else None
    if ind:
        add(ind["I"], CV.output_from_inductor(top, ind["I"], D),
            f"inductor {L} {ind['I']:.3g} A" + (" est. from DCR and size" if ind["source"] == "prior" else ""),
            ind["basis"] + (f"; est. interval {ind['lo']:.2g}-{ind['hi']:.2g} A" if ind["source"] == "prior" else ""))
    sw = st.get("switches") or {}
    for k in ("high", "low"):
        u = sw.get(k)
        if u and u != st.get("controller"):
            t = lookup(ptext(u))
            if "I_d_max_A" in t:
                v = t["I_d_max_A"][0]
                add(v, CV.output_from_inductor(top, v, D), f"switch {ref(u)} {v:g} A", "datasheet I_D max")
    u = sw.get("rectifier")
    if u and u != st.get("controller"):
        t = lookup(ptext(u))
        if "I_f_max_A" in t:
            v = t["I_f_max_A"][0]
            per = max(CV.rectifier_current(top, 1.0, D), 1e-3)
            add(v, CV.output_from_inductor(top, v / per, D), f"rectifier {ref(u)} {v:g} A",
                "datasheet I_F max; it carries I_L (1 - D)")
    if role == "power":
        by_ref = {p["ref"]: p for p in parts.values()}
        best = max(((*connector_rating(r, " ".join(str(by_ref[r].get(k) or "") for k in ("value", "lib_id")), bd), r)
                    for r in conns), key=lambda x: (x[0], x[2]))
        add(best[0], best[0], f"connector {best[2]} {best[0]:g} A", best[1])
        conns = [best[2]]
    if not ratings:
        cls = {"boost": 0.5, "boost_led": 0.5}.get(top, 1.0)
        ratings.append((cls, f"class rating {cls:g} A", "no rating found (the brief's class default)"))
    ratings.sort(key=lambda x: x[0])
    R, rb = ratings[0][0], ratings[0][1]
    if stated:
        typ, lo, hi = stated
        f = None
        src, basis = "intent", f"nets.{vout}.I_A (the facts)"
    else:
        f = FRACTION[role]
        typ = f * R
        lo, hi = typ / BAND, min(typ * BAND, R)
        src = "prior"
        basis = f"{f:g} x min({', '.join(x[1] for x in ratings)}); {rbasis}"
    ask = (f"The facts state no load for {sid} ({vout}): assumed {typ:.3g} A ({lo:.3g}-{hi:.3g}) = {basis}. "
           f"State the real one: nets.{vout}.I_A (the rail's whole current, A: a value or [lo, hi]), or each load's "
           f"parts.<ref>.I_A_by_rail.{vout}" + (f" (the export: parts.{conns[0]}.I_A_by_rail.{vout})" if conns else "")
           + ".")
    return dict(cell=sid, rail=vout, role=role, role_basis=rbasis, connectors=conns, fraction=f, R=R, R_basis=rb,
                ratings=[dict(A=round(a, 4), what=w, basis=b) for a, w, b in ratings], I_out=(typ, lo, hi), source=src,
                basis=basis, field=f"nets.{vout}.I_A", also=f"parts.<ref>.I_A_by_rail.{vout}", ask=ask)
