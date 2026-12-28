# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The board's aggressors as unit sources in its circuit, each with its physical scale.

- Commutation cells: the active switch is a current source (the commutated current I steps in
  t_sw); the rectifier conducts and the inductor is open at the edge, so the circuit solve itself
  finds the hot loop (switch, rectifier, the capacitors that close it) and how the capacitors
  share it, whatever the topology.
- ICs: the dynamic supply current of the core, drawn from the internal supply node to ground.
- Modules (MCU and radio boards of their own, haslam.excite.models' ports): their supply-current steps at their
  supply pins, returning at the nearest ground pin, slowed by their own decoupling (MODULE_TR).
- Clock drivers: the output pin charges the net's load, returning through the driver's ground (a clock
  arriving through a port, a connector or a module (haslam.excite.models): from the port's pin, back
  through its nearest ground pin; a port pin the clock reaches is a receiver there).

Each source carries di/dt (A/s) and the edge frequency f_e = 1/(pi t_r) at which its injection
vector is solved; requirements scale the unit solution by these.
"""
from __future__ import annotations

import math
import re

from haslam.circuit.resolve import need

from .models import C_MODULE, PKG_L, PKG_R, SW_FN, _rl, _rlc, nearest_ground, rail_v

# dynamic core current and edge of IC classes (stand-ins; an IC's datasheet replaces them)
DYNAMIC = {"mcu": (0.05, 1e-9), "fpga": (0.5, 0.5e-9), "memory": (0.1, 1e-9), "logic": (0.02, 1e-9),
           "adc_dac": (0.01, 2e-9), "": (0.01, 2e-9)}
DIGITAL = ("mcu", "fpga", "memory", "logic", "adc_dac", "interface", "phy", "module", "processor", "soc")
# a module's supply-current step at its pins (stand-in: an MCU's 50 mA through the module's own decoupling and pin
# inductance, which slow the die's 1 ns edge to a few ns); a datasheet's burst current replaces it
MODULE_I, MODULE_TR = 0.05, 5e-9
NOT_CLOCKED = re.compile(r"Mini360|DC.?DC|\bbuck\b|\bboost\b|\bLDO\b|regulator|Converter|DFPlayer|\bamp(lifier)?\b|charger|"
                         r"TP4056|MP1584|XL\d{4}|LM2596|\bR-?78|\bTSR", re.I)
CLOCK_TR = 1e-9
CLOCK_F = 25e6                   # a clock whose frequency the board does not state
CORE_F = 50e6                    # core clock of an IC whose clock is not known
CLOCK_C = 10e-12                 # load of a short clock net (receiver plus trace)
HIGH_SIDE = ("buck", "inverting", "half_bridge", "motor_driver", "sepic", "flyback", "forward")


def no_core(intent):
    """Parts whose facts say they have no clocked core (parts.<ref>.core: false): no core source."""
    from haslam.intent.facts import facts_of
    return {ref for ref, d in (facts_of(intent).get("parts") or {}).items() if isinstance(d, dict) and d.get("core") is False}


def resolved_legs(brief, intent):
    """One excitation per bridge output. Preserve the original ID for leg one."""
    rows = []
    facts = dict((intent or {}).get("cells") or {})
    for st in brief.get("structures", ()):
        bridge = st.get("bridge") or {}
        nets = bridge.get("sw_nets") or []
        if (st.get("bridge_leg") or st.get("kind")!="commutation_cell" or bridge.get("type")!="integrated" or len(nets)<2):
            rows.append(st)
            continue
        for i,net in enumerate(dict.fromkeys([st["sw"],*sorted(nets)])):
            sid = st["id"] + (f":leg{i+1}" if i else "")
            rows.append(dict(st,id=sid,sw=net,bridge_leg=i+1))
            if i and st["id"] in facts:
                facts[sid] = {**facts[st["id"]],**facts.get(sid,{})}
    return dict(brief,structures=rows),dict(intent or {},cells=facts)


def add_all(bd, brief, nl=None, intent=None):
    """Add every source to bd.circuit; returns the list of Source objects. `intent`: the operating facts; a part
    whose facts say core: false (a passive switch, a level shifter) gets no core source."""
    out = []
    uuid = {u: p["ref"] for u, p in brief["parts"].items()}
    skip = no_core(intent)
    for ref in sorted(skip & set(uuid.values())):
        bd.assumptions.append(f"core:{ref}: no core source (facts parts.{ref}.core: false)")
    for s in brief.get("structures") or []:
        if s.get("kind") == "commutation_cell":
            sync = _sync_evidence(s, brief["parts"], intent)
            src = _cell(bd, s, uuid, brief["parts"].get(s.get("controller"),{}).get("value"),
                        **({"sync": sync} if sync else {}))
            if src is not None:
                out.append(src)
    for ref, nodes in bd.ic_nodes.items():
        kind, sub, role = bd.part_kind.get(ref, ("ic", None, ""))
        if ref in skip or sub not in DIGITAL and ref not in (getattr(bd, "radios", None) or {}):
            continue                 # only clocked logic (and a radio: its digital core and PA) draws a core current
            #                          at its clock; a charger, a regulator or an analog part does not
        I_tot, tr = DYNAMIC.get(sub or ("mcu" if ref in (getattr(bd, "radios", None) or {}) else ""), DYNAMIC[""])
        for rail, v, I in core_split(bd, ref, nodes, I_tot):
            src = bd.circuit.src(f"core:{ref}:{rail}", v, nodes["g"], kind="core", ref=ref, rail=rail,
                                 I=I, didt=I / tr, f_e=1 / (math.pi * tr), V=rail_v(bd, rail, ref), f_rep=CORE_F)
            out.append(src)
    # a module (an MCU or radio board of its own, haslam.excite.models' ports): its supply current changes reach the
    # carrier at its supply pins, returning at its nearest ground pin. Its own decoupling supplies its core edges,
    # so the carrier sees a slower step than an IC's die (MODULE_TR); a power or audio module is no clocked load
    text = {p["ref"]: f"{p.get('value') or ''} {p.get('lib_id') or ''}" for p in brief["parts"].values()}
    for net in sorted(bd.rails):
        seen = set()
        for tok in bd.pads_of.get(net, []):
            ref = tok.rsplit(".", 1)[0]
            if ref in seen or ref in skip or bd.port.get(ref) != "module" or bd.pin_type.get(tok) == "power_out" or \
                    NOT_CLOCKED.search(text.get(ref, "")):
                continue
            g = nearest_ground(bd, ref, tok)
            if g is None:
                continue
            seen.add(ref)
            I, tr = MODULE_I, MODULE_TR
            meta = dict(kind="core", ref=ref, rail=net, I=I, didt=I / tr, f_e=1 / (math.pi * tr), V=rail_v(bd, net, ref),
                        f_rep=CORE_F)
            c = bd.circuit
            if any(e.name == f"{tok}:supply" for e in c.elems):
                # the module supplies this rail (haslam.excite.models._port_supplies): its decoupling is that port element
                out.append(c.src(f"core:{ref}:{net}", net, bd.net_of[g], pa=tok, pb=g, **meta))
                continue
            # inside the module: its MCU draws from its own decoupling (C_MODULE), which its supply and ground pins
            # (PKG_L each) join to the carrier; the carrier's copper carries only what that decoupling does not
            nodes = bd.module_nodes.setdefault(ref, {})
            if "g" not in nodes:
                nodes["g"] = gi = f"{ref}:mgnd"
                for tg in [t for nt in sorted(bd.grounds) for t in bd.pads_of.get(nt, []) if t.rsplit(".", 1)[0] == ref]:
                    c.z(f"{tg}:mpkg", bd.net_of[tg], gi, _rl(PKG_R, PKG_L), tg, None, "pkg")
            v = nodes[net] = f"{ref}:m{net}"
            c.z(f"{tok}:mpkg", net, v, _rl(PKG_R, PKG_L), tok, None, "pkg")
            c.z(f"{ref}:{net}:mdec", v, nodes["g"], _rlc(0.01, 0.2e-9, C_MODULE), None, None, "die")
            out.append(c.src(f"core:{ref}:{net}", v, nodes["g"], **meta))
    for net, d in brief["nets"].items():
        if d.get("role") != "clock":
            continue
        drv = clock_driver(bd, net)
        if drv is None:
            bd.assumptions.append(f"clk:{net}: no pin that can drive it (only inputs); no clock source")
            continue
        ref = drv.rsplit(".", 1)[0]
        if ref in bd.ic_nodes:
            a, pa = bd.ic_nodes[ref]["g"], None                  # returns through the driver's ground
        else:
            pa = _nearest_ground(bd, ref, drv)                   # an oscillator, or a port: from off the board
            if pa is None:
                bd.assumptions.append(f"clk:{net}: driver {drv} has no ground pin to return through; no clock source")
                continue
            a = bd.net_of[pa]
        _offboard_loads(bd, net, drv)
        V = 3.3
        I = CLOCK_C * V / CLOCK_TR
        src = bd.circuit.src(f"clk:{net}", a, net, pa=pa, pb=drv, kind="clock", net=net,
                             I=I, didt=I / CLOCK_TR, f_e=1 / (math.pi * CLOCK_TR), V=V,
                             f_rep=(d.get("f_Hz") or CLOCK_F))
        out.append(src)
    return out


def core_split(bd, ref, nodes, I):
    """[(rail, die node, A)]: an IC's dynamic core current I over the rails it draws from, by their share of its
    supply pins (the package pins that join each rail to its die node). The class current is the part's whole core
    current: it was drawn in full from every rail, so an MCU on 3V3, VDDA and VBAT made three 50 mA aggressors (150 mA
    in all, its RTC battery pin as loud as its core supply). Which rail feeds the core is the part's own (its
    datasheet); without it the supply pins are the evidence the board gives, as haslam.excite.dc and pdn split a
    part's current. The sum over the rails is I."""
    rails = [(r, v) for r, v in nodes.items() if r != "g"]
    n = {r: sum(1 for e in bd.circuit.elems if e.kind == "pkg" and e.b == v and str(e.name).startswith(f"{ref}."))
         for r, v in rails}
    tot = sum(n.values())
    return [(r, v, I * (n[r] / tot if tot else 1 / len(rails))) for r, v in rails]


