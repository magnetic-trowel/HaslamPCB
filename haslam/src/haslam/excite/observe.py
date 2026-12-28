# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the layout can harm, as observers, and the bilinear form that prices every harm.

The copper's parasitic voltage at each pad, v = Z_cu J_s, enters the circuit in series with the
part at that pad. By reciprocity, the change of an observed quantity y_k (a voltage across a
switch, between an IC's supply and ground, at a victim input, between two connectors' grounds)
is J_k^T v, where J_k is the pad-current pattern of a unit current driven at the observation
port: one adjoint solve per observer (Director and Rohrer 1969). So every requirement is

    r_{k,s} = J_k^T Z_cu J_s        (V per A of aggressor s, at the edge band)

and the copper enters only through Z_cu: one field solve per aggressor serves every observer.
A cell's own overshoot is the case k = s. Time-domain size: the inductive part times the
aggressor's di/dt, L_ks * di/dt with L_ks = Im(r)/w.

Bounds are stated with their source class: datasheet and standard values where the board names
them, otherwise documented priors (flagged `prior`).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from haslam.physics import criteria as CR

from . import quantity as QT
from .models import rail_v

# priors for what each observer tolerates from the copper (V, peak), used when nothing better is known
TOL = {
    "supply_digital": (0.05, "5% of the rail: half a CMOS noise margin (JESD8 V_IL/V_IH 30/70%)"),
    "supply_analog": (0.01, "1% of the rail: analog supply rejection budget"),
    "feedback": (0.01, "1% of the reference: the regulator's output accuracy class"),
    "analog": (1e-3, "1 mV at an analog input"),
    "adc_input": (1e-3, "1 mV at an ADC input"),
    "reference": (1e-3, "1 mV on a reference"),
    "sense": (1e-3, "1 mV on a sense line"),
    "reset": (0.3, "30% of the rail at a reset input (CMOS V_IL)"),
    "crystal": (0.01, "10 mV at an oscillator pin"),
    "rf": (1e-3, "1 mV at a radio's RF or antenna pin: baseband noise there mixes into its band and desenses it (prior)"),
    "cm": (None, "CISPR 32 class B (30 dBuV/m at 10 m, 30-230 MHz) radiated by 1 m of cable, E = 1.26e-6 f l I / r "
                 "(Ott, EMC Engineering, eq. 12-7) capped at the resonant cable's 2 x 60 I / r, cable common-mode "
                 "impedance 150 ohm: V_lim(f) = 3.8e4 / f V per harmonic to 95 MHz, 0.40 mV above "
                 "(haslam.physics.criteria.cable_v_lim), as the receiver reads it; a harmonic's peak amplitude "
                 "is held to sqrt(2) times that"),
    "overshoot": (None, "switch-node peak <= 0.85 x the switch's absolute maximum (haslam.physics.criteria)"),
}


@dataclass
class Observer:
    name: str
    kind: str
    a: str              # observation port: unit current from a to b
    b: str
    pa: str | None = None
    pb: str | None = None
    bound: float = 0.0  # V peak
    basis: str = ""
    src_class: str = "prior"
    meta: dict = field(default_factory=dict)


# a controller's input pin, and the output pin of its own regulator that feeds its logic and drivers from it
CTRL_IN = re.compile(r"^(P?VIN\d?|AVIN|IN|VP|V\+|VSUP)$", re.I)
CTRL_REG = re.compile(r"^((INT|DR|P|EXT)?VCC\w*|(P|D|A)?VDD\w*|VREG\w*|LDO\w*|VDRV|BP\d*)$", re.I)
# how far below its ground an input pin may go where no record states it: -0.3 V in 155 of the library's 160 converter and
# charger records that state one (the others -0.2 to -0.5 V)
INPUT_BELOW_GROUND_V = 0.3


def supply_pins(bd, ref, net):
    """The cleaned names of part ref's pins on `net` ('' for a pin without one)."""
    from .receivers import clean_fn
    return {clean_fn(f) for t, f in bd.pin_fn.items() if t.rsplit(".", 1)[0] == ref and bd.net_of.get(t) == net}


