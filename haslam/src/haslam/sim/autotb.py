# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A default testbench from the board and its brief, with no LLM (testbench.py format).

Every number the board does not state is an interval prior with its source; what cannot be known
becomes `*@unknown` (the test still runs and reports values, but cannot pass or fail). Tests:

- rail_dc:<net>    DC voltage at each load pin (between its supply and ground pins) with the loads
                   drawing the IC current prior; requirement: within 3% of the rail voltage (prior).
- rail_step:<net>  the same loads stepping from 20% to 100% in T_STEP, with the board's capacitors on
                   the rail; requirement: within 5% (prior). An ideal source: regulator response excluded.
- i2c:<net>        open-drain bus: the board's pull-up, routed copper and a pin capacitance per device;
                   30-70% rise time at each pin against 1000 / 300 / 120 ns (UM10204 modes).
- sw:<cell>        switch-node peak of a buck cell: complementary switches in the controller's place,
                   the inductor held at I_OUT, C_oss on the switch node; against 85% of the next standard
                   rating above 1.25 V_in (haslam.physics.priors.v_abs_rating).
- pair:<p>/<n>     delay from a driver pin to each other pin of a differential pair, and the skew.
"""
from __future__ import annotations

import math
import re

from haslam.circuit.resolve import need
from haslam.physics import priors as PR

from .ngspice import CELL_TRANSIENT
from .testbench import PDISS, Param, Require, Test, fmt

DROP_DC, DROP_STEP = 0.03, 0.05
I2C_MODES = (("standard", 1000e-9), ("fast", 300e-9), ("fast_plus", 120e-9))


def _safe(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")


def _probe(t, m, a, b):
    """`v(<node>)` for a single-ended probe, else a B-source probe node holding v(a) - v(b)
    (batch-mode .meas cannot read v(a,b))."""
    if b == "0":
        return f"v({a})"
    node = f"p_{m.lower()}"
    t.lines.append(f"B{m} {node} 0 V=v({a})-v({b})")
    return f"v({node})"


class _Ctx:
    def __init__(self, board, brief, design):
        self.b, self.brief, self.design = board, brief, design
        self.nets = brief.get("nets") or {}
        self.parts = brief.get("parts") or {}
        self.gnd = {n for n, r in self.nets.items() if (r or {}).get("role") == "ground"}
        self.by_uuid = {f.uuid: f for f in board.footprints}

    def kind(self, fp):
        return (self.parts.get(fp.uuid) or {}).get("kind") or ""

    def pins_on(self, fp, net):
        return [p.number for p in fp.pads if p.net == net]

    def gnd_pin(self, fp):
        g = [p.number for p in fp.pads if p.net in self.gnd]
        return f"<{fp.ref}.{g[0]}>" if g else "0"

    def gnd_nets(self):
        return sorted(self.gnd)


PASSIVE_KINDS = {"resistor", "capacitor", "inductor", "ferrite", "connector", "test_point", "mounting_hole",
                 "fiducial", "jumper", "switch", "diode", "tvs", "fuse", "crystal", "unknown", ""}
SERIES_KINDS = {"ferrite", "inductor", "resistor", "fuse", "jumper"}
SERIES_R_MAX = 1.0                 # ohm: a resistor this small in a supply is a link or a shunt, not a load
# loads whose supply current steps in nanoseconds: logic, processors, interfaces, and unclassified ICs;
# analog and power parts (op-amps, converters, audio, sensors, references) draw at audio or slower rates
STEP_SUBTYPES = {None, "", "mcu", "fpga", "memory", "logic", "interface", "phy", "usb", "ethernet", "clock",
                 "oscillator", "module"}
IC_KINDS = {"ic", "module"}


def _series_parts(c):
    """{footprint uuid: (net a, net b)} of two-terminal series parts that can carry a supply onward:
    ferrites, fuses, jumpers, inductors that are not a converter's, resistors up to SERIES_R_MAX."""
    conv_l = {s.get("inductor") for s in c.brief.get("structures") or [] if s.get("kind") == "commutation_cell"}
    dv = {p.ref: p for p in c.design.parts}
    out = {}
    for fp in c.b.footprints:
        k = c.kind(fp)
        if k not in SERIES_KINDS or fp.uuid in conv_l:
            continue
        nets = sorted({p.net for p in fp.pads if p.net})
        if len(nets) != 2:
            continue
        if k == "resistor" and not (fp.ref in dv and dv[fp.ref].value <= SERIES_R_MAX):
            continue
        out[fp.uuid] = tuple(nets)
    return out


def _has_load(c, net):
    return any(c.kind(fp) not in PASSIVE_KINDS and c.pins_on(fp, net) for fp in c.b.footprints)