DRIVES = ("output", "tri_state", "power_out")      # pin types that drive a net
UNTYPED = ("", "unspecified", "passive", "free")


def clock_driver(bd, net):
    """The pad that drives a clock net, by the schematic's pin types: an output; else an oscillator's
    pin; else a bidirectional IC pin; else a module's (a board of its own); else a connector's (the
    clock comes from off the board); else an IC pin of no stated direction. An input never drives. None
    if nothing can."""
    toks = bd.pads_of.get(net, [])                     # the board's order breaks ties (as before)
    ref = lambda t: t.rsplit(".", 1)[0]
    typ = lambda t: bd.pin_type.get(t, "")
    kind = lambda t: bd.part_kind.get(ref(t), ("",))[0]
    for test in (lambda t: typ(t) in DRIVES,
                 lambda t: kind(t) == "oscillator" and typ(t) != "input",
                 lambda t: typ(t) == "bidirectional" and ref(t) in bd.ic_nodes,
                 lambda t: _port(bd, ref(t)) == "module" and typ(t) != "input",
                 lambda t: _port(bd, ref(t)) == "connector" and typ(t) != "input",
                 lambda t: typ(t) in UNTYPED and ref(t) in bd.ic_nodes):
        for t in toks:
            if test(t):
                return t
    return None