def controller_inputs(bd, brief):
    """{(ref, net): dict(pin, abs, abs_src, below, below_src, enable)} of the input pins of converter controllers whose switches
    are parts of their own, where the controller makes its own supply from that pin (a regulator output pin on another net, not
    one that a resistor feeds from this net). abs, below: the pin's absolute maximum and how far below ground it may go, None
    where no record states them; enable: the name of an enable pin on the same net, or None.
    Such a pin has no logic noise margin: what its logic runs on is behind the regulator and that pin's capacitor. Noise
    harms it where the peak passes what the pin stands, as at a switch. A net on which the controller has any other pin (its
    logic or driver supply, a drain or current sense, a strap) is left out: that pin's limit holds there. A converter with its
    switch inside is judged by its overshoot (haslam.excite.evaluate.own_input_pin)."""
    from haslam.circuit.part_limits import limits
    from .receivers import ENABLE_FN
    parts, out = brief.get("parts") or {}, {}
    for st in brief.get("structures") or []:
        c = st.get("controller")
        if st.get("kind") != "commutation_cell" or st.get("integrated_switches", True) or not c \
                or c in {v for k, v in (st.get("switches") or {}).items() if k in ("high", "low")}:
            continue
        p = parts.get(c) or {}
        ref = p.get("ref")
        nets = {bd.net_of.get(t) for t in bd.pin_fn if t.rsplit(".", 1)[0] == ref} - {None} - set(bd.grounds)
        pins = {n: supply_pins(bd, ref, n) for n in nets}
        for n in sorted(nets & set(bd.rails)):
            ins = sorted(f for f in pins[n] if CTRL_IN.match(f))
            en = sorted(f for f in pins[n] if ENABLE_FN.match(f))
            if not ins or bd.rails[n] <= 0 or pins[n] - set(ins) - set(en):
                continue
            own = [m for m in nets - {n} if any(CTRL_REG.match(f) for f in pins[m])]
            if not set(own) - _fed_by_resistor(bd, n):
                continue
            lim = limits(" ".join(str(p.get(k) or "") for k in ("value", "lib_id")))
            top = lim.get("vin_abs") or (lim["vin"][1:] if (lim.get("vin") or (None, None))[1] else (None, None))
            below = lim.get("vin_abs_min") or (None, None)
            out[(ref, n)] = dict(pin=ins[0], abs=top[0], abs_src=top[1], below=None if below[0] is None else -below[0],
                                 below_src=below[1], enable=en[0] if en else None)
    return out


def _fed_by_resistor(bd, net):
    """The nets a two-pad resistor joins to `net`."""
    pads = {}
    for t, n in bd.net_of.items():
        ref = t.rsplit(".", 1)[0]
        if (bd.part_kind.get(ref) or ("",))[0] == "resistor":
            pads.setdefault(ref, set()).add(n)
    return {m for ns in pads.values() if net in ns and len(ns) == 2 for m in ns - {net}}


def input_room(V, pin, floor):
    """(room V, 'above' | 'enable' | 'below') of a controller's input pin at bus voltage V: the noise peak it stands. The
    observer holds a magnitude (both edges of an aggressor occur, so the noise has both signs): the smaller of the ways up, to
    the derated absolute maximum (haslam.physics.criteria.overshoot_limits), and down, to the pin's rating below ground, or to
    the threshold of an enable pin on the same net. Never under `floor` V, the plain supply pin's margin."""
    from .receivers import ENABLE_HYS, ENABLE_RISE
    ways = [(CR.overshoot_limits(V, pin["abs"])[0], "above"),
            (V + (INPUT_BELOW_GROUND_V if pin["below"] is None else pin["below"]), "below")]
    if pin["enable"]:
        ways.append((V - (ENABLE_RISE[2] - ENABLE_HYS[1]), "enable"))
    room, way = min(ways)
    return max(room, floor), way