def rail_trees(c):
    """Supply trees: {root rail: dict(nets=[root first], series=[footprints], source=footprint or None)}.
    A rail's tree is its root (followed up through series parts) and every net fed from the tree through
    a series part that is a rail or has a load (so supplies the brief did not name are still found)."""
    series = _series_parts(c)
    rails = [n for n, r in c.nets.items() if (r or {}).get("role") == "rail"]
    roots = {}
    for n in rails:
        sfp, skind, chain, _ = _root(c, n)
        roots.setdefault(chain[-1], dict(source=sfp, source_kind=skind))
    trees = {}
    for root, info in roots.items():
        nets, parts = [root], []
        grew = True
        while grew:
            grew = False
            for u, (a, b) in series.items():
                if (a in nets) == (b in nets):
                    continue
                far = b if a in nets else a
                role = (c.nets.get(far) or {}).get("role")
                if far in c.gnd or role in ("ground", "switch_node"):
                    continue
                if role == "rail" or _has_load(c, far):
                    nets.append(far)
                    parts.append(c.by_uuid[u])
                    grew = True
        trees[root] = dict(nets=nets, series=parts, **info)
    # a rail that is itself inside a larger tree is not a root of its own
    inner = {n for r, tr in trees.items() for n in tr["nets"][1:]}
    return {r: tr for r, tr in trees.items() if r not in inner}


def _root(c, net):
    """Follow a derived rail up through series parts (ferrite, inductor, resistor, fuse) to the rail
    whose source is not one: (source footprint, source kind, [nets on the way], [series parts])."""
    nets, series = [net], []
    while True:
        src = ((c.nets.get(nets[-1]) or {}).get("source") or {})
        sfp = c.by_uuid.get(src.get("part")) if src.get("part") else None
        if sfp is None or c.kind(sfp) not in SERIES_KINDS or len(series) > 4:
            return sfp, src.get("kind"), nets, series
        up = [p.net for p in sfp.pads if p.net and p.net != nets[-1]]
        if len(up) != 1 or (c.nets.get(up[0]) or {}).get("role") != "rail" or up[0] in nets:
            return sfp, src.get("kind"), nets, series
        series.append(sfp)
        nets.append(up[0])


def _nearest_gnd(c, fp, pin):
    """The ground pad of fp nearest its pad `pin` (an IC's supply current returns at its closest
    ground pin), as a token; '0' when the part has none."""
    from haslam.board import transform
    sp = next((p for p in fp.pads if p.number == pin), None)
    gs = [p for p in fp.pads if p.net in c.gnd]
    if not gs or sp is None:
        return "0"
    x0, y0 = transform.pad_xy(fp, sp)
    best = min(gs, key=lambda p: (transform.pad_xy(fp, p)[0] - x0) ** 2 + (transform.pad_xy(fp, p)[1] - y0) ** 2)
    return f"<{fp.ref}.{best.number}>"


def _resistive(c, tree, gnd):
    """Resistor loads on a tree: (nets the test must include: dividers (the far net also has a resistor
    to ground; active pins there are inputs) and passive filters; pull-ups: [(resistor ref, tree pin
    key, far net, ohm)] into a line an active pin drives, counted at their worst case V / R)."""
    passive_nets, pullups = set(), []
    for p in c.design.parts:
        if p.kind != "R":
            continue
        nets = [c.design.pin_net.get(k) for k in p.pins]
        on = [i for i, n in enumerate(nets) if n in tree]
        if len(on) != 1:
            continue
        other = nets[1 - on[0]]
        if other in gnd or other in tree:
            continue
        pads = [(fp, q) for fp in c.b.footprints for q in fp.pads if q.net == other]
        to_gnd = any(q.kind == "R" and other in ns and any(n in gnd for n in ns)
                     for q in c.design.parts for ns in ([c.design.pin_net.get(k) for k in q.pins],))
        if to_gnd or all(c.kind(fp) in ("resistor", "capacitor") for fp, _ in pads):
            passive_nets.add(other)       # a divider or filter (active pins there are inputs): simulate it
        else:
            pullups.append((p.ref, p.pins[on[0]], other, p.value))
    return passive_nets, pullups