def _port(bd, ref):
    """"connector" or "module" when ref is a port (haslam.excite.models.port_kind), else None."""
    port = getattr(bd, "port", None)
    if port is not None:
        return port.get(ref)
    k = bd.part_kind.get(ref, ("",))[0]
    return k if k in ("connector", "module") else None


def _offboard_loads(bd, net, drv):
    """A clock reaching a port pin (a connector: cable, next board; a module) drives a receiver there:
    CLOCK_C from the pin to the port's nearest ground pin, so its edge current returns through the
    copper to that pin. (An IC's pins already load the net: haslam.excite.models.)"""
    for t in bd.pads_of.get(net, []):
        ref = t.rsplit(".", 1)[0]
        if t == drv or not _port(bd, ref):
            continue
        g = _nearest_ground(bd, ref, t)
        if g is None:
            bd.assumptions.append(f"clk:{net}: {t} leaves the board with no ground pin beside it; its receiver is left out")
            continue
        bd.circuit.z(f"{t}:offboard", net, bd.net_of[g], _rlc(0, PKG_L, CLOCK_C), t, g, "in")


_nearest_ground = nearest_ground


def _sync_evidence(s, parts, intent):
    """A discrete companion's own R_on, never the gate driver's resistance."""
    from .beliefs import intent_value, lookup
    sw = s.get("switches")
    if s.get("integrated_switches") is not False or not isinstance(sw, dict) or sw.get("rectifier"):
        return None
    key = sw.get("low" if s.get("class") in HIGH_SIDE else "high")
    if not isinstance(key, str) or key == s.get("controller") or key not in parts:
        return None
    part = parts[key]
    ref = part["ref"]
    value = intent_value(intent, "parts", ref, "R_on_ohm")
    if value:
        if value[1] <= 0:
            raise ValueError(f"parts.{ref}.R_on_ohm must be positive")
        return value[0], f"parts.{ref}.R_on_ohm nominal"
    table = lookup(" ".join(str(part.get(k) or "") for k in ("value", "lib_id")), value=str(part.get("value") or ""))
    if "r_on_ohm" in table:
        return table["r_on_ohm"][0], f"{ref} part table nominal"
    return None