def input_budget(bd, brief, rail, V, pin, frac):
    """((typ, lo, hi) V, source class, basis) of a controller's input pin on `rail`, over the interval of the rail's volts."""
    iv = ((brief.get("nets") or {}).get(rail) or {}).get("volts_belief") or {}
    lo, hi = iv.get("interval") or (V, V)
    vs = sorted({V, max(min(abs(lo or V), V), 1e-3), max(abs(hi or V), V)})
    typ, way = input_room(V, pin, frac * V)
    # of a known rating the room rises with the bus (the way down) and then falls (the way up): widest where the two meet
    low = INPUT_BELOW_GROUND_V if pin["below"] is None else pin["below"]
    meet = [v] if pin["abs"] and vs[0] < (v := (CR.OVERSHOOT_DERATE * pin["abs"] - low) / 2) < vs[-1] else []
    rooms = [input_room(v, pin, frac * v)[0] for v in vs + meet]
    va = CR.overshoot_limits(V, pin["abs"])[2]
    up = f"{CR.OVERSHOOT_DERATE:g} x {va:g} V ({pin['abs_src'] or f'its rating assumed, the next standard one >= {CR.RATING_MARGIN:g} x V'})"
    down = (f"-{pin['below']:g} V ({pin['below_src']})" if pin["below"] is not None else
            f"-{INPUT_BELOW_GROUND_V:g} V (assumed, the usual rating below ground)")
    src = "part_table" if {"above": pin["abs"], "below": pin["below"]}.get(way) is not None else "prior"
    span = f" [{vs[0]:g}, {vs[-1]:g}]" if len(vs) > 1 else ""
    return (typ, min(rooms), max(rooms)), src, (
        f"the controller's input pin, behind which it makes its own supply: the peak keeps it between {down} and {up}"
        + (f", and its {pin['enable']} pin above its threshold" if pin["enable"] else "")
        + f" on {rail} = {V:g} V{span}; a dip under its undervoltage lockout is not judged")


