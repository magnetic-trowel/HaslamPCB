# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Each aggressor's parameters as sourced intervals (haslam.excite.beliefs), and the laws that derive
some from others.

Commutation cell (switch current I, bus voltage V, input voltage Vin, frequency f_sw):
- I: the intent file (a load, or the cell's current), else the rated current of the inductor or the
  controller over [0.15, 1.0] of it (a prior: the board does not say what it drives).
- f_sw: intent, part table, the comprehension's switcher table, else a prior [0.3, 3] MHz.
- t_i, the current commutation (switch to rectifier): intent or part table, else a prior by class
  (integrated converter <= 24 V: 1-10 ns; GaN: 0.5-3 ns; a discrete switch: 10-90 % of the library's MOSFETs).
- A switch outside the controller (external_fets) is its own part: R_on (main switch), R_on_sync (synchronous switch),
  each switch's C_oss and the main switch's t_i (from its gate charge and what drives its gate,
  haslam.parts.commutation) come from the facts or the record for THAT part. The controller's own record speaks for the
  switches inside it only. Equal MOSFETs side by side are one switch: their conductances and capacitances add.
- V_max, the voltage the cell's switches stand: the lowest of its external FETs' V_DS and, where the controller has a pad on
  the switch node, the controller's switch pin rating.
- t_on, the current's rise at turn-on of an external main switch; the faster edge rings the loop (haslam.excite.harm.ring_edge).
- t_ov, the time in which an external main switch carries current and voltage at once, both edges together.
- C_sw, the switch node's capacitance: the switch's C_oss from its on-resistance by a figure of merit
  R_on C_oss in [4, 15] ohm pF (low-voltage silicon), plus the rectifier's junction capacitance
  (part table, else [30, 300] pF for a small Schottky).
- t_v = C_sw V / I, the voltage edge once the current has commutated (physics): the switch node can
  move no faster than the current charging its capacitance.
- D: boost 1 - Vin eta/V, buck Vout/Vin (physics).
- The commutated current and duty by topology (haslam.physics.converter, docs/topics/physics/converter-currents.md):
  an intent's I_switch_A overrides; a stated I_A stands; else I_out_A converted through the cell's topology (a
  boost's switch carries its input current I_out V_out / (V_in eta), a 4-switch buck-boost leg that is static in
  its region carries none).
Cores and clocks keep class priors, as intervals.
"""
from __future__ import annotations

import math
import re

from haslam.parts import board as part_records
from haslam.parts import commutation
from haslam.physics import converter as CV
from haslam.physics import criteria as CR

from .beliefs import Param, intent_value, lookup

FOM_RC = (4.0, 15.0)          # ohm pF: R_on x C_oss of low-voltage silicon power switches (class range)
C_OSS = (30e-12, 1000e-12)    # F: C_oss of a switch of unknown on-resistance
C_RECT = (30e-12, 300e-12)    # F: junction capacitance of a small Schottky rectifier at a few volts
T_I = {"integrated": (1e-9, 10e-9), "discrete": commutation.DISCRETE_S, "gan": (0.5e-9, 3e-9)}
I_FRAC = (0.15, 1.0)          # operating current as a fraction of the rating, when nobody states it


def _p(L, subject, name, typ, lo, hi, unit, source, basis):
    return L.add(Param(subject, name, typ, lo, hi, unit, source, basis))


def _mag(v):
    """(typ, lo, hi) of a voltage's magnitude: a negative rail's interval [-12.6, -11.4] is [11.4, 12.6]."""
    a, b = sorted((abs(v[1]), abs(v[2])))
    return abs(v[0]), a, b


GATE_PIN = re.compile(r"^G(ATE)?\d*$", re.I)
DRIVERS = ("gate_driver", "controller")


def _power_nets(st, bd):
    """The nets a cell's switches have their drains and sources on, and the grounds."""
    return {st.get(k) for k in ("sw", "rail", "vin", "vout", "gnd")} | set(getattr(bd, "grounds", None) or ())


def _nets_of(bd, ref, power=()):
    """({gate nets}, {other nets}) of a transistor: the gate by its pin's or pad's name, else (a footprint without pin names) the one
    net that is none of `power`."""
    fn, gate, rest = getattr(bd, "pin_fn", None) or {}, set(), set()
    for t, net in (getattr(bd, "net_of", None) or {}).items():
        if t.rsplit(".", 1)[0] == ref:
            (gate if GATE_PIN.match((fn.get(t) or t.rsplit(".", 1)[1]).strip()) else rest).add(net)
    if not gate and len(rest - set(power)) == 1 and len(rest) > 2:
        gate = rest - set(power)
    return gate, rest - gate


def external_fets(st, brief, bd=None):
    """{"main"|"sync": (ref, text, refs)} of a cell's switches that are transistors outside its controller. The main switch
    commutates (a boost's low side, else the high side); the other is the synchronous rectifier. refs: the switch and, with
    the circuit bd, the transistors of the same part number side by side with it (the same nets on drain and source)."""
    sw, parts = st.get("switches") or {}, brief.get("parts") or {}
    out = {}
    for role, side in (("main", "low"), ("sync", "high")) if st.get("class") == "boost" else (("main", "high"), ("sync", "low")):
        u = sw.get(side)
        p = parts.get(u) or {}
        if u and u != st.get("controller") and p.get("kind") == "transistor":
            text, power = _text(p), _power_nets(st, bd)
            rest = _nets_of(bd, p["ref"], power)[1]
            twins = [q["ref"] for q in parts.values() if q.get("kind") == "transistor" and q["ref"] != p["ref"] and _text(q) == text
                     and not q.get("dnp") and len(rest) > 1 and _nets_of(bd, q["ref"], power)[1] == rest]
            out[role] = (p["ref"], text, (p["ref"], *sorted(twins)))
    return out


def _text(p):
    return " ".join(str(p.get(k) or "") for k in ("value", "lib_id"))


# an IC's pads that drive no gate, by name: supplies, grounds, inputs, sense and feedback pins, the switch node, bootstrap
NO_OUTPUT = re.compile(r"^(V(?!G)|[APDS]?GND|.*GND|COM|FB|FEEDBACK|CS|IS|.*S(EN|N)S|IN|[HL]I(N|$)|EN|SW|HS|PH|LX|N/?C$|SD|SHDN|PG|POK|BO?O?ST|"
                       r"BS$|HB|RT|SS|BP|ILIM|[APD]VIN|[APD]?VCC|DIS|UVLO|SYNC|MODE|THERMAL|EXPOSED|EP$)", re.I)
SUPPLY_PIN = re.compile(r"^([PD]?V(CC|DD)|VDRV|GVDD|PVCC)\w*$", re.I)
ONE_WAY = (re.compile(r"^(OUTH|HOH|LOH|P_OUT|OUT_SRC)$", re.I), re.compile(r"^(OUTL|HOL|LOL|N_OUT|OUT_SNK)$", re.I))      # split outputs: sources, sinks


def _anode(bd, e):
    """The net of a diode element's anode, or None when its pads do not say: by their names (A, K), else pad 1 is the cathode and
    pad 2 the anode (the IPC-7351 and KiCad numbering)."""
    pa, pb = getattr(e, "pa", None), getattr(e, "pb", None)
    if not pa or not pb:
        return e.a
    fn, end = getattr(bd, "pin_fn", None) or {}, {}
    for net, t in ((e.a, pa), (e.b, pb)):
        name, number = (fn.get(t) or "").strip().upper(), t.rsplit(".", 1)[1].upper()
        end[net] = "A" if name[:1] == "A" or number == "A" else "K" if name[:1] in ("K", "C") or number in ("K", "C") else None
    if set(end.values()) == {None} and {pa.rsplit(".", 1)[1], pb.rsplit(".", 1)[1]} == {"1", "2"}:
        end = {e.a: "K" if pa.endswith(".1") else "A", e.b: "K" if pb.endswith(".1") else "A"}
    known = {v: k for k, v in end.items() if v}
    return known.get("A") or next((n for n in (e.a, e.b) if "K" in known and n != known["K"]), None)


def _gate_paths(bd, gate, power):
    """[(net, ohm, conducts towards the gate, conducts away from it)] of the ways from a gate's net through at most two resistors or
    diodes. No way leads over a power net, a ground or the transistor's own drain and source (`power`): a resistor there pulls the gate
    down, it does not drive it. A diode counts as 0 ohm; one whose direction is not known is no way."""
    out, front = [(gate, 0.0, True, True)], [(gate, 0.0, True, True, frozenset())]
    elems = [e for e in getattr(getattr(bd, "circuit", None), "elems", None) or [] if e.kind in ("R", "D", "D_on")]
    for _ in range(2):
        ahead = []
        for net, r, to, fro, used in front:
            for k, e in enumerate(elems):
                if k in used or net not in (e.a, e.b):
                    continue
                far = e.b if e.a == net else e.a
                if far in power or far == gate:
                    continue
                if e.kind == "R":
                    way = (far, r + float(e.z(1.0).real), to, fro)
                else:
                    a = _anode(bd, e)
                    way = (far, r, to and a == far, fro and a == net)
                if way[2] or way[3]:
                    ahead.append((*way, used | {k}))
        out += [w[:4] for w in ahead]
        front = ahead
    return out


def _drive(bd, brief, st, ref, channel="N"):
    """(text of the IC that drives transistor ref's gate, (ohm at turn-on, ohm at turn-off) between them, its supply's volts on the board
    or None) as the circuit has them, or (None, None, None). A driver is an IC with an output pad (or one whose name says nothing) on the gate's
    net or behind resistors and diodes; ways side by side share the current, each in the direction its diode allows."""
    parts = {p["ref"]: p for p in (brief.get("parts") or {}).values()}
    net_of, fn, ptype = (getattr(bd, k, None) or {} for k in ("net_of", "pin_fn", "pin_type"))
    gates, rest = _nets_of(bd, ref, _power_nets(st, bd))
    found = {}
    for gate in sorted(gates):
        for net, r, to, fro in _gate_paths(bd, gate, _power_nets(st, bd) | rest):
            for t in (getattr(bd, "pads_of", None) or {}).get(net, ()):
                u, number = t.rsplit(".", 1)
                if (parts.get(u) or {}).get("kind") not in ("ic", "module"):
                    continue
                rec = part_records.record(_text(parts[u]), DRIVERS)
                name = (fn.get(t) or ((rec or {}).get("package") or {}).get("pins", {}).get(number) or "").strip()
                if NO_OUTPUT.match(name) or ptype.get(t, "") in ("input", "power_in"):
                    continue
                known = part_records.record(_text(parts[u]), DRIVERS, commutation.outputs) is not None
                found.setdefault(u, dict(known=known, ways=[]))["ways"].append((name, r, to, fro))
    if not found:
        return None, None, None
    if channel == "P":
        toward = (3, 2)          # a P-channel's gate is pulled down to turn it on
    else:
        toward = (2, 3)
    ohms = {}
    for u, d in found.items():
        ways = d["ways"]
        split = all(any(p.match(w[0]) for w in ways) for p in ONE_WAY)

        def side(k):
            rs = [w[1] for w in ways if w[k] and not (split and ONE_WAY[3 - k].match(w[0]))]
            return None if not rs else 0.0 if min(rs) <= 0 else 1 / sum(1 / x for x in rs)
        on, off = (side(k) for k in toward)
        ohms[u] = (off if on is None else on, on if off is None else off)
    u = min(found, key=lambda x: (not found[x]["known"], sum(ohms[x]), x))
    nets = brief.get("nets") or {}
    rails = [(abs(float(d["volts"])), SUPPLY_PIN.match((fn.get(t) or "").strip()) and ptype.get(t) != "power_out")
             for t, net in net_of.items() if t.rsplit(".", 1)[0] == u
             for d in [nets.get(net) or {}] if d.get("volts") and not d.get("volts_assumed")]
    # its supply: the rail on its supply pin, else the highest rail it touches, which its output cannot pass. A converter's controller or
    # a charger makes its gate supply itself: its V_CC pin is an output, whatever its net is called
    volts = [v for v, named in rails if named] or [v for v, _ in rails]
    if str(parts[u].get("subtype") or "").startswith(("regulator", "charger", "pmic")):
        volts = []
    return _text(parts[u]), ohms[u], max(volts, default=None)


def _fet_ron(L, sid, name, text, refs, intent):
    """The on-resistance of a switch (one transistor, or equal ones side by side) as a ledger parameter: each one's from the
    facts' parts.<ref>.R_on_ohm, else its own record's; None when neither gives one (haslam.excite.heat then takes the class
    prior)."""
    tab, rows = lookup(text), []
    for ref in refs:
        iv = intent_value(intent, "parts", ref, "R_on_ohm")
        if iv:
            rows.append((*iv, "intent", f"facts parts.{ref}.R_on_ohm"))
        elif "r_on_ohm" in tab:
            rows.append((*tab["r_on_ohm"][:3], "part_table", f"{ref}: {tab['r_on_ohm'][3]}"))
        else:
            return None
    t, lo, hi = (1 / sum(1 / r[k] for r in rows) for k in range(3)) if len(rows) > 1 else rows[0][:3]
    basis = "; ".join(dict.fromkeys(r[4] for r in rows))
    return _p(L, sid, name, t, lo, hi, "ohm", rows[0][3] if len({r[3] for r in rows}) == 1 else "part_table",
              basis if len(rows) == 1 else f"{' and '.join(refs)} side by side share the current: {basis}")


def _coss(tab, ron, ref, n=1):
    """(typ, lo, hi, known, basis) of one external switch's C_oss: its record's, else by the figure of merit from its
    on-resistance, else the class range. n: equal transistors side by side (ron is their common one)."""
    many = f"{n} x " if n > 1 else ""
    if "c_sw_F" in tab:
        t, lo, hi, src = tab["c_sw_F"]
        return n * t, n * lo, n * hi, True, f"{ref} C_oss {many}{t * 1e12:.0f} pF ({src})"
    if ron:
        lo, hi = FOM_RC[0] / ron * 1e-12, FOM_RC[1] / ron * 1e-12
        return math.sqrt(lo * hi), lo, hi, False, (f"{ref} C_oss {lo * 1e12:.0f}-{hi * 1e12:.0f} pF from its R_on "
                                                   f"{ron * 1e3:g} mOhm by R_on C_oss in {FOM_RC[0]:g}-{FOM_RC[1]:g} ohm pF")
    lo, hi = C_OSS
    return n * math.sqrt(lo * hi), n * lo, n * hi, False, f"{ref} C_oss {many}{lo * 1e12:.0f}-{hi * 1e12:.0f} pF (no record of it)"


def bus_known(P):
    """Whether a cell's bus voltage is stated or read from the board: False when it is assumed. P: its ledger parameters."""
    return "V" not in P or P["V"].source != "prior"


def assumed_bus_questions(P, brief, bd, harms=(), limits=()):
    """{(cell, "V_V"): fields} of each converter with external switches whose bus voltage is assumed (haslam.excite.evaluate adds them to
    `questions`, first): how far the switches are from their rating follows from the bus alone, before any layout.
    harms, limits: the evaluation's, for what the bus voltage changes in the total (`swing`: the overshoot's price from one end of the
    range to the other at the typical ring; None where an end allows no overshoot) and what this layout allows."""
    out = {}
    for st in brief.get("structures") or []:
        sid, src = st.get("id"), f"cell:{st.get('id')}"
        if st.get("kind") != "commutation_cell" or src not in P or bus_known(P[src]):
            continue
        fets = external_fets(st, brief, bd)
        if not fets:
            continue
        V, top, net = P[src]["V"], P[src].get("V_max"), st.get("rail") or st.get("vout")
        field = f"nets.{net}.V_V" if net else f"cells.{sid}.V_V"
        ask = f"What is the voltage of {net or 'the bus of ' + sid}? Assumed {V.typ:.3g} V ({V.lo:.3g}-{V.hi:.3g})."
        if top:
            ok = [CR.overshoot_limits(v, top.lo)[0] for v in (V.typ, V.hi)]
            ask += (f" It decides what overshoot the {top.lo:g} V rating of {' and '.join(f[0] for f in fets.values())} allows: {ok[0]:.3g} V at "
                    f"{V.typ:.3g} V, " + (f"{ok[1]:.2g} V at {V.hi:.3g} V." if V.hi < CR.OVERSHOOT_DERATE * top.lo else
                                          f"none from {CR.OVERSHOOT_DERATE * top.lo:.3g} V."))
        more, at = {}, next((x for x in limits if x["source"] == src), None)
        if at:
            ask += f" This layout holds its limit up to {at['V_typ']:.3g} V."
        ring = next((h.get("volts") for h in harms if h["source"] == src and h["kind"] == "overshoot"), None)
        if top and ring is not None:
            from .harm import phi
            end = [phi(ring / CR.overshoot_limits(v, top.lo)[0]) for v in (V.lo, V.hi)]
            more["swing"] = None if V.hi >= CR.OVERSHOOT_DERATE * top.lo else round(abs(end[1] - end[0]), 4)
        out[(sid, "V_V")] = dict(kind="assumed_bus", cell=sid, rail=net, assumed_V=round(V.typ, 4), band_V=[round(V.lo, 4), round(V.hi, 4)],
                                 basis=V.basis, field=field, priority="high", ask=ask + f" State {field}.", **more)
    return out


def _edges(bd, brief, st, main, ctrl_text, amps):
    """(haslam.parts.commutation.Edges, whether they rest on known parts, basis) of a cell's external main switch."""
    ref, text, refs = main
    fet = part_records.record(text, ("mosfet",))
    driver, ohm, volts = _drive(bd, brief, st, ref, (fet or {}).get("polarity", "N"))
    if ohm and len(refs) > 1 and len({frozenset(_nets_of(bd, q, _power_nets(st, bd))[0]) for q in refs}) > 1:
        ohm = tuple(r / len(refs) for r in ohm)         # each has a gate resistor of its own
    rec = part_records.record(driver or ctrl_text, DRIVERS, commutation.outputs)
    own = rec and rec["class"] == "controller" and commutation.outputs(rec)
    if own and own["source"].volts:
        volts = None            # a controller makes its gate supply itself: its record's, not what a net name says
    t = commutation.commutate(fet, rec, amps, ohm, len(refs), volts)
    return t, t.known and driver is not None, f"{ref}: {t.basis}" + (
        "" if driver else "; nothing that drives its gate was found in the circuit, so no gate resistor is counted")


SUPPLIED = re.compile(r"^([APG]?V(IN|CC|DD|BAT|M)|V?IN\d?( ?\(|$)|VI$|SUPPLY|INPUT|V\+)", re.I)
VIN_PIN = re.compile(r"^([AP]?VIN|V?IN\d?\b|VI$|SUPPLY|INPUT|V\+)", re.I)


def supply_pin(name, names, cls):
    """Whether the pin called `name` takes the voltage whose range the record gives (vin_V; a gate driver's supply_V). names: all the
    part's pins. A charger's VBAT is its output. Where a converter has an input pin, its VCC or VDD is its own regulator's output or a bias.
    A gate driver's IN is a signal; of two supplies the range is the output side's (VCC2, VDDA), and VCC's beside a logic VDD."""
    name, *names = (re.sub(r"^exposed pad *= *", "", n, flags=re.I) for n in (name, *names))
    if not SUPPLIED.match(name):
        return False
    low = re.match(r"^[APG]?V(CC|DD)", name, re.I)
    if cls == "gate_driver":
        side = re.compile(r"^V(CC|DD)(A|B|2)$", re.I)
        if not low or re.match(r"^V(CC|DD)(I|1)$", name, re.I):
            return False
        if any(side.match(n) for n in names):
            return bool(side.match(name))
        return not (re.match(r"^VDD$", name, re.I) and any(re.match(r"^VCC$", n, re.I) for n in names))
    if cls == "charger" and re.match(r"^VBAT", name, re.I):
        return False
    return not (low and any(VIN_PIN.match(n) for n in names))


def _bus_range(v, lo, hi, net, brief, bd, rated):
    """(typ, lo, hi, basis) of an assumed bus with what the board says of it beyond the assumption's own bounds (names, connectors and
    capacitor ratings: haslam.circuit.resolve): the input range of every recorded part with its supply pin there, and, as an upper
    limit only, the switches' rating. The rating says what the bus is not, never what it is: a range that rested on it would leave each switch the
    same headroom, whatever its rating. The bus as a share of the rating is not measured well enough to narrow the range either: of the
    corpus's 1,783 boards that name a recorded MOSFET (2026-12), 52 have a half bridge, buck or boost of them (103), and 9 (12 converters,
    9 authors) also state its bus, at 0.1 to 0.6 of the rating (median 0.17)."""
    parts, why = {p["ref"]: p for p in (brief.get("parts") or {}).values()}, []
    for t in sorted((getattr(bd, "pads_of", None) or {}).get(net, ())):
        ref, number = t.rsplit(".", 1)
        if (parts.get(ref) or {}).get("kind") not in ("ic", "module"):
            continue
        for kinds, key in ((("controller", "charger", "regulator", "load_switch", "reference"), "vin_V"), (("gate_driver",), "supply_V")):
            rec = part_records.record(_text(parts[ref]), kinds, lambda r: [r["params"].get(q, {}).get(k) for q in (key, "pvin_V") for k in ("min", "max")])     # noqa: B023
            # one name per pad, the board's where it has one: two names of one pin (VCC, VDD) are no two supplies
            names = {**(((rec or {}).get("package") or {}).get("pins") or {}),
                     **{k.rsplit(".", 1)[1]: v for k, v in (getattr(bd, "pin_fn", None) or {}).items() if v and k.rsplit(".", 1)[0] == ref}}
            names = {k: str(v).strip() for k, v in names.items()}
            name = names.get(number, "")
            if not rec or key not in rec["params"] or not supply_pin(name, names.values(), rec["class"]):
                continue
            # the switches' own input can have a range of its own beside the controller's
            p = rec["params"].get("pvin_V" if re.match(r"^PVIN", name, re.I) else key) or rec["params"][key]
            a, b = max(lo, p.get("min", lo)), min(hi, p.get("max", hi))
            if a <= b and (a, b) != (lo, hi):
                lo, hi = a, b
                why.append(f"{ref} ({rec['mpn']}) runs from {p.get('min', 0):g} to {p.get('max', math.inf):g} V")
    if rated and rated[1] < hi:
        hi = rated[1]
        why.append(f"at most the switches' rating {hi:g} V")
        lo = min(lo, hi)
    return min(max(v, lo), hi), lo, hi, "".join("; " + w for w in dict.fromkeys(why))


def cell(L, s, brief, bd, intent, text, rect_text="", vin_net=None, fets=None):
    """Add the parameters of commutation-cell source s to ledger L; returns {name: Param}. text: the controller's;
    fets: the switches outside it (external_fets)."""
    fets = fets or {}
    sid = s.meta["cell"]
    st = next((x for x in brief.get("structures") or [] if x.get("id") == sid), {})
    ex = st.get("excite") or {}
    tab = lookup(text)
    out = {}
    fi = cell_facts(intent, sid, (brief.get("parts") or {}).get(st.get("controller"), {}).get("ref"))
    cls = s.meta.get("cls") or ""
    # bus and input voltages: the rails' own beliefs (net names, regulators, dividers)
    nets = brief.get("nets") or {}

    def volts(net):
        d = nets.get(net) or {}
        vb = d.get("volts_belief") or {}
        iv = vb.get("interval")
        if d.get("volts") is None or d.get("volts_assumed"):
            return None          # an assumed rail (haslam.circuit.resolve) is no reading of the board
        lo, hi = (iv or [d["volts"], d["volts"]])
        return float(d["volts"]), float(lo), float(hi)
    vb = volts(s.meta.get("bus"))
    va_ = (nets.get(s.meta.get("bus")) or {}).get("volts_assumed")
    iv = intent_value(intent, "cells", sid, "V_V")
    # an inverting buck-boost's switch swings V_in + |V_out|; an inverting buck's (its flying capacitor) V_in
    vneg = volts(st.get("vout")) if cls == "inverting" and st.get("vout") and st.get("topology") != "inverting_buck" \
        else None
    # the cell's stated operating point names its switched voltage too: a buck's or half bridge's V_in_V, a boost's
    # V_out_V (its bus: haslam.intent.facts._cell_bus_volts), an inverting buck-boost's V_in_V + |V_out_V|. Stated, it
    # is what the cell is judged at; it was used for the current only, and the voltage read from the board (or a
    # prior) beside it
    vi_s, vo_s = intent_value(fi, "cells", sid, "V_in_V"), intent_value(fi, "cells", sid, "V_out_V")
    if cls == "inverting" and st.get("topology") != "inverting_buck":
        ov = tuple(abs(a_) + abs(b_) for a_, b_ in zip(vi_s, vo_s)) if vi_s and vo_s else None
        ok = "V_in_V + |V_out_V|"
    elif cls == "boost":
        ov, ok = vo_s, "V_out_V"
    else:
        ov, ok = vi_s, "V_in_V"
    if iv:
        out["V"] = _p(L, sid, "V_V", *iv, "V", "intent", "the intent file")
    elif ov:
        out["V"] = _p(L, sid, "V_V", *(abs(x) for x in ov), "V", "intent", f"the intent file's operating point ({ok})")
    elif vb and vneg:
        # an inverting buck-boost's switch swings from its input to its negative output: V_in + |V_out|
        vi_m, vo_m = _mag(vb), _mag(vneg)
        out["V"] = _p(L, sid, "V_V", vi_m[0] + vo_m[0], vi_m[1] + vo_m[1], vi_m[2] + vo_m[2], "V", "board",
                      f"V_in + |V_out|: rails {s.meta.get('bus')} and {st.get('vout')}")
    elif vb:
        out["V"] = _p(L, sid, "V_V", *vb, "V", "board", f"rail {s.meta.get('bus')}: its name, regulator or divider")
    elif va_ and vneg is None:
        # the brief's assumption for the bus (haslam.circuit.resolve: its parts' bounds, the converter's input prior)
        v, (lo, hi) = abs(float(nets[s.meta.get("bus")]["volts"])), va_["interval"]
        why = f"bus voltage unknown: {va_['basis']}"
        if fets:
            v, lo, hi, more = _bus_range(v, lo, hi, s.meta.get("bus"), brief, bd, rating(intent, sid, st, brief, bd, tab, fets))
            why += more + f"; state {va_['fact']}"
        out["V"] = _p(L, sid, "V_V", v, lo, hi, "V", "prior", why)
    else:
        # no rail voltage: the class prior, capped at V_abs / RATING_MARGIN when the switch's rating is known (the
        # facts' or the part table's), the rule haslam.physics.priors.cell_v_in applies for the placer: a part is not
        # run above its rating and E5 rates parts one step above 1.25 x their bus. Uncapped, a 20-25.5 V part had a
        # 48 V corner, past its own rating, where the overshoot headroom 0.85 V_abs - V was negative (u ~ 1e3,
        # docs/research/physics/component-priors.md#overshoot)
        va = rating(intent, sid, st, brief, bd, tab, fets)
        cap = va[1] / CR.RATING_MARGIN if va else None
        from haslam.circuit.resolve import V_IN_RANGE, V_IN_TYP
        if fets:
            *v, more = _bus_range(V_IN_TYP, *V_IN_RANGE, s.meta.get("bus"), brief, bd, va)
            out["V"] = _p(L, sid, "V_V", *v, "V", "prior", f"bus voltage unknown{more}; state nets.{s.meta.get('bus')}.V_V")
        elif cap and cap < V_IN_RANGE[1]:
            out["V"] = _p(L, sid, "V_V", min(V_IN_TYP, cap), min(V_IN_RANGE[0], cap), cap, "V", "prior",
                          f"bus voltage unknown; class prior capped at V_abs / {CR.RATING_MARGIN:g} = {cap:.3g} V "
                          f"(switch rating {va[1]:g} V)")
        else:
            out["V"] = _p(L, sid, "V_V", V_IN_TYP, *V_IN_RANGE, "V", "prior", "bus voltage unknown")
    vin_net = st.get("vin") if cls == "boost" and st.get("vin") else vin_net
    vi = volts(vin_net) if vin_net else None
    icell = ((intent or {}).get("cells") or {}).get(sid) or {}
    # the converter's own input and output voltages: the intent's, else its rails' (a buck's bus is its input, a
    # boost's its output); a 4-switch leg's other rail is its sibling leg's bus
    vo_b = volts(st.get("vout")) if st.get("vout") else None
    if st.get("topology") == "buck_boost_4switch":
        sib = next((x for x in brief.get("structures") or [] if x.get("topology") == "buck_boost_4switch"
                    and x.get("id") != sid and x.get("controller") == st.get("controller")), {})
        sv = volts(sib.get("rail")) if sib.get("rail") else None
        vi_c, vo_c = ((vb[0] if vb else None), (sv[0] if sv else None)) if cls == "buck" else \
            ((sv[0] if sv else None), (vb[0] if vb else None))
    elif cls == "boost":
        vi_c, vo_c = (vi[0] if vi else None), (vb[0] if vb else None)
    else:
        vi_c, vo_c = (vb[0] if vb else None), (vo_b[0] if vo_b else None)
    top, leg = CV.topology_of(cls, st, vo_c, vi_c)
    eta_n = intent_value(intent, "nets", st.get("vout") or (st.get("rail") if cls == "boost" else None) or "", "eta")
    cc = CV.from_intent(icell, top, leg, vi_c, vo_c, eta_n) if top else None
    e_ = intent_value(intent, "cells", sid, "eta") or eta_n
    if e_:
        s.meta["eta"] = e_[0]                # its stated efficiency (typical), for its input current (haslam.excite.dc)
    # f_sw
    iv = intent_value(fi, "cells", sid, "f_sw_Hz")
    if iv:
        out["f_sw"] = _p(L, sid, "f_sw_Hz", *iv, "Hz", "intent", "the intent file")
    elif "f_sw_Hz" in tab:
        t, lo, hi, src = tab["f_sw_Hz"]
        out["f_sw"] = _p(L, sid, "f_sw_Hz", t, lo, hi, "Hz", "part_table", src)
    elif ex.get("f_sw_Hz"):
        f = float(ex["f_sw_Hz"])
        a = (ex.get("assumed") or {}).get("f_sw_Hz")
        if a:            # the brief's assumption (haslam.circuit.resolve): its interval, source and basis
            out["f_sw"] = _p(L, sid, "f_sw_Hz", f, *a["interval"], "Hz", a["source"], a["basis"])
        else:
            out["f_sw"] = _p(L, sid, "f_sw_Hz", f, f, f, "Hz", "part_table", "haslam.circuit switcher table")
    else:
        raise KeyError(f"{sid}: no f_sw_Hz in the brief (haslam.circuit.resolve guarantees it)")
    # operating current
    iv = intent_value(intent, "cells", sid, "I_A") or intent_value(intent, "cells", sid, "I_switch_A")
    if cc is not None:
        out["I"] = _p(L, sid, "I_A", *cc.I, "A", cc.source, cc.basis)
    elif iv:
        out["I"] = _p(L, sid, "I_A", *iv, "A", "intent", "the intent file")
    elif top == "buck_boost_4switch" and vi_c and vo_c and CV.operating(top, vi_c, vo_c, 1.0, leg=leg).I_sw == 0:
        mode = CV.region_4switch(vi_c, vo_c)
        out["I"] = _p(L, sid, "I_A", 0.0, 0.0, 0.0, "A", "physics",
                      f"4-switch buck-boost in its {mode} region (V_in {vi_c:g} V, V_out {vo_c:g} V): the {leg} leg is "
                      f"static, no commutated current ({CV.SOURCES[top]})")
    elif intent_value(intent, "cells", sid, "I_out_A"):
        iv = intent_value(intent, "cells", sid, "I_out_A")
        out["I"] = _p(L, sid, "I_A", *iv, "A", "intent", "I_out_A as the commutated current (not a DC-DC topology)")
    elif (dflt := _default_load(sid, st, brief, bd, intent, text, top, leg, vi_c, vo_c, eta_n)) is not None:
        # no stated load: the stage's realistic load, f(role) x its weakest part's rating (haslam.excite.loads),
        # through its topology; the DC band draws the same load from its rail (haslam.excite.dc)
        d, ci = dflt
        s.meta["default_load"] = d
        what = "stated rail current" if d["source"] == "intent" else "assumed load (no load stated)"
        out["I"] = _p(L, sid, "I_A", *ci.I, "A", d["source"], f"{what}: I_out {d['I_out'][0]:.3g} A = {d['basis']}; {ci.basis}")
    else:
        from haslam.circuit.resolve import I_SHARE, need
        rated = float(need(ex, "I", sid)) / I_SHARE[0]
        basis = "; ".join(b for b in ex.get("basis") or [] if b.startswith("I ="))
        out["I"] = _p(L, sid, "I_A", 0.6 * rated, I_FRAC[0] * rated, I_FRAC[1] * rated, "A", "prior",
                      f"operating current unknown: {I_FRAC[0]:g}-{I_FRAC[1]:g} x the {rated:.3g} A rating ({basis})")
    # current commutation time
    iv = intent_value(fi, "cells", sid, "t_i_s")
    stext = fets["main"][1] if "main" in fets else text
    gan = "GaN" in stext or "EPC" in stext
    klass = "gan" if gan else ("discrete" if "main" in fets or cls in ("half_bridge", "motor_driver") and "integrated" not in text else "integrated")
    said = intent_value(intent, "cells", sid, "t_i_s") is None and "main" in fets and \
        intent_value(intent, "parts", fets["main"][0], "t_i_s")
    edges = _edges(bd, brief, st, fets["main"], text, max(abs(out["I"].typ), 1e-3)) if "main" in fets and not gan else None
    if said:
        out["t_i"] = _p(L, sid, "t_i_s", *said, "s", "intent", f"facts parts.{fets['main'][0]}.t_i_s")
    elif iv:
        out["t_i"] = _p(L, sid, "t_i_s", *iv, "s", "intent", "the intent file")
    elif "main" in fets and not gan:
        t, known, why = edges
        out["t_i"] = _p(L, sid, "t_i_s", *t.off, "s", "physics" if known else "prior", "at turn-off, " + why
                        + ("" if known else f"; state parts.{fets['main'][0]}.t_i_s"))
    elif "t_i_s" in tab and "main" not in fets:
        t, lo, hi, src = tab["t_i_s"]
        out["t_i"] = _p(L, sid, "t_i_s", t, lo, hi, "s", "part_table", src)
    else:
        lo, hi = T_I[klass]
        out["t_i"] = _p(L, sid, "t_i_s", math.sqrt(lo * hi), lo, hi, "s", "prior",
                        f"current commutation time of a {klass} switch (" + (
                            f"the library's MOSFETs, {100 * commutation.SHARE[0]:.0f}-{100 * commutation.SHARE[1]:.0f} %" if klass == "discrete"
                            else "class range") + "); no datasheet value")
    if edges:
        # the time the main switch carries current and voltage at once, for its switching loss (haslam.excite.heat.switching_loss)
        t, known, why = edges
        if out["t_i"].source != "intent":
            out["t_on"] = _p(L, sid, "t_on_s", *t.on, "s", "physics" if known else "prior", "the current's rise at turn-on, " + why)
        v = t.overlap if out["t_i"].source != "intent" else \
            [2 * a + b for a, b in zip((out["t_i"].typ, out["t_i"].lo, out["t_i"].hi), t.voltage)]
        out["t_ov"] = _p(L, sid, "t_overlap_s", *v, "s", "physics" if known else "prior",
                         ("both current edges as stated, and the voltage's: " if out["t_i"].source == "intent" else "both edges' current and voltage times: ") + why)
    # switch-node capacitance: C_oss from R_on by figure of merit, plus the rectifier's junction
    own = {} if "main" in fets else tab         # the controller's record speaks for a main switch inside it
    ron = {role: _fet_ron(L, sid, n, *fets[role][1:], intent) for role, n in (("main", "R_on_ohm"), ("sync", "R_on_sync_ohm"))
           if role in fets}
    if fets:
        rows = [_coss(lookup(fets[k][1]), ron[k] and ron[k].typ, " and ".join(fets[k][2]), len(fets[k][2])) for k in ron]
        if "main" not in fets:
            # the main switch inside the controller, the synchronous one outside
            rows.insert(0, _coss(tab, tab["r_on_ohm"][0] if "r_on_ohm" in tab else None, "the controller's switch"))
        rt = lookup(rect_text)
        if rect_text or "sync" not in fets:
            cj = rt.get("cj_F") or (math.sqrt(C_RECT[0] * C_RECT[1]), *C_RECT, "small Schottky class range")
            rows.append((*cj[:3], "cj_F" in rt, f"rectifier C_j {cj[1] * 1e12:.0f}-{cj[2] * 1e12:.0f} pF ({cj[3]})"))
        out["C_sw"] = _p(L, sid, "C_sw_F", *(sum(r[k] for r in rows) for k in range(3)), "F",
                         "part_table" if all(r[3] for r in rows) else "prior", "; ".join(r[4] for r in rows))
    elif "c_sw_F" in tab:
        t, lo, hi, src = tab["c_sw_F"]
        out["C_sw"] = _p(L, sid, "C_sw_F", t, lo, hi, "F", "part_table", src)
    else:
        rt = lookup(rect_text)
        if "r_on_ohm" in tab:
            r = tab["r_on_ohm"][0]
            co = (FOM_RC[0] / r * 1e-12, FOM_RC[1] / r * 1e-12)
            cbasis = f"C_oss {co[0]*1e12:.0f}-{co[1]*1e12:.0f} pF from R_on {r*1e3:g} mOhm ({tab['r_on_ohm'][3]}) by R_on C_oss in {FOM_RC[0]:g}-{FOM_RC[1]:g} ohm pF"
        else:
            co = C_OSS
            cbasis = "C_oss 30-1000 pF (no on-resistance known)"
        cd = (rt["cj_F"][1], rt["cj_F"][2]) if "cj_F" in rt else C_RECT
        dbasis = (f"rectifier C_j {cd[0]*1e12:.0f}-{cd[1]*1e12:.0f} pF" +
                  (f" ({rt['cj_F'][3]})" if "cj_F" in rt else " (small Schottky class range)"))
        lo, hi = co[0] + cd[0], co[1] + cd[1]
        # derived by physics only where both halves rest on data (R_on from the part table, the rectifier's C_j);
        # a class range in either is a prior, and the ledger then asks for it (it sets the C V^2 f switching loss,
        # often the controller's largest term: 40 mW typical, 190 mW at its top, at 12 V and 1 MHz)
        src = "physics" if "r_on_ohm" in tab and "cj_F" in rt else "prior"
        out["C_sw"] = _p(L, sid, "C_sw_F", math.sqrt(lo * hi), lo, hi, "F", src, f"{cbasis}; {dbasis}")
    for role, n in (("main", "R_on"), ("sync", "R_on_sync")):
        if ron.get(role) is not None:
            out[n] = ron[role]
    if "r_on_ohm" in own:
        t, lo, hi, src = own["r_on_ohm"]
        out["R_on"] = _p(L, sid, "R_on_ohm", t, lo, hi, "ohm", "part_table", src)
    # voltage edge: the switch node cannot move faster than I charges C_sw
    V, I, C = out["V"], out["I"], out["C_sw"]
    i_ = lambda x: max(x, 1e-9)             # a static leg (no commutated current) has no edge to speak of
    # the node swings |V|: a -12 V bus's edge takes as long as a +12 V one's (signed, t_v was negative and its
    # interval reversed)
    va = sorted((abs(V.lo), abs(V.hi)))
    tv = (C.lo * va[0] / i_(I.hi), C.typ * abs(V.typ) / i_(I.typ), C.hi * va[1] / i_(I.lo))
    out["t_v"] = _p(L, sid, "t_v_s", tv[1], tv[0], tv[2], "s", "physics",
                    "t_v = C_sw V / I: the switch node charged by the commutated current")
    # duty
    if cc is not None and cc.D is not None:
        out["D"] = _p(L, sid, "D", *cc.D, "", "physics", f"{cc.op.mode} D at the intent's operating point "
                      f"({CV.SOURCES.get(top, '')}; eta {cc.eta[1]:g}-{cc.eta[2]:g})")
    elif vi and cls == "boost":
        # in the rails' magnitudes: a -5 V -> -12 V boost is the mirror image of a 5 V -> 12 V one; a bus range
        # reaching 0 V (a source that can go dark) bounds D by its clip, not by a division by zero
        e, vi, Vm = CV.ETA, _mag(vi), _mag((V.typ, V.lo, V.hi))
        D = (max(0.05, 1 - vi[2] * e[2] / Vm[1]) if Vm[1] > 0 else 0.05, 1 - vi[0] * e[1] / Vm[0], min(0.95, 1 - vi[1] * e[0] / Vm[2]))
        clip = " (clipped: Vin >= Vout as the rails read, their voltages are suspect)" if vi[0] >= Vm[0] else ""
        out["D"] = _p(L, sid, "D", D[1], min(D), max(D), "", "physics",
                      f"boost D = 1 - Vin eta/V with Vin from {vin_net}, eta {e[0]:g}-{e[2]:g} typical (TI SLVA372){clip}")
    elif cls in ("buck", "inverting") and volts(st.get("vout")) and top == "inverting_buck_boost" and vb:
        # its rails have opposite signs (CV.topology_of): D = |Vout| / (|Vin| eta + |Vout|), TI SLVA721; Vin is the
        # input rail (an inverting cell's bus V is the switch's swing V_in + |V_out|, not its input)
        e, vo, Vm = CV.ETA, _mag(volts(st.get("vout"))), _mag(vb)
        D = (vo[1] / (Vm[2] * e[2] + vo[1]), vo[0] / (Vm[0] * e[1] + vo[0]), vo[2] / (Vm[1] * e[0] + vo[2]))
        out["D"] = _p(L, sid, "D", D[1], min(D), max(D), "", "physics",
                      f"inverting buck-boost D = |Vout| / (Vin eta + |Vout|) with Vout from {st.get('vout')}, eta "
                      f"{e[0]:g}-{e[2]:g} typical ({CV.SOURCES['inverting_buck_boost']})")
    elif (cls == "buck" or top == "inverting_buck") and volts(st.get("vout")):
        # a buck's bus (V) is its input; its output is the structure's vout. In the rails' magnitudes: a -12 V ->
        # -5 V buck is the mirror image of a 12 V -> 5 V one, and an inverting buck's D is |V_out| / V_in
        vo, Vm = _mag(volts(st.get("vout"))), _mag((V.typ, V.lo, V.hi))
        # every corner in [0.02, 0.98]: a 4-switch buck leg in its boost region (or rails that read V_out >= V_in)
        # gave typ V_out/V_in = 1.25 and a low corner of 1.25 at 5 V -> 6.25 V, against a high corner of 0.98
        D = tuple(min(0.98, max(0.02, a / b)) if b > 0 else 0.98 for a, b in ((vo[1], Vm[2]), (vo[0], Vm[0]), (vo[2], Vm[1])))
        clip = " (clipped: Vout >= Vin as the rails read, their voltages are suspect)" if vo[0] >= Vm[0] else ""
        out["D"] = _p(L, sid, "D", D[1], min(D), max(D), "", "physics",
                      f"buck D = Vout/Vin with Vout from {st.get('vout')}{clip}")
    else:
        why = f"input rail {vin_net} has no voltage" if vin_net else "input rail not identified"
        out["D"] = _p(L, sid, "D", 0.5, 0.1, 0.9, "", "prior", f"duty unknown ({why})")
    # the switches' voltage rating, for the overshoot requirement
    rated = rating(intent, sid, st, brief, bd, tab, fets)
    if rated:
        out["V_max"] = _p(L, sid, "V_max_V", *rated[:3], "V", *rated[3:])
    return out


def rating(intent, sid, st, brief, bd, tab, fets):
    """(typ, lo, hi, source, basis) of the voltage a cell's switch node may reach, or None: the facts' cells.<sid>.v_sw_max_V,
    else the lowest rating of the parts that see the node. Those are its external switches (V_DS) and the controller: its
    switch pin's rating, where a switch is inside it or it has a pad on the node. A part's rating is the facts'
    parts.<ref>.v_sw_max_V, else its record's (tab: the controller's). Parts without one are named."""
    said = switch_rating(intent, sid, None)
    if said:
        return said[0], said[0], said[0], "intent", said[1]
    ctrl, rows, silent = ((brief.get("parts") or {}).get(st.get("controller")) or {}).get("ref"), [], []

    def one(ref, tab, key):
        s = switch_rating(intent, None, ref)
        if s:
            rows.append((s[0], s[0], s[0], "intent", s[1], ref))
        elif key in tab:
            rows.append((*tab[key][:3], "part_table", tab[key][3], ref))
        else:
            silent.append(ref)
    for ref, text, refs in fets.values():
        for q in refs:
            one(q, lookup(text), "v_ds_max_V")
    inside = not fets or st.get("controller") in [(st.get("switches") or {}).get(k) for k in ("high", "low")]
    pin = any(net == st.get("sw") and t.rsplit(".", 1)[0] == ctrl for t, net in (getattr(bd, "net_of", None) or {}).items())
    if inside or pin or switch_rating(intent, None, ctrl):
        one(ctrl or "the controller", tab, "v_sw_max_V")
    if not rows:
        return None
    v = min(rows, key=lambda r: r[1])
    if not fets:
        return v[:5]
    others = ", ".join(dict.fromkeys(f"{r[5]} {r[1]:g} V" for r in rows if r[5] != v[5]))
    return (*v[:4], f"{v[5]}: {v[4]}" + (f"; the lowest of the cell's parts ({others})" if others else "")
            + (f"; no rating known of {', '.join(dict.fromkeys(silent))}" if silent else ""))


def cell_facts(intent, sid, ctrl_ref):
    """The facts with cells.<sid> completed from the controller's parts.<ref> (f_sw_Hz, t_i_s, v_sw_max_V; the
    cell's own facts win), as haslam.intent.facts.apply merges them into the brief: a part's facts apply to every
    cell it controls. Not I_A: haslam.excite.dc reads parts.<ref>.I_A as the part's own supply draw (the operating
    facts' "load current"), not the current its cell commutates. Returns intent itself when that adds nothing."""
    from haslam.intent.facts import PART_CELL_KEYS
    part = (((intent or {}).get("parts") or {}).get(ctrl_ref) or {}) if ctrl_ref else {}
    add = {k: v for k, v in part.items() if k in PART_CELL_KEYS}
    if not add:
        return intent
    cells = dict((intent or {}).get("cells") or {})
    cells[sid] = {**add, **(cells.get(sid) or {})}
    return {**intent, "cells": cells}


def switch_rating(intent, sid, ctrl_ref):
    """(V, basis) of a cell's switch rating stated in the facts: cells.<sid>.v_sw_max_V, else the controller's
    parts.<ref>.v_sw_max_V; None when neither says. A rating is its lowest stated value (as haslam.intent.facts.apply
    writes excite V_abs), the same at every corner."""
    for sec, key in (("cells", sid), ("parts", ctrl_ref)):
        iv = intent_value(intent, sec, key, "v_sw_max_V") if key else None
        if iv:
            why = (((intent or {}).get(sec) or {}).get(key) or {}).get("why")
            return iv[1], f"facts {sec}.{key}.v_sw_max_V" + (f" ({why})" if why else "")
    return None


def generic(L, s, kind, intent=None):
    """Cores and clocks: class priors as intervals around their meta values. A core's facts replace them
    (parts.<ref>.core_I_A, core_t_s, core_f_Hz: docs/topics/workflow/intent-file-fields.md#a4b). A stated supply
    draw (parts.<ref>.I_A, an average) does NOT bound the core's current step: a clocked core's edge currents are far
    above its mean draw, so capping them by it understated supply noise on every board stating I_A (review of
    6379503); only core_I_A or core: false change the class prior."""
    sid = s.name
    ref = s.meta.get("ref") if kind == "core" else None
    I0 = float(s.meta.get("I") or 0.01)
    t0 = 1.0 / (math.pi * float(s.meta.get("f_e") or 1e8))
    f0 = float(s.meta.get("f_rep") or 25e6)
    t_iv = intent_value(intent, "parts", ref, "core_t_s") if ref else None
    t = Param(sid, "t_i_s", *t_iv, "s", "intent", f"parts.{ref}.core_t_s (the intent file)") if t_iv else \
        Param(sid, "t_i_s", t0, t0 / 2, t0 * 3, "s", "prior", f"{kind} edge, class value /2 .. x3")
    f_iv = intent_value(intent, "parts", ref, "core_f_Hz") if ref else None
    f = Param(sid, "f_sw_Hz", *f_iv, "Hz", "intent", f"parts.{ref}.core_f_Hz (the intent file)") if f_iv else \
        Param(sid, "f_sw_Hz", f0, f0 / 2, f0 * 2, "Hz", "prior", f"{kind} repetition, class value")
    i_iv = intent_value(intent, "parts", ref, "core_I_A") if ref else None
    if i_iv:
        i = Param(sid, "I_A", *i_iv, "A", "intent", f"parts.{ref}.core_I_A (the intent file)")
    else:
        i = Param(sid, "I_A", I0, I0 / 3, I0 * 3, "A", "prior", f"{kind} current, class value x/3"
                  + (f"; state parts.{ref}.core_I_A, or core: false for a part with no clocked core" if ref else ""))
    return {"I": L.add(i), "t_i": L.add(t), "f_sw": L.add(f)}


def _default_load(sid, st, brief, bd, intent, text, top, leg, vi, vo, eta):
    """(the stage's default load, haslam.excite.loads.stage_default; its CellCurrent through the topology), or None
    (no circuit model, not a DC-DC topology)."""
    from . import loads as LD
    d = LD.stage_default(sid, st, brief, bd, intent, text, top, vi, vo)
    if d is None:
        return None
    typ, lo, hi = d["I_out"]
    ci = CV.from_intent({"I_out_A": [lo, typ, hi]}, top, leg, vi, vo, eta)
    return (d, ci) if ci is not None else None