def _fet_pair(bd, s, uuid, loop_pins, meta, sync):
    """AC commutation, one driven channel and one conducting return channel.

    Require the topology and both sets of loop terminals to agree. Never
    infer a channel from the coexistence of FETs on a switch net alone.
    """
    switches = s.get("switches")
    if (s.get("integrated_switches") is not False or s.get("class") not in ("buck", "boost", "half_bridge")
            or s.get("topology") == "floating_buck" or not isinstance(switches, dict)
            or switches.get("rectifier")):
        return None
    ids = [switches.get(k) for k in ("high", "low")]
    if not all(isinstance(i, str) and i in uuid and i != s.get("controller") for i in ids):
        return None
    qh, ql = (uuid[i] for i in ids)
    sw, bus, gnd = meta["sw"], meta["bus"], meta["gnd"]
    if qh == ql or not all((sw, bus, gnd)) or len({sw, bus, gnd}) != 3:
        return None
    c = bd.circuit
    ends = {}
    for ref in (qh, ql):
        if bd.part_kind.get(ref, ("",))[0] != "transistor":
            return None
        groups = {}
        for n in loop_pins.get(ref, ()):
            t = f"{ref}.{n}"
            net = bd.net_of.get(t)
            if not net or re.fullmatch(r"G(?:ATE)?\d*", getattr(bd, "pin_fn", {}).get(t) or "", re.I):
                return None
            groups.setdefault(net, set()).add(t)
        if sw not in groups or len(groups) != 2:
            return None
        ends[ref] = {net: sorted(pins) for net, pins in groups.items()}
    if bus not in ends[qh]:
        return None
    ret, = ends[ql].keys() - {sw}
    if ret == bus:
        return None
    if ret != gnd:
        # The circuit already contains the physical sense resistor. Land
        # on the source side so the shunt is neither bypassed nor repeated.
        shunt = s.get("shunt") or switches.get("shunt")
        if not any(e.kind == "R" and {e.a, e.b} == {ret, gnd}
                   and (not shunt or e.name == uuid.get(shunt)) for e in c.elems):
            return None
    high = s["class"] in HIGH_SIDE
    driven, partner = (qh, ql) if high else (ql, qh)
    a, b = (bus, sw) if high else (sw, ret)
    u, v = (sw, ret) if high else (bus, sw)
    left, right = ends[partner][u], ends[partner][v]
    r, why = sync or (.05, "class prior")
    # Two-pad branches remain visible to lump_into (local copper solves).
    # Scale each parallel branch so extra pins do not lower package R or L.
    count = len(left) * len(right)
    existing = {e.name for e in c.elems}
    for pa in left:
        for pb in right:
            name = f"{partner}:sync:{pa}:{pb}"
            if name not in existing:
                c.z(name, u, v, _rl(count*r, count*PKG_L), pa, pb, "sync_on")

    def terminal(net):
        pins = ends[driven][net]
        if len(pins) == 1:
            return net, pins[0]
        # Drive all parallel package pins through one internal terminal.
        # The ideal-copper solve splits equally; lump_all retains each lead.
        node = f"{driven}:channel:{net}"
        for t in pins:
            name = f"{t}:channel"
            if name not in existing:
                c.z(name, net, node, _rl(PKG_R, PKG_L), t, None, "pkg")
        return node, None

    an, pa = terminal(a)
    bn, pb = terminal(b)
    bd.assumptions.append(f"{s['id']}: AC commutation through {partner}, {r:g} ohm ({why}), "
                          f"{PKG_L*1e9:g} nH package prior; symmetric parallel pins. "
                          "Assumes synchronous conduction, excludes dead time and gate dynamics.")
    return c.src(f"cell:{s['id']}", an, bn, pa=pa, pb=pb, ref=driven, **meta)