def observers(bd, brief, sources):
    out = []
    for s in sources:
        m = s.meta
        if s.kind == "cell":
            # the bound at the nominal bus and the prior rating; each corner re-derives it from its own
            # bus voltage and the switch's rating when known (harm.overshoot_bound)
            out.append(Observer(f"overshoot:{m['cell']}", "overshoot", s.a, s.b, s.pa, s.pb,
                                CR.overshoot_limits(m["V"])[0], CR.overshoot_basis(m["V"]), "prior",
                                # the legacy bound, 20 % of the bus: of its magnitude (signed, a -12 V cell's was negative)
                                dict(source=s.name, bound_legacy=0.2 * abs(m["V"]))))
    inputs = controller_inputs(bd, brief)
    for ref, nodes in bd.ic_nodes.items():
        kind, sub, role = bd.part_kind.get(ref, ("ic", None, ""))
        for rail, v in nodes.items():
            if rail == "g":
                continue
            analog = sub in ("opamp", "adc_dac", "reference")
            frac, why = TOL["supply_analog" if analog else "supply_digital"]
            V = rail_v(bd, rail, ref)
            o = Observer(f"supply:{ref}:{rail}", "supply", v, nodes["g"], bound=QT.Magnitude.bound(frac * V),
                         basis=f"{why}; {rail} = {V:g} V", meta=dict(ref=ref, rail=rail, V=V))
            if (ref, rail) in inputs:
                pin = inputs[(ref, rail)]
                o.meta.update(input_pin=pin["pin"], bound_legacy=o.bound)
                o.meta["budget"], o.src_class, o.basis = input_budget(bd, brief, rail, V, pin, frac)
                o.bound = o.meta["budget"][0]
            out.append(o)
    # a module (a board of its own: haslam.excite.models' ports) sees the carrier's noise between its supply pin and
    # its nearest ground pin, as its own decoupling and regulator do: one supply observer per module and rail
    from .models import nearest_ground
    for net in sorted(bd.rails):
        seen = set()
        for tok in bd.pads_of.get(net, []):
            ref = tok.rsplit(".", 1)[0]
            if ref in seen or bd.port.get(ref) != "module" or bd.pin_type.get(tok) == "power_out":
                continue
            seen.add(ref)
            frac, why = TOL["supply_digital"]
            V = rail_v(bd, net, ref)
            mn = (getattr(bd, "module_nodes", None) or {}).get(ref) or {}
            if net in mn:          # a clocked module's inside (haslam.excite.sources): what its MCU sees
                out.append(Observer(f"supply:{ref}:{net}", "supply", mn[net], mn["g"], bound=QT.Magnitude.bound(frac * V),
                                    basis=f"{why} (inside the module); {net} = {V:g} V", meta=dict(ref=ref, rail=net, V=V)))
                continue
            g = nearest_ground(bd, ref, tok)
            if g is None:
                continue
            out.append(Observer(f"supply:{ref}:{net}", "supply", net, bd.net_of[g], tok, g,
                                bound=QT.Magnitude.bound(frac * V),
                                basis=f"{why} (at the module's pins); {net} = {V:g} V", meta=dict(ref=ref, rail=net, V=V)))
    # a radio's RF and antenna pins (haslam.circuit.roles.radio_kind; nets of role rf or pins named RF/ANT): the layout's
    # noise there is in its receiver's input
    for ref, tok, net, g in radio_pins(bd, brief):
        frac, why = TOL["rf"]
        if ref in bd.ic_nodes:
            out.append(Observer(f"victim:rf:{tok}", "victim", bd.ic_nodes[ref]["g"], net, None, tok, frac, why, "prior",
                                dict(net=net, cls="rf", ref=ref)))
        elif g is not None:
            out.append(Observer(f"victim:rf:{tok}", "victim", bd.net_of[g], net, g, tok, frac, why, "prior",
                                dict(net=net, cls="rf", ref=ref)))
    for st in brief.get("structures") or []:
        if st.get("kind") != "victim":
            continue
        cls = st.get("class") or "analog"
        nets = st.get("nets") or ([st["net"]] if st.get("net") else [])
        for net in nets:
            for tok in bd.pads_of.get(net, []):
                ref = tok.rsplit(".", 1)[0]
                if ref in bd.ic_nodes:          # the receiving pin
                    frac, why = TOL.get(cls, TOL["analog"])
                    vref = (st.get("divider") or {}).get("vref_V") or 1.0
                    bound = frac * vref if cls == "feedback" else frac * (3.3 if cls == "reset" else 1.0)
                    out.append(Observer(f"victim:{cls}:{tok}", "victim", bd.ic_nodes[ref]["g"], net, None, tok,
                                        bound, why, "prior", dict(net=net, cls=cls, divider=st.get("divider"))))
    conn_gnd = connector_grounds(bd)
    refs = sorted(conn_gnd)
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            _, why = TOL["cm"]
            out.append(Observer(f"cm:{refs[i]}-{refs[j]}", "cm", "", "", conn_gnd[refs[i]], conn_gnd[refs[j]], 0.0, why,
                                "standard", dict(pads=(conn_gnd[refs[i]], conn_gnd[refs[j]]))))
    return out


def pad_order(tok):
    """Sort key of a pad token REF.NUM by its pad number in natural order ('2' before '10', 'A2' before 'A10')."""
    ref, num = tok.rsplit(".", 1)
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", num)], tok


def connector_grounds(bd):
    """{connector ref: its ground pad} for the cable common-mode observers: the connector's lowest-numbered pad (natural
    order, pad_order) on any of the board's ground nets. The rule reads the connector's own pinout, so the pad is the
    same whatever order the ground nets come in: the first pad met while iterating bd.grounds (a set) changed with
    the hash seed on a connector with ground pads on two ground nets (duanestorey's J1 and J3: J1 among J1.1, J1.2 and
    J1.3, J3 between J3.1 and J3.2; its cable_cm.v observations moved by -61 % to +182 % between two runs of the same
    code, and its hazard count with them)."""
    pads = {}
    for net in sorted(bd.grounds):
        for tok in bd.pads_of.get(net, []):
            ref = tok.rsplit(".", 1)[0]
            if bd.part_kind.get(ref, ("",))[0] == "connector":
                pads.setdefault(ref, []).append(tok)
    return {ref: min(ts, key=pad_order) for ref, ts in pads.items()}