def rail_tests(c, root, tree):
    v = (c.nets.get(root) or {}).get("volts")
    v_assumed = ((c.nets.get(root) or {}).get("volts_assumed") or {}).get("fact")   # haslam.circuit.resolve
    sfp, skind, nets = tree["source"], tree.get("source_kind"), tree["nets"]
    series_ids = {f.uuid for f in tree["series"]}
    out = []
    loads = []
    for fp in c.b.footprints:
        if (sfp is not None and fp.uuid == sfp.uuid) or fp.uuid in series_ids or c.kind(fp) in PASSIVE_KINDS:
            continue
        ps = [(n, pn) for n in nets for pn in c.pins_on(fp, n)]
        if ps:
            loads.append((fp, ps))
    passive_nets, pullups = _resistive(c, set(nets), c.gnd)
    for kind in ("rail_dc", "rail_step"):
        t = Test(id=f"{kind}:{root}", kind=kind, nets=nets + sorted(passive_nets) + c.gnd_nets(), extract="power")
        if tree["series"]:
            t.notes.append("supply tree: " + root + " -> " + ", ".join(
                f"{n} (via {f.ref})" for n, f in zip(nets[1:], tree["series"])))
        if v is None or v_assumed:
            t.unknown.append("rail voltage not stated (no voltage in its name or parts); values are reported, not judged"
                             + (f"; the brief assumed {v:g} V: state {v_assumed}" if v_assumed else ""))
        if sfp is None:
            t.unknown.append("no source found for this rail")
            out.append(t)
            continue
        if not loads and not pullups:
            t.unknown.append("nothing draws from this supply tree")
            out.append(t)
            continue
        V = v if v is not None else 1.0
        sp = c.pins_on(sfp, root)
        t.notes.append(f"source {sfp.ref} ({skind or 'unknown kind'}, inferred) as an ideal {fmt(V)} V "
                       f"source at pin {sp[0]}")
        t.params["SCALE"] = Param("SCALE", 1.0, 0.2, 2.0, 'prior:"load current x0.2 to x2 of the IC prior"')
        t.lines.append(".param SCALE=1")
        if kind == "rail_step":
            t.params["T_STEP"] = Param("T_STEP", 5e-9, 1e-9, 20e-9, 'prior:"digital load step edge"')
            t.lines.append(".param T_STEP=5n")
        t.lines.append(f"Vsrc <{sfp.ref}.{sp[0]}> {c.gnd_pin(sfp)} DC {fmt(V)}")
        meas = []
        conv = {s.get("controller"): s for s in c.brief.get("structures") or []
                if s.get("kind") == "commutation_cell" and s.get("rail") in nets}
        for fp, ps in loads:
            sub = (c.parts.get(fp.uuid) or {}).get("subtype")
            if fp.uuid in conv:
                iout = need(conv[fp.uuid].get("excite"), "I", conv[fp.uuid].get("id"))
                itot = 0.5 * iout
                t.notes.append(f"{fp.ref}: converter input, {fmt(itot)} A prior (I_out {fmt(iout)} A x duty 0.5)")
            else:
                itot = PR.ic_current_prior(len(fp.pads))
                t.notes.append(f"{fp.ref} ({c.kind(fp)}{', ' + sub if sub else ''}): {fmt(itot)} A prior "
                               f"({len(fp.pads)} pins) over {len(ps)} supply pin(s)")
            per = itot / len(ps)
            is_ic = c.kind(fp) in IC_KINDS
            steps = is_ic and sub in STEP_SUBTYPES and fp.uuid not in conv
            if kind == "rail_step" and not steps:
                t.notes.append(f"{fp.ref} held at its DC current (it does not step in nanoseconds)")
            if not is_ic:
                t.notes.append(f"{fp.ref}: current returned at the reference, not through a pin of the part "
                               "(which pin returns it is not known)")
            for n, pn in ps:
                gp = _nearest_gnd(c, fp, pn) if is_ic else "0"
                nm = _safe(f"I_{fp.ref}_{pn}")
                if kind == "rail_dc" or not steps:
                    t.lines.append(f"{nm} <{fp.ref}.{pn}> {gp} DC {{{fmt(per)}*SCALE}}")
                else:
                    lo, hi = f"{{{fmt(0.2 * per)}*SCALE}}", f"{{{fmt(per)}*SCALE}}"
                    t.lines.append(f"{nm} <{fp.ref}.{pn}> {gp} PULSE({lo} {hi} 1u {{T_STEP}} {{T_STEP}} 1u 4u)")
                m = _safe(f"v_{fp.ref}_{pn}")
                meas.append((m, _probe(t, m, f"<{fp.ref}.{pn}>", gp), (c.nets.get(n) or {}).get("volts") or v))
        for ref, pin, other, r in pullups:
            vr = (c.nets.get(c.design.pin_net.get(pin)) or {}).get("volts") or V
            t.exclude.append(ref)
            t.lines.append(f"I_{_safe(ref)}_pullup <{pin.split(':', 1)[1]}> 0 DC {fmt(vr / max(r, 1e-3))}")
            t.notes.append(f"{ref} {fmt(r)} ohm into {other}: counted at its worst case, {fmt(vr / max(r, 1e-3))} A "
                           "with that line held low")
        if kind == "rail_dc":
            t.lines.append(".tran 10n 2u")
            for m, probe, _ in meas:
                t.lines.append(f".meas tran {m} MIN {probe} from=1u to=2u")
        else:
            t.lines.append(".tran 0.2n 2.5u")
            for m, probe, _ in meas:
                t.lines.append(f".meas tran {m} MIN {probe} from=0.9u to=2.5u")
        lim = DROP_DC if kind == "rail_dc" else DROP_STEP
        for m, _, vn in meas:
            if vn is not None and v is not None:
                t.requires.append(Require(m, ">=", (1 - lim) * vn, f'prior:"within {lim:.0%} of {fmt(vn)} V"'))
            else:
                t.info.append(m)
        out.append(t)
    return out


SERIES_SIGNAL_R_MAX = 100.0       # ohm: a series resistor in a bus line (22-33 ohm damping, ESD), not a pull-up