def _cell(bd, s, uuid, controller_value=None, *, sync=None):
    c = bd.circuit
    if "common_source_inductance" in (s.get("unmodelled") or []):
        bd.assumptions.append(f"{s['id']}: the FETs' common-source inductance (the gate-drive loop sharing each FET's "
                              f"source path) is not modelled; its switching edges are the cell's priors")
    sw, gnd, bus = s.get("sw"), s.get("gnd") or bd.ground, s.get("rail")
    ex = s.get("excite") or {}
    I, V = need(ex, "I", s["id"]), need(ex, "V", s["id"])
    t_sw = need(ex, "t_sw_ns", s["id"]) * 1e-9
    high = (s.get("class") or "") in HIGH_SIDE
    meta = dict(kind="cell", cell=s["id"], I=I, V=V, t_sw=t_sw, didt=I / t_sw, f_e=1 / (math.pi * t_sw),
                f_sw=need(ex, "f_sw_Hz", s["id"]), cls=s.get("class"), sw=sw, bus=bus, gnd=gnd)
    ctrl = uuid.get(s.get("controller"))
    if ctrl and s.get("integrated_inductor") and not sw and s.get("class")=="buck":
        # A sealed buck exposes its input bypass port, not an internal switch pad.
        nodes = bd.ic_nodes.get(ctrl,{})
        def port(net,node):
            if node is not None:
                return node,None
            return net,next((q for q in sorted(bd.pads_of.get(net,[]))
                             if q.rsplit(".",1)[0]==ctrl),None)
        a,pa = port(bus,nodes.get(bus))
        b,pb = port(gnd,nodes.get("g"))
        if (pa or a!=bus) and (pb or b!=gnd):
            bd.assumptions.append(f"{s['id']}: integrated magnetics, input-port response only. "
                                  "Internal loop, switch peak and winding are unobserved.")
            return c.src(f"cell:{s['id']}",a,b,pa=pa,pb=pb,external_port=True,**meta)
    # an integrated switch: the controller's SW pin(s) on the switch node. Not when the brief says the switches are
    # discrete (a half-bridge gate driver's HS pin sits on the switch node but carries no commutated current: taking
    # it for the switch drove the cell into the driver's supply pins, an island that never closes)
    if ctrl and ctrl in bd.ic_nodes and s.get("integrated_switches") is not False:
        swp = [t for t in bd.pads_of.get(sw, []) if t.startswith(ctrl + ".")]
        if swp:
            nodes = bd.ic_nodes[ctrl]
            if high:
                a, pa = nodes.get(bus), None
                if a is None:
                    # no internal node for the bus (its pin typed as neither supply nor power input): the switch's
                    # current enters at the controller's own pad on the bus. Driven at the bare net (no pad), it came
                    # from nowhere and the copper saw it open on every layout (pms67's MP2359, 1 A "with no way out")
                    a = bus
                    pa = next((t for t in sorted(bd.pads_of.get(bus, [])) if t.startswith(ctrl + ".")), None)
                    if pa is None:
                        bd.assumptions.append(f"{s['id']}: {ctrl} has no pad on the bus {bus}; cell not excited")
                        return None
                src = c.src(f"cell:{s['id']}", a, sw, pa=pa, pb=swp[0], **meta)
            else:
                ret = getattr(bd, "switch_returns", {}).get((ctrl, sw))
                src = c.src(f"cell:{s['id']}", sw, ret[1] if ret else nodes["g"], pa=swp[0], **meta)
            loop_refs = {uuid.get(u) for u, _ in s.get("loop") or []}
            rect = [r for r in loop_refs if r and r != ctrl and bd.part_kind.get(r, ("",))[0] in ("diode", "transistor")]
            if not rect:
                # synchronous: the other switch is inside the controller and conducts
                other = nodes["g"] if high else (nodes.get(bus) or bus)
                # the rectifier's far end: an internal node, or the bus net itself at the controller's own pin on
                # it (a net end without a pad would carry the cell's current into the net from nowhere)
                op_ = next((t for t in bd.pads_of.get(bus, []) if t.rsplit(".", 1)[0] == ctrl), None) \
                    if other == bus else None
                from .beliefs import lookup
                table = lookup(controller_value or "")
                r = table.get("r_sync_ohm",(.05,))[0]
                if s.get("bridge_leg") and "r_path_ohm" in table:
                    r = table["r_path_ohm"][0]/2
                c.z(f"{ctrl}:sync" + (f":{s['bridge_leg']}" if s.get("bridge_leg") else ""), sw if high else other, other if high else sw, _rl(r, PKG_L),
                    swp[0] if high else op_, op_ if high else swp[0], "sync_on")
                bd.assumptions.append(f"{s['id']}: no rectifier part in the loop; a synchronous switch inside {ctrl} conducts")
            return src
    # a discrete switch: the transistor in the loop between the switch node and the far net
    far = bus if high else gnd
    loop_pins = {}
    for u, pins in s.get("loop") or []:
        ref = uuid.get(u)
        if ref:
            loop_pins.setdefault(ref, []).extend(pins if isinstance(pins, list) else [pins])
    src = _fet_pair(bd, s, uuid, loop_pins, meta, sync)
    if src:
        return src
    switches = s.get("switches")
    driven = None
    if (s.get("integrated_switches") is False and isinstance(switches, dict)
            and s.get("class") in ("buck", "boost", "half_bridge")
            and s.get("topology") != "floating_buck"):
        key = switches.get("high" if high else "low")
        if isinstance(key, str) and bd.part_kind.get(uuid.get(key), ("",))[0] == "transistor":
            driven = uuid[key]
            if switches.get("low" if high else "high") and not switches.get("rectifier"):
                bd.assumptions.append(f"{s['id']}: complementary switch path unresolved; no AC channel added")
    for u, _ in s.get("loop") or []:
        ref = uuid.get(u)
        if driven and ref != driven:
            continue
        if ref and bd.part_kind.get(ref, ("",))[0] == "transistor":
            pa = next((t for t in bd.pads_of.get(sw, []) if t.startswith(ref + ".")), None)
            pb = next((t for t in bd.pads_of.get(far, []) if t.startswith(ref + ".")), None)
            if pa and not pb:
                # the switch's far terminal on another net: a current-sense resistor between a low-side FET's source and
                # ground (MAX1771, LTC3783, LT3754 boosts). The loop's own pin of the transistor that is not on the
                # switch node is the switch's far end; the commutated current runs on through the sense resistor
                pb = next((f"{ref}.{n}" for n in loop_pins.get(ref, [])
                           if f"{ref}.{n}" != pa and bd.net_of.get(f"{ref}.{n}") not in (None, sw)), None)
                if pb:
                    far_ = bd.net_of[pb]
                    a, b = (far_, sw) if high else (sw, far_)
                    return c.src(f"cell:{s['id']}", a, b, pa=pb if high else pa, pb=pa if high else pb, **meta)
            if pa and pb:
                a, b = (far, sw) if high else (sw, far)
                return c.src(f"cell:{s['id']}", a, b, pa=pb if high else pa, pb=pa if high else pb, **meta)
    bd.assumptions.append(f"{s['id']}: switch not found; cell not excited")
    return None