RF_FEED_NET = re.compile(r"(^|[^A-Z])(RF|ANT|ANTENNA)(\d|[^A-Z]|$)", re.I)


def radio_parts(bd, brief):
    """{ref: radio kind} of the board's radios and GNSS receivers (haslam.circuit.roles.radio_kind on each part's value
    and library), among the parts the circuit model holds."""
    from haslam.circuit.roles import radio_kind
    out = {}
    for p in (brief.get("parts") or {}).values():
        ref = p.get("ref")
        if ref not in bd.part_kind:
            continue
        k = radio_kind(f"{p.get('value') or ''} {p.get('lib_id') or ''}", p.get("kind"), p.get("subtype"))
        if k:
            out[ref] = k
    out.update({r: k for r, k in (getattr(bd, "radios", None) or {}).items() if r in bd.part_kind})   # the operating facts'
    return out


def radio_pins(bd, brief):
    """[(ref, pad, net, nearest ground pad)] of every radio's RF pins: a pad on a net of role rf, or a pin named as
    an RF or antenna pin (haslam.circuit.roles.RF_PIN), that is not a ground or a rail."""
    from haslam.circuit.roles import RF_PIN
    from .models import nearest_ground
    radios = radio_parts(bd, brief)
    nets = brief.get("nets") or {}
    out = []
    for tok, net in sorted(bd.net_of.items()):
        ref = tok.rsplit(".", 1)[0]
        if ref not in radios or not net or net in bd.grounds or net in bd.rails:
            continue
        fn = bd.pin_fn.get(tok, "") if hasattr(bd, "pin_fn") else ""
        # a named pin says what it is (a /LoRa_Aux net has the radio's name but is a logic line on its AUX pin); an
        # unnamed pin needs its net to be an RF or antenna net by the net's own name, not merely role rf
        if RF_PIN.search(fn) if fn else (nets.get(net) or {}).get("role") == "rf" and RF_FEED_NET.search(net):
            out.append((ref, tok, net, nearest_ground(bd, ref, tok)))
    return out


OBS_ID = {"victim": "pickup.peak", "supply": "supply.peak", "overshoot": "overshoot.peak", "cm": "cable_cm.v"}

# copper noise on a supply above half its rail at any corner: the IC would not run, and the first-order
# (linear, small-signal) pricing no longer holds. A working board cannot show it; it means the inputs are
# wrong (a signal net taken for a rail, an aggressor's current on the wrong net), so the observation is
# flagged for haslam.intent to leave unpriced rather than read as a layout's harm.
IMPLAUSIBLE_RAIL_FRAC = 0.5


def cap_V(o) -> float | None:
    """The cap an implausible value of this observer is priced at (IMPLAUSIBLE_RAIL_FRAC of its rail), or None
    for an observer without one. haslam.intent prices at it; so does the router (haslam.intent.route.Policy).
    A negative rail (-5 V) bounds the noise by its magnitude: the peak noise is a magnitude, and a signed cap
    would flag every value implausible and price it at a negative voltage, a harm below none."""
    V = o.meta.get("V") if o.kind == "supply" else None
    return QT.Magnitude.cap(IMPLAUSIBLE_RAIL_FRAC * V) if V else None


def implausible(o, values) -> str | None:
    """Why an observer's per-corner values cannot be a real board's, or None."""
    V = o.meta.get("V") if o.kind == "supply" else None
    w = max(values, default=0.0)
    if V and w > cap_V(o):
        return (f"{w:.3g} V of copper noise on {o.meta.get('rail')} exceeds {IMPLAUSIBLE_RAIL_FRAC:.0%} of its "
                f"{V:g} V rail: beyond first-order pricing, and no working board shows it (is the net a rail?)")
    return None


def _ref(tok):
    return tok.rsplit(".", 1)[0] if tok and "." in tok else None