def _bus_nets(c, net):
    """A bus line and the nets beyond its small series resistors (devices behind damping resistors)."""
    nets = [net]
    grew = True
    while grew:
        grew = False
        for p in c.design.parts:
            if p.kind != "R" or p.value > SERIES_SIGNAL_R_MAX:
                continue
            ns = [c.design.pin_net.get(k) for k in p.pins]
            if (ns[0] in nets) == (ns[1] in nets):
                continue
            far = ns[1] if ns[0] in nets else ns[0]
            role = (c.nets.get(far) or {}).get("role")
            if far in c.gnd or role in ("rail", "ground"):
                continue
            nets.append(far)
            grew = True
    return nets


def i2c_tests(c):
    out = []
    done = set()
    for net, r in c.nets.items():
        if (r or {}).get("subrole") != "i2c" or net in done:
            continue
        line = _bus_nets(c, net)
        done.update(line)
        t = Test(id=f"i2c:{net}", kind="i2c", nets=line + c.gnd_nets())
        if len(line) > 1:
            t.notes.append("bus line through series resistors: " + ", ".join(line))
        pull = None
        for p in c.design.parts:
            if p.kind != "R":
                continue
            nets = [c.design.pin_net.get(k) for k in p.pins]
            on = [n for n in nets if n in line]
            if len(on) == 1:
                other = nets[1 - nets.index(on[0])]
                ov = (c.nets.get(other) or {}).get("volts")
                if (c.nets.get(other) or {}).get("role") == "rail" and ov:
                    pull = (p, other, ov)
                    break
        bus = []
        for fp in c.b.footprints:
            if c.kind(fp) in ("ic", "module", "connector"):
                for n in line:
                    for pn in c.pins_on(fp, n):
                        bus.append((fp, pn))
        if len(bus) < 1:
            t.unknown.append("no device pins on the bus")
            out.append(t)
            continue
        t.params["C_PIN"] = Param("C_PIN", 5e-12, 3e-12, 10e-12, 'prior:"UM10204 allows up to 10 pF per pin"')
        t.lines.append(".param C_PIN=5p")
        if pull is None:
            # off-board pull-up: a known 1 kohm at the connector pin measures the bus capacitance,
            # which gives the largest pull-up each mode allows (capability)
            t.unknown.append("no pull-up on this board (internal or off-board): rise time not judged; "
                             "bus capacitance and the largest pull-up per mode are reported")
            at = next(((fp, pn) for fp, pn in bus if c.kind(fp) == "connector"), bus[0])
            t.notes.append(f"probe pull-up 1 kohm to 1 V at {at[0].ref} pin {at[1]}")
            t.lines.append("Vpu vpu 0 DC 1")
            t.lines.append(f"Rpu vpu <{at[0].ref}.{at[1]}> 1k")
            V = 1.0
        else:
            p, rail, V = pull
            t.notes.append(f"pull-up {p.ref} {fmt(p.value)} ohm to {rail} ({fmt(V)} V, from its name)")
            t.lines.append(f"Vpu <{rail}> 0 DC {fmt(V)}")
        dfp, dp = bus[0]
        t.notes.append(f"driver: {dfp.ref} pin {dp} (open drain, 100 kHz)")
        t.lines.append(".model swod sw vt=0.5 vh=0.1 ron=30 roff=1e9")
        t.lines.append(f"Sdrv <{dfp.ref}.{dp}> {c.gnd_pin(dfp)} ctl 0 swod")
        t.lines.append("Vctl ctl 0 PULSE(1 0 0 5n 5n 5u 10u)")
        meas = []
        for k, (fp, pn) in enumerate(bus):
            t.lines.append(f"Cpin{k} <{fp.ref}.{pn}> {c.gnd_pin(fp)} {{C_PIN}}")
            m = _safe(f"tr_{fp.ref}_{pn}")
            meas.append(m)
            t.lines.append(f".meas tran {m} TRIG v(<{fp.ref}.{pn}>) VAL={fmt(0.3 * V)} RISE=2 "
                           f"TARG v(<{fp.ref}.{pn}>) VAL={fmt(0.7 * V)} RISE=2")
        t.lines.append(".tran 2n 25u")
        if pull is None:
            t.info.extend(meas)
        else:
            for m in meas:
                t.requires.append(Require(m, "<=", 300e-9, 'prior:"Fast-mode (400 kHz) assumed; UM10204 t_r <= 300 ns"'))
        out.append(t)
    return out


