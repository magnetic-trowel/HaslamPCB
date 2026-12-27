# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Signed copper injections for a single-path asynchronous boost in CCM."""
import math

from haslam.circuit.netlist import Netlist
from haslam.circuit.roles import classify_part, diode_side


def _one(items, role):
    items = list(items)
    if len(items) != 1:
        raise ValueError("expected one "+role)
    return items[0]


def _branches(board, cell):
    if cell.get("topology") != "boost":
        raise ValueError("requires a boost cell")
    nets, roles = cell["nets"], cell["roles"]
    vi, vo, sw, gnd = (nets.get(k) for k in ("vin", "vout", "sw", "gnd"))
    if not all((vi, vo, sw, gnd)) or len({vi, vo, sw, gnd}) != 4:
        raise ValueError("ambiguous power nets")
    nl = Netlist.from_board(board)
    parts = [p for p in nl.parts.values() if p.nets.intersection((vi, vo, sw))]
    if any(p.ref != p.refdes for p in parts):
        raise ValueError("duplicate power reference")
    kinds = {p.ref: classify_part(p)[0] for p in parts}

    def member(role, kind):
        ref = _one(roles.get(role, ()), role)
        if kinds.get(ref) != kind:
            raise ValueError("wrong or absent "+role)
        return nl.parts[ref]

    def terminal(part, net):
        pin = _one((p for p in part.active_pins() if p.net == net), part.ref+" terminal on "+net)
        if not pin.number or sum(p.number == pin.number for p in part.pins) != 1:
            raise ValueError("ambiguous pad number")
        return part.ref+"."+pin.number

    def branch(part, a, b):
        return terminal(part, a), terminal(part, b)

    def port(rail):
        return _one((p for p in parts if rail in p.nets and kinds[p.ref] == "connector"),
                    "connector on "+rail)

    src, dst = port(vi), port(vo)
    controller = _one(roles.get("controller", ()), "controller")
    coil = member("inductor", "inductor")
    cin, cout = member("input_caps", "capacitor"), member("output_caps", "capacitor")
    switches = roles.get("switches", ())
    rect = _one((p for p in parts if p.ref in switches and kinds[p.ref] == "diode"), "rectifier")
    low = _one((p for p in parts if p.ref in switches and p != rect), "low-side switch")
    if (controller not in nl.parts or (low.ref != controller and kinds[low.ref] != "transistor")
            or len(switches) != 2 or diode_side(rect, sw) != "A" or diode_side(rect, vo) != "K"):
        raise ValueError("requires an asynchronous boost rectifier and low-side switch")
    if {p.ref for p in parts if sw in p.nets} != {coil.ref, rect.ref, low.ref}:
        raise ValueError("unsupported switch-node branch")
    # Reject undeclared parallel branches, including extra capacitors omitted
    # by an explicit role subset. The bias and feedback paths are ideal opens.
    driven = {src.ref, dst.ref, coil.ref, cin.ref, cout.ref, rect.ref, low.ref}
    if len(driven) != 7:
        raise ValueError("requires distinct source and load ports and power components")
    for p in parts:
        if p.ref not in driven and p.ref != controller and p.ref not in roles.get("feedback", ()):
            raise ValueError("unmodelled power branch "+p.ref)
    return (branch(src, vi, gnd), branch(dst, vo, gnd), branch(cin, vi, gnd),
            branch(cout, vo, gnd), branch(coil, vi, sw), branch(low, sw, gnd), branch(rect, vo, sw))


def states(board, cell, *, vin, vout, load_a, inductance_h, frequency_hz):
    """Return (cycle fraction, signed amperes entering copper by REF.PAD).

    Ideal continuous conduction, constant source and exported load currents.
    The capacitors supply the residual current at their respective ports.
    Bias and divider current are omitted. Each interval has two Gauss samples
    to preserve means and squared currents exactly for linear ramps. Compute
    losses on each complete vector before averaging, never on per-pad RMS.
    """
    values = (vin, vout, load_a, inductance_h, frequency_hz)
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
           or x <= 0 for x in values) or vin >= vout:
        raise ValueError("need positive finite boost operating point with vin < vout")
    off = vin/vout
    on = 1-off
    if not 0 < off < 1:
        raise ValueError("degenerate duty cycle")
    dc = load_a/off
    ripple = vin*on/inductance_h/frequency_hz
    if not math.isfinite(dc+ripple) or dc <= ripple/2:
        raise ValueError("requires continuous conduction")
    pairs = _branches(board, cell)
    rows = []
    for conducting, fraction in ((True, on), (False, off)):
        for sign in (-1, 1):
            il = dc + sign*ripple/math.sqrt(12)
            switch, diode = (il, 0.) if conducting else (0., il)
            amps = (dc, -load_a, il-dc, load_a-diode, -il, -switch, diode)
            flow = {}
            for (a, b), current in zip(pairs, amps, strict=True):
                flow[a], flow[b] = current, -current
            rows.append((fraction/2, flow))
    return rows