def _supply_receiver(o, L, bd, intent):
    """The Receiver of a supply observer that has a budget of its own, or None (the class's fraction of the rail holds): the
    margins stated for the part's pins on that rail (parts.<ref>.pins.<pin>.margin_V), and a controller's input pin's
    (input_budget). A stated margin replaces its own pin's limit, wider or tighter; a pin on the rail without one keeps its
    limit, and the least of them holds."""
    from haslam.intent.facts import interval
    from . import receivers as RX
    from .beliefs import Param
    ref, rail, name = o.meta.get("ref"), o.meta.get("rail"), o.meta.get("input_pin")
    if name is None and not (((intent or {}).get("parts") or {}).get(ref) or {}).get("pins"):
        return None
    pins = supply_pins(bd, ref, rail)
    said = {f: interval(m["margin_V"], "pins fact margin_V") for f in sorted(pins) if "margin_V" in (m := RX._pin_facts(intent, ref, f))}
    if name is None and not said:
        return None
    own = o.meta.get("budget") or (o.bound,) * 3
    lims = [(m, "intent", f"{ref} {f}: the facts: pins margin_V") for f, m in said.items()]
    # the pins without a statement; a controller's input net holds no others than its input and enable pins
    left = sorted(pins - set(said)) if name is None else [name] * (name not in said)
    if left:
        lims.append((own, o.src_class or "prior", f"{o.basis}; state " + ", ".join(f"parts.{ref}.pins.{f or '<pin>'}.margin_V" for f in left)))
    (typ, _, _), src, basis = min(lims, key=lambda x: x[0][0])
    b = L.add(Param(o.name, "rx_budget_V", typ, min(m[1] for m, _, _ in lims), max(typ, min(m[2] for m, _, _ in lims)), "V", src, basis))
    o.meta.setdefault("bound_legacy", o.bound)
    o.bound, o.basis, o.src_class = b.typ, b.basis, b.source
    return RX.Receiver("input" if name else "supply", name or ", ".join(said), ref, b, basis=basis, params=[b])


def rate_victims(obs, P, L, bd, brief, srcs, intent=None):
    """Each victim observer judged by what its pin responds to (haslam.excite.receivers): its Receiver in
    o.meta["rx"], its parameters in the ledger L and in every source's parameters P (sampled at their corners).
    A victim pad that is no receiver (a ground, supply or output pin) is dropped. A supply observer with a budget of its own
    (_supply_receiver) gets one without a pole. Returns the kept observers."""
    from . import receivers as RX
    from .beliefs import Param
    uuid = {u: p["ref"] for u, p in (brief.get("parts") or {}).items()}
    cell_src = {}
    for st in brief.get("structures") or []:
        if st.get("kind") == "commutation_cell" and uuid.get(st.get("controller")):
            name = f"cell:{st['id']}"
            if any(s.name == name for s in srcs):
                cell_src.setdefault(uuid[st["controller"]], name)

    def cell_of(ref):
        return cell_src.get(ref)

    def f_sw_of(ref):
        n = cell_src.get(ref)
        return (P.get(n) or {}).get("f_sw") if n else None
    out = []
    for o in obs:
        if o.kind == "supply":
            rx = _supply_receiver(o, L, bd, intent)
            if rx is not None:
                o.meta["rx"] = rx
                for s in srcs:
                    P.setdefault(s.name, {})[("rx", o.name, "rx_budget_V")] = rx.budget
        if o.kind != "victim":
            out.append(o)
            continue
        st = dict(divider=o.meta.get("divider"), **{"class": o.meta.get("cls")})
        rx = RX.build(L, o, bd, brief, st, intent, f_sw_of, cell_of)
        if rx is None:
            continue
        o.meta["rx"] = rx
        o.meta["bound_legacy"] = o.bound
        o.bound = rx.budget.typ
        o.basis = rx.basis + RX.sampled(rx, [(s.name, (P.get(s.name) or {}).get("f_sw")) for s in srcs if s.kind == "cell"])
        o.src_class = rx.budget.source
        for s in srcs:
            for p in rx.params:
                P.setdefault(s.name, {})[("rx", p.subject, p.name)] = p
        out.append(o)
    return out