# switching cells ----------------------------------------------------------------------------------------
# A switch whose resistance sweeps from Ron to Roff (log-linear) as its control goes 0 -> 1 in T_SW, so the
# circuit sees a real edge rate; a body diode across each switch (dead time); a Schottky rectifier model.
CELL_MODELS = [
    ".subckt haslam_sw d s ctl ron=0.05 roff=1e6",
    "Bsw d s I={v(d,s)/exp(ln(ron)*max(min(v(ctl),1),0)+ln(roff)*(1-max(min(v(ctl),1),0)))}",
    ".ends",
    ".model haslam_body d is=1e-9 n=1.5 rs=0.02 cjo=50p tt=10n",
    ".model haslam_schottky d is=1e-5 n=1.05 rs=0.05 cjo=100p",
]
# class -> (bus+ field, sw current direction: +1 out of the node (buck, bridge phase), -1 into it (boost))
CELL_TOPOLOGY = {"buck": ("rail", +1), "boost": ("rail", -1), "half_bridge": ("rail", +1), "bridge_driver": ("rail", +1)}


def _ext_source(t, name, pin_token, gnd_token, volts):
    """An off-board supply or load: an ideal source behind 1 uH (damped by 0.2 ohm across it) and
    10 mOhm, so the board's own capacitors carry the high-frequency current, as on the bench, and the
    connection does not ring with them."""
    t.lines.append(f"V{name} x{name.lower()} 0 DC {fmt(volts)}")
    t.lines.append(f"L{name} x{name.lower()} y{name.lower()} 1u")
    t.lines.append(f"R{name}d x{name.lower()} y{name.lower()} 0.2")
    t.lines.append(f"R{name} y{name.lower()} {pin_token} 10m")
    if gnd_token != "0":
        t.lines.append(f"R{name}g {gnd_token} 0 1m")
    return f"V{name}", f"x{name.lower()}"


# pin functions that carry a cell's current, best first (an enable tied to the input carries none)
POWER_PIN = re.compile(r"^(P?VIN|VM|VBB|VS|P?VCC|VDD|SW\w*|LX\w*|PH\w*|\w*OUT\w*|P?GND|VSS|EP|PAD)$", re.I)


def _power_pins(fp, net):
    """Pins of fp on net, the ones that carry power first: power pin types, then power pin names."""
    pads = [p for p in fp.pads if p.net == net]
    return [p.number for p in sorted(pads, key=lambda p: (not p.pintype.startswith("power"),
                                                            not POWER_PIN.match(p.pinfunction or "")))]


def _elem_pins(c, fp, a, b):
    """(pin on net a, pin on net b) of a switching element, or None."""
    if fp is None:
        return None
    pa, pb = _power_pins(fp, a), _power_pins(fp, b)
    return (pa[0], pb[0]) if pa and pb else None


# switching frequency when the brief has none: (typ, lo, hi, why), by controller subtype, else class
R_OSS = 0.05                       # ohm: C_oss loss, low end of 0.05-1 (peak 10% lower at 1, loss unchanged)
LOOP_LINK = "Vloop"                # the cell's series insertion point in its commutation loop
F_SIM_MIN = 3e5                    # Hz: the slowest simulated switching (see cell_tests)
LOOP_F = 1e6                       # Hz: the loop's capacitors are shorted, so Z = R + j w L at any frequency


def _loop_test(c, s, swn, bus, gnd, high, low):
    """The cell's commutation loop: high element, bus copper, the capacitors across the bus (each
    shorted to its ESR and ESL), ground copper, low element, switch-node copper. The source takes
    the high element's place and the low one is shorted (the switches' own package inductance is
    not in it). It sets the switch-node ring and the cell's field whatever the switches are, so it
    is judged without a model of them. high, low: ((footprint, kind), (pin a, pin b))."""
    t = Test(id=f"loop:{s.get('id')}:{swn}", kind="loop", extract="power",
             nets=sorted({bus, swn} | set(c.gnd_nets())), structure=s.get("id") or "")
    caps = [p for p in c.design.parts if p.kind == "C"
            and {c.design.pin_net.get(k) for k in p.pins} == {bus, gnd}]
    if not caps:
        t.unknown.append(f"no capacitor across {bus} and {gnd}")
        return t
    (hf, _), (hb, hs) = high
    (lf, _), (ls, lg) = low
    h_bus, h_sw, l_sw, l_gnd = f"<{hf.ref}.{hb}>", f"<{hf.ref}.{hs}>", f"<{lf.ref}.{ls}>", f"<{lf.ref}.{lg}>"
    t.notes.append(f"{h_sw[1:-1]} -> {h_bus[1:-1]} -> {', '.join(p.ref for p in caps)} -> {l_gnd[1:-1]} -> "
                   f"{l_sw[1:-1]} (shorted) -> {h_sw[1:-1]}")
    for p in caps:
        t.exclude.append(p.ref)
        a, b = (f"<{k[4:]}>" for k in p.pins)
        t.lines.append(f"Lq{p.ref} {a} q{p.ref.lower()} {fmt(max(p.esl, 1e-12))}")
        t.lines.append(f"Rq{p.ref} q{p.ref.lower()} {b} {fmt(max(p.esr, 1e-4))}")
    t.lines.append(f"Rql {l_sw} {l_gnd} 1e-4")
    # a current of 1e9/w at -90 degrees: the real part of the voltage it makes is the inductance in nH
    t.lines.append(f"Iq {h_sw} {h_bus} AC {1e9 / (2 * math.pi * LOOP_F):.6g} -90")
    pr = _probe(t, "zq", h_bus, h_sw)
    t.lines.append(f".ac lin 3 {fmt(0.9 * LOOP_F)} {fmt(1.1 * LOOP_F)}")
    t.lines.append(f".meas ac loop_nH FIND {pr} AT={fmt(LOOP_F)}")
    t.info.append("loop_nH")
    return t