def rx_at(o, s_name=None, pt=None):
    """(B, f_rx) of an observer's receiver for aggressor s_name at corner point pt, or None (no receiver)."""
    rx = o.meta.get("rx")
    return rx.at(s_name, pt) if rx is not None else None


def rate_overshoot(obs, P):
    """Each cell's overshoot observer re-based on the switch rating the facts state (the ledger P's V_max with
    source "intent": cells.<id> or parts.<controller>.v_sw_max_V): its reference bound, basis and source class
    name that rating and where it came from instead of the 1.25 x V prior. Per-corner bounds already read
    V_max_V from the ledger (harm.overshoot_bound). A part-table rating leaves the reference as it was (the
    corpus boards' outputs stay unchanged; their per-corner bounds use it all the same)."""
    for o in obs:
        if o.kind != "overshoot":
            continue
        pv = P.get(o.meta.get("source")) or {}
        vm, V = pv.get("V_max"), pv.get("V")
        if vm is None or V is None or vm.source != "intent":
            continue
        o.bound = CR.overshoot_limits(V.typ, vm.typ)[0]
        o.basis = f"{CR.overshoot_basis(V.typ, vm.typ)}; rating from {vm.basis}"
        o.src_class = vm.source
        o.meta["V_abs_V"], o.meta["V_abs_source"] = vm.typ, vm.source
    return obs


def observation(bd, o, s, values, us, fs=(), ref_value=None):
    """One (observer, aggressor) pair as a haslam.intent observation: its physical value at every corner
    (V peak; for cm the common-mode voltage between the two connectors' grounds at its worst harmonic,
    whose frequency per corner is f_Hz), the old ratio u per corner (the legacy score), its scope (the
    parts, nets and structure on each side) and its old bound as a reference, not a limit."""
    if o.kind == "cm":
        to_parts = sorted({_ref(t) for t in o.meta["pads"]})
        to_nets = []
    else:
        to_parts = sorted({r for r in (_ref(o.pa), _ref(o.pb), o.meta.get("ref")) if r})
        to_nets = sorted({n for n in (o.a, o.b, o.meta.get("net"), o.meta.get("rail")) if n in bd.pads_of})
    m = s.meta
    from_parts = sorted({r for r in (_ref(s.pa), _ref(s.pb), m.get("ref")) if r})
    from_nets = sorted({n for n in (s.a, s.b, m.get("net"), m.get("sw"), m.get("bus")) if n in bd.pads_of})
    out = dict(id=OBS_ID.get(o.kind, o.kind), unit="V", values=list(values), u=list(us),
               scope=dict(kind=o.kind, observer=o.name, source=s.name, source_kind=s.kind, from_struct=m.get("cell"),
                          from_parts=from_parts, from_nets=from_nets, to_parts=to_parts, to_nets=to_nets),
               reference=dict(value=(ref_value if ref_value is not None else o.bound) or None, basis=o.basis,
                              src_class=o.src_class),
               label=f"{o.name} <- {s.name}")
    why = implausible(o, values)
    if why:
        out["implausible"] = why
        out["cap_V"] = cap_V(o)
    if fs:
        out["f_Hz"] = list(fs)
        out["scope"]["connectors"] = to_parts
        out["reference"] = dict(value=None, basis=o.basis + " (the limit as a voltage at f: "
                                "cable_v_lim(f), for 1 m of cable; values are peak amplitudes)", src_class=o.src_class)
    return QT.check(out)


def pattern(bd, obs, f, active=False):
    """J_k: pad currents of a unit current driven at the observer's port (adjoint solve); a direct pad
    pair (cm) is its own pattern. active: only the pads of parts outside the copper model (the
    injection when two-pad parts are lumped into the copper)."""
    if obs.kind == "cm":
        a, b = obs.meta["pads"]
        return {a: 1.0, b: -1.0}
    c = bd.circuit
    s = c.src(f"adj:{obs.name}", obs.a, obs.b, obs.pa, obs.pb, kind="adjoint")
    c.sources.remove(s)
    return c.solve(f, [s])[s.name]["Ja" if active else "J"]