def cell_tests(c):
    """One test per switch node of every commutation cell the brief found (buck, boost, half-bridge
    and motor-driver phases): switch-node peak and undershoot, and the dissipation of the whole cell,
    whose routed-minus-ideal difference is the layout's power loss."""
    out = []
    for s in c.brief.get("structures") or []:
        if s.get("kind") != "commutation_cell":
            continue
        cls = s.get("class") or "unknown"
        ctrl = c.by_uuid.get(s.get("controller"))
        sw_ = s.get("switches") or {}
        hi_fp = c.by_uuid.get(sw_.get("high")) or ctrl
        lo_fp = c.by_uuid.get(sw_.get("low"))
        rect = c.by_uuid.get(sw_.get("rectifier"))
        bus, gnd = s.get("rail"), s.get("gnd")
        for swn in (s.get("sw_nets") or [s.get("sw")]):
            if not swn:
                continue
            t = Test(id=f"{s.get('id')}:{swn}", kind="cell", extract="power", structure=s.get("id") or "")
            t.nets = sorted({n for n in (bus, swn, s.get("vin"), s.get("vout")) if n}) + c.gnd_nets()
            if cls not in CELL_TOPOLOGY:
                t.unknown.append(f"class {cls}: no stand-in")
                out.append(t)
                continue
            if not bus or not gnd:
                t.unknown.append("bus rail or ground not identified")
                out.append(t)
                continue
            direction = CELL_TOPOLOGY[cls][1]
            # elements: the high one spans bus -> node, the low one node -> ground
            if cls == "boost":
                high = (rect, "diode") if rect is not None else (hi_fp, "switch")
                low = (lo_fp or ctrl, "switch")
            else:
                high = (hi_fp, "switch")
                low = (rect, "diode") if rect is not None else (lo_fp or ctrl, "switch")
            hp = _elem_pins(c, high[0], bus, swn)
            lp = _elem_pins(c, low[0], swn, gnd)
            if hp is None or lp is None:
                t.unknown.append(f"switching elements not found on {bus} -> {swn} -> {gnd}")
                out.append(t)
                continue
            out.append(_loop_test(c, s, swn, bus, gnd, (high, hp), (low, lp)))
            vbus = need(c.nets.get(bus) or {}, "volts", bus)
            va = ((c.nets.get(bus) or {}).get("volts_assumed") or {}).get("fact")
            if va:
                # the brief assumed the bus voltage (haslam.circuit.resolve): the test cannot judge on an assumption
                t.unknown.append(f"{bus}: voltage not identified (the brief assumed {abs(vbus):g} V: state {va})")
                out.append(t)
                continue
            # the stand-in's switches, body diodes and rectifier are placed by their roles in positive polarity
            # (bus -> node -> ground), so a negative-bus cell is simulated as its mirror image at |V|: its ring
            # and loss magnitudes are the same (driven at -V, the low body diode would conduct from ground)
            if vbus < 0:
                t.notes.append(f"{bus} is {fmt(vbus)} V: simulated as its mirror image at {fmt(-vbus)} V")
            vbus = abs(vbus)
            ex = s.get("excite") or {}
            basis = "; ".join(ex.get("basis") or [])
            fsw = need(ex, "f_sw_Hz", s.get("id"))
            tsw = need(ex, "t_sw_ns", s.get("id")) * 1e-9
            iout = need(ex, "I", s.get("id"))
            t.notes.append(f"{cls}: {high[0].ref} {high[1]} {bus}->{swn}, {low[0].ref} {low[1]} {swn}->{gnd}; brief: {basis}")
            fa = (ex.get("assumed") or {}).get("f_sw_Hz")
            if fa and fa["source"] == "prior":       # the brief's class prior (haslam.circuit.resolve): its range
                t.params["F_SW"] = Param("F_SW", fsw, *fa["interval"], f'prior:"{fa["basis"][:80]}"')
            else:
                t.params["F_SW"] = Param("F_SW", fsw, 0.8 * fsw, 1.2 * fsw, f'inferred:"{fmt(fsw)} Hz from the brief, +-20%"')
            t.params["I_OUT"] = Param("I_OUT", iout, 0.2 * iout, iout, f'inferred:"0.2 to 1 x {fmt(iout)} A ({basis[:80]})"')
            t.params["T_SW"] = Param("T_SW", tsw, 0.5 * tsw, 2.0 * tsw, f'inferred:"switch edge {fmt(tsw)} s x0.5 to x2"')
            t.lines += [f".param {n}={fmt(p.typ)}" for n, p in t.params.items()]
            # simulated at F_SIM >= F_SIM_MIN: with the winding a constant current, a period's loss is the
            # conduction (independent of frequency) plus the edges' energy, so a low PWM frequency needs no
            # millisecond run; the edge energy is scaled to F_SW afterwards. Peaks are per edge.
            t.lines += [".param D=0.5", ".param DT={max(5e-9,2*T_SW)}", f".param F_SIM={{max(F_SW,{F_SIM_MIN:g})}}",
                        "Bkfsw haslam_fsw 0 V={F_SW}", "Bkfsim haslam_fsim 0 V={F_SIM}"] + CELL_MODELS
            vtok = f"<{high[0].ref}.{hp[0]}>"
            gtok = f"<{low[0].ref}.{lp[1]}>"
            ntok_h, ntok_l = f"<{high[0].ref}.{hp[1]}>", f"<{low[0].ref}.{lp[0]}>"
            # off-board: the bus supply (boost: the held output), and the far end of the inductor
            bsrc = ((c.nets.get(bus) or {}).get("source") or {}).get("part")
            bfp = c.by_uuid.get(bsrc) if cls != "boost" else None
            at = f"<{bfp.ref}.{c.pins_on(bfp, bus)[0]}>" if bfp is not None and c.pins_on(bfp, bus) else vtok
            _ext_source(t, "BUS", at, "0", vbus)
            far_net = s.get("vout") if cls == "buck" else s.get("vin") if cls == "boost" else None
            far_v = (c.nets.get(far_net) or {}).get("volts") if far_net else None
            far_v = abs(far_v) if far_v is not None else None         # in the mirror image too
            if far_v is None:
                far_v = vbus * 0.5
                t.notes.append(f"far end of the inductor or winding held at {fmt(far_v)} V (half the bus: not identified)")
            ind = c.by_uuid.get(s.get("inductor"))
            if ind is not None and cls in ("buck", "boost"):
                t.exclude.append(ind.ref)
                ip = c.pins_on(ind, swn)
                itok = f"<{ind.ref}.{ip[0]}>" if ip else ntok_l
            else:
                itok = ntok_l
            _ext_source(t, "FAR", "far", "0", far_v)
            if direction > 0:
                t.lines.append(f"Iload {itok} far DC {{I_OUT}}")
            else:
                t.lines.append(f"Iload far {itok} DC {{I_OUT}}")
            # switches with their output capacitance, body diodes, rectifier; each through a 0 V source
            # so the loss sums v * i (re-evaluating the switch law there stalls the solver at its clamps)
            t.lines.append("Vhs hs 0 PULSE(0 1 {DT} {T_SW} {T_SW} {D/F_SIM-2*DT} {1/F_SIM})")
            t.lines.append("Vls ls 0 PULSE(1 0 0 {T_SW} {T_SW} {D/F_SIM} {1/F_SIM})")
            loss = [PDISS]
            # the loop's insertion point: the high element reaches the bus through Vloop, a 0 V link that
            # haslam.sim.budget replaces with a series inductance to find the loop's budget
            t.lines.append(f"{LOOP_LINK} {vtok} haslam_hb 0")
            for (fp, what), (pa, pb), ctl, tag in ((high, hp, "hs", "h"), (low, lp, "ls", "l")):
                a_, b_ = f"<{fp.ref}.{pa}>", f"<{fp.ref}.{pb}>"
                if tag == "h":
                    a_ = "haslam_hb"
                diodes = []
                if what == "diode":
                    # conducts when the switch opposite is off: anode at the lower potential side
                    diodes.append((f"Dr{tag}", b_, a_, "haslam_schottky"))
                else:
                    t.lines.append(f"X{tag} {a_} x{tag}k {ctl} haslam_sw")
                    t.lines.append(f"VX{tag}s x{tag}k {b_} 0")
                    loss.append(f"(v({a_})-v({b_}))*i(VX{tag}s)")
                    diodes.append((f"Db{tag}", b_, a_, "haslam_body"))
                for name, an, ca, model in diodes:
                    t.lines.append(f"{name} {an} {name.lower()}k {model}")
                    t.lines.append(f"V{name}s {name.lower()}k {ca} 0")
                    loss.append(f"(v({an})-v({ca}))*i(V{name}s)")
                # C_oss charges through the switch's spreading resistance (its hysteresis loss): real and
                # what damps the ring; R_OSS at the low end of its range keeps the peak an upper bound
                t.lines.append(f"Coss{tag} {a_} haslam_c{tag} 100p")
                t.lines.append(f"Ross{tag} haslam_c{tag} {b_} {R_OSS:g}")
            sw_probe = _probe(t, "vsw", ntok_l, gtok)
            # dissipation in the cell: switches, diodes, and the board's copper, resistors and capacitor
            # ESR (an off-board source's delivered power would also count energy still being stored in
            # the bus capacitors while the input filter settles, which takes far longer than the run)
            # the step bounds the solver's everywhere: error control alone read the ring's peak 6% low
            t.lines += [CELL_TRANSIENT, ".tran {min(T_SW/20,2.5e-10)} {12/F_SIM}"]
            # Batch .meas would implicitly run .tran a second time. Measure everything from
            # the same waveform, then quit before batch mode regains control.
            window = "from=$&haslam_t0 to=$&haslam_t1"
            # the loss from the converged waveforms, after the run: as a probe node, the v * i sum stalls
            # the solver ("timestep too small" at that node) on circuits that converge without it
            # conduction: the loss on the settled middles of the on and off intervals of period 10, time
            # weighted; e_sw: the rest of a period's energy, the edges and their rings
            t.lines += [".control", "run", "let haslam_t1 = time[length(time)-1]", "let haslam_t0 = haslam_t1*8/12",
                        f"meas tran vsw_max MAX {sw_probe} {window}",
                        f"meas tran vsw_min MIN {sw_probe} {window}",
                        f"meas tran v_far AVG v(far) {window}",
                        f"let ploss = {' + '.join(loss)}", f"meas tran haslam_psim AVG ploss {window}",
                        "meas tran haslam_tr WHEN v(hs)=0.5 RISE=10", "meas tran haslam_tf WHEN v(hs)=0.5 FALL=10",
                        "meas tran haslam_tr2 WHEN v(hs)=0.5 RISE=11",
                        "let haslam_mon = (haslam_tr+haslam_tf)/2", "let haslam_moff = (haslam_tf+haslam_tr2)/2",
                        "meas tran haslam_pon FIND ploss AT=$&haslam_mon", "meas tran haslam_poff FIND ploss AT=$&haslam_moff",
                        "let p_cond = (haslam_pon*(haslam_tf-haslam_tr)+haslam_poff*(haslam_tr2-haslam_tf))/(haslam_tr2-haslam_tr)",
                        "let e_sw = (haslam_psim-p_cond)/v(haslam_fsim)[0]",
                        "let p_loss = p_cond+e_sw*v(haslam_fsw)[0]",
                        "print p_loss p_cond e_sw",
                        # Decimal .tran and the vector expression can differ by a few ulps.
                        f"if abs(haslam_t1*v(haslam_fsim)[0]-12) le {8 * math.ulp(12.0):g}",
                        "echo haslam_cell_complete", "end",
                        "quit", ".endc"]
            rating = PR.v_abs_rating(vbus)
            t.requires.append(Require("vsw_max", "<=", 0.85 * rating,
                                      f'prior:"85% of {fmt(rating)} V, the next standard rating above 1.25 x {fmt(vbus)} V"'))
            t.info += ["vsw_min", "p_loss", "p_cond", "e_sw", "v_far"]
            out.append(t)
    return out


def pair_tests(c):
    out = []
    for dp in c.brief.get("diff_pairs") or []:
        pn, nn = dp.get("p"), dp.get("n")
        t = Test(id=f"pair:{pn}/{nn}", kind="pair", nets=[pn, nn] + c.gnd_nets())
        drv, rcv = {}, {}
        for net in (pn, nn):
            pins = [(fp, p) for fp in c.b.footprints for p in c.pins_on(fp, net)]
            conn = [x for x in pins if c.kind(x[0]) == "connector"]
            d = (conn or pins or [None])[0]
            if d is None or len(pins) < 2:
                t.unknown.append(f"{net}: fewer than two pins")
                break
            drv[net] = d
            rcv[net] = [x for x in pins if x != d]
        if t.unknown:
            out.append(t)
            continue
        t.notes.append(f"interface {dp.get('interface') or 'unknown'}; driver at the connector pin when there is one")
        t.params["T_R"] = Param("T_R", 200e-12, 50e-12, 1e-9, 'prior:"driver edge"')
        t.lines.append(".param T_R=200p")
        meas = []
        for k, net in enumerate((pn, nn)):
            fp, p = drv[net]
            t.lines.append(f"Vd{k} s{k} 0 PULSE(0 1 1n {{T_R}} {{T_R}} 20n 40n)")
            t.lines.append(f"Rd{k} s{k} <{fp.ref}.{p}> 50")
            for j, (rf, rp) in enumerate(rcv[net]):
                t.lines.append(f"Cr{k}_{j} <{rf.ref}.{rp}> {c.gnd_pin(rf)} 2p")
                m = _safe(f"td{k}_{rf.ref}_{rp}")          # td0: P, td1: N (net names may differ only in +/-)
                meas.append(m)
                t.lines.append(f".meas tran {m} TRIG v(s{k}) VAL=0.5 RISE=1 TARG v(<{rf.ref}.{rp}>) VAL=0.5 RISE=1")
        t.lines.append(".tran 2p 12n")
        t.info.extend(meas)
        out.append(t)
    return out


def generate(board, brief, design):
    c = _Ctx(board, brief, design)
    tests = []
    for root, tree in rail_trees(c).items():
        tests += rail_tests(c, root, tree)
    tests += i2c_tests(c)
    tests += cell_tests(c)
    tests += pair_tests(c)
    return tests