F_PATTERN = 10e6


def gentle_f(src, f_cap=F_PATTERN):
    """The frequency at which an aggressor's current pattern is taken: its edge band, capped at 10 MHz.
    Above the capacitors' self-resonance (1-5 MHz for microfarads) they share current by their
    package inductance, as at the edge; well below the loop's parasitic resonance (C_oss or the
    switch node with nanohenries: 50-300 MHz) the pattern carries no resonant gain. First-order
    pricing holds only below that resonance (the gentleness criterion); the ring is a sign-off
    question (`gain` reports it)."""
    return min(src.meta.get("f_e") or 1e8, f_cap)


F_CM = CR.F_CM
F_KNEE = CR.E_CAP_K / (CR.OTT_K * CR.L_CABLE_M)     # 95 MHz: above it the 1 m cable is resonant


def cm_v_lim(f):
    """The cable common-mode voltage limit at f on a harmonic's peak amplitude (V), see TOL["cm"]: the receiver's
    limit times sqrt(2), since it reads a harmonic of peak amplitude a as a / sqrt(2)."""
    return CR.cable_v_lim(f) * CR.PEAK_PER_RMS


def size(o, s, L):
    """(observed size in V, bound in V) of an observer o for aggressor s at copper inductance L (H).
    Peak quantities: L di/dt. Emissions (cm): per harmonic, against the CISPR limit at the worst
    frequency of the band. A trapezoid of amplitude I, repetition f_rep and edge t_r has harmonic
    currents I f_rep / (pi f) up to f_r = 1 / (pi t_r), falling as 1/f^2 beyond, so
    w L I_h = 2 L I f_rep is flat to f_r and the ratio to the 1/f limit peaks at min(f_r, 230 MHz)."""
    m = s.meta
    if o.kind != "cm":
        return abs(L) * m.get("didt", 0.0), o.bound
    I = m.get("I", 0.0)
    f_rep = m.get("f_sw") or m.get("f_rep") or 1e6
    f_r = m.get("f_e") or 1e8
    f = min(max(f_r, F_CM[0]), F_CM[1])
    v = 2 * abs(L) * I * f_rep * (1.0 if f <= f_r else (f_r / f) ** 1)
    return v, cm_v_lim(f)


def ideal(bd, sol):
    """{pad: V} of a circuit solution with ideal copper (every pad at its net's node voltage): what a
    copper model holding the same parts gives with zero copper impedance. The layout's harm is the
    copper solve's value minus this one."""
    V = sol["V"]
    return {p: V.get(n, 0.0) for p, n in bd.net_of.items()}


def bilinear(Ja, v):
    """J_a^T v over the pads both know (v from a copper solve of the aggressor)."""
    return sum(Ja[p] * v[p] for p in Ja if p in v)


@dataclass
class Harm:
    observer: str
    source: str
    L_nH: float          # Im(J_k^T Z J_s) / w
    volts: float         # L * di/dt
    bound: float
    u: float             # volts / bound
    basis: str


def harms(bd, srcs, obs, copper, f_of=gentle_f, min_u=1e-3):
    """[Harm] for every (observer, aggressor) pair: copper(J, f) -> {pad: V} is the field solve."""
    out = []
    pats = {}
    for s in srcs:
        f = f_of(s)
        w = 2 * math.pi * f
        Js = bd.circuit.solve(f, [s])[s.name]["J"]
        v = copper(Js, f)
        for o in obs:
            key = (o.name, f)
            if key not in pats:
                pats[key] = pattern(bd, o, f)
            r = bilinear(pats[key], v)
            L = r.imag / w
            volts = abs(L) * s.meta.get("didt", 0.0)
            u = volts / o.bound if o.bound else float("inf")
            if o.kind == "overshoot" and o.meta.get("source") != s.name:
                continue
            if u >= min_u:
                out.append(Harm(o.name, s.name, L * 1e9, volts, o.bound, u, o.basis))
    return sorted(out, key=lambda h: -h.u)
