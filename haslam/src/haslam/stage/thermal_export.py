# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic, signed connector scenarios on a freshly refilled host."""

import math
from collections import defaultdict
from copy import deepcopy

import numpy as np

from haslam import materials
from haslam.excite import heat

from . import thermal


def split_contacts(board, weights):
    """Alias duplicated contact numbers on a private copy. Fractions follow pad order."""
    clone = deepcopy(board)
    pads = defaultdict(list)
    for f in clone.footprints:
        for p in f.pads:
            if p.number and p.net:
                pads[f"{f.ref}.{p.number}"].append(p)
    mapping = {}
    for token, values in weights.items():
        group = pads[token]
        if (
            len(group) < 2
            or len(values) != len(group)
            or len({p.net for p in group}) != 1
            or not all(math.isfinite(x) and x >= 0 for x in values)
            or not math.isclose(math.fsum(values), 1.0, abs_tol=1e-12, rel_tol=0)
        ):
            raise ValueError("invalid contact split")
        mapping[token] = {}
        for j, (p, x) in enumerate(zip(group, values)):
            alias = f"{token}__probe{j}"
            if alias in pads:
                raise ValueError("probe alias collision")
            p.number = f"{p.number}__probe{j}"
            mapping[token][alias] = x
    return clone, mapping


def distribute(flow, mapping):
    out = {}
    for key, value in flow.items():
        for pin, share in mapping.get(key, {key: 1.0}).items():
            if pin in out or not math.isfinite(value):
                raise ValueError("duplicate or invalid current")
            out[pin] = value * share
    return out


def validate(board, flow):
    pads = defaultdict(list)
    for f in board.footprints:
        for p in f.pads:
            if p.number:
                pads[f"{f.ref}.{p.number}"].append(p.net)
    rails = defaultdict(list)
    for pin, current in flow.items():
        if not current:
            continue
        if not math.isfinite(current) or len(pads[pin]) != 1 or not pads[pin][0]:
            raise ValueError(f"ambiguous terminal {pin}")
        rails[pads[pin][0]].append(current)
    if not rails or any(abs(math.fsum(row)) > 1e-8 for row in rails.values()):
        raise ValueError("unbalanced rail currents")


def export_plan(full, facts, cell_id, connector):
    """Separate full-export stress. Preserve all original inputs and report clipping."""
    from haslam.excite import dc
    from haslam.intent.facts import typical

    raw = deepcopy(facts.get("facts", facts))
    initial = thermal.package_plan(full, raw)
    (cell,) = [c for c in initial["cells"] if c["id"] == cell_id]
    rail = cell["vout"]
    amps = typical(raw["cells"][cell_id]["I_out_A"])
    if not rail or not amps or not math.isfinite(amps) or amps <= 0:
        raise ValueError("missing export demand")
    bd, loads, *_ = dc._nominal_plan(
        deepcopy(full), deepcopy(raw), None, thermal_plan=True
    )
    matches = [ld for ld in loads.loads if ld["rail"] == rail]
    if (
        len(matches) != 1
        or matches[0]["ref"] != connector
        or bd.part_kind[connector][0] != "connector"
    ):
        raise ValueError("need one unambiguous connector load")
    ld = matches[0]
    parts = raw.setdefault("parts", {}).setdefault(connector, {})
    if any(k in parts for k in ("I_A", "I_sustained_A")) or any(
        rail in parts.get(k, {}) for k in ("I_A_by_rail", "I_sustained_A_by_rail")
    ):
        raise ValueError("explicit load must be preserved")
    parts.setdefault("I_sustained_A_by_rail", {})[rail] = amps
    plan = thermal.package_plan(full, raw)

    def current(p, keys):
        return math.fsum(p["injection"].get(k, 0.0) for k in keys)

    if (
        plan["shortfalls"]
        or not math.isclose(current(plan, ld["sup"]), -amps, abs_tol=1e-8)
        or not math.isclose(current(plan, ld["gnd"]), amps, abs_tol=1e-8)
    ):
        raise ValueError("unmatched export or return")
    return plan, {
        "initial_A": -current(initial, ld["sup"]),
        "export_A": amps,
        "supply": ld["sup"],
        "returns": ld["gnd"],
        "verified": False,
    }


def _port(board, ref, net, gnd):
    (part,) = [f for f in board.footprints if f.ref == ref]

    def pin(rail):
        (number,) = [p.number for p in part.pads if p.net == rail and p.number]
        return f"{ref}.{number}"

    return {pin(net): 1.0, pin(gnd): -1.0}


def host_cycle(
    full,
    board,
    fills,
    facts,
    *,
    source,
    sink,
    splits,
    pitch=0.35,
    budget=14500,
    sheet_pitch=0.25,
    check_waveform=False,
):
    """Standalone asynchronous buck diagnostic with separate physical connector returns.

    Requires the Stage 12 cycle module and its Scene sheet_pitch keyword. Only
    supports one converter with no other significant demand. Residual passive
    heat is retained, tiny divider currents excluded from the switching basis.
    """
    from . import cells, cycle, operating_cases

    raw = deepcopy(facts.get("facts", facts))
    original = thermal.package_plan(full, raw)
    (cell,) = original["cells"]
    if (
        cell["class"] != "buck"
        or not cell["switches"].get("rectifier")
        or source == sink
    ):
        raise ValueError("need a single external-diode buck")
    plan, info = export_plan(full, raw, cell["id"], sink)
    op = cells._operating_point(full, cell, raw)
    dev = cycle.device(full, raw, cell, plan)
    vi, vo, io, freq, L = (op[k] for k in ("V_in", "V_out", "I", "f", "L_ind"))
    if (
        not all(math.isfinite(x) and x > 0 for x in (vi, vo, io, freq, L))
        or vi <= vo
        or not math.isclose(io, info["export_A"])
        or (
            op.get("I_switch") is not None
            and not math.isclose(op["I_switch"], io)
            and op.get("sources", {}).get("I_switch_A") != "class prior"
        )
    ):
        raise ValueError("unsupported operating point")
    ctrl, ind, rect = (dev[k] for k in ("ctrl", "ind", "rect"))
    modeled = {ctrl, ind, rect}
    if not all(math.isfinite(dev[k]) and dev[k] >= 0 for k in ("vf", "alpha")):
        raise ValueError("invalid device data")
    if plan["unknown"] or any(plan["parts"][r]["source"] != "model" for r in modeled):
        raise ValueError("missing or assigned package heat")
    if (
        sum(abs(v["W"]) for r, v in plan["parts"].items() if r not in modeled)
        > 1e-6 * vo * io
    ):
        raise ValueError("other board loads require independent modeling")
    bb, aliases = split_contacts(board, splits)
    logical = deepcopy(board)
    for fp in logical.footprints:
        keep = []
        for pad in fp.pads:
            if f"{fp.ref}.{pad.number}" in aliases and any(
                p.number == pad.number for p in keep
            ):
                continue
            keep.append(pad)
        fp.pads = keep
    a, b, c = cycle.paths(logical, cell)
    supply = _port(board, source, cell["vin"], cell["gnd"])
    load = _port(board, sink, cell["vout"], cell["gnd"])
    if set(load) != set(info["supply"] + info["returns"]) or not all(
        plan["injection"].get(k, 0) * v > 0 for k, v in supply.items()
    ):
        raise ValueError("unmatched connectors")
    if set(aliases) - set(a | b | c):
        raise ValueError("unused split")
    a = distribute(cycle.combine(a, load, 1.0, -1.0), aliases)
    b = distribute(cycle.combine(b, supply), aliases)
    c = distribute(c, aliases)
    allowed = set(a | b | c) | {
        f"{ctrl}.{pad.number}"
        for fp in bb.footprints
        if fp.ref == ctrl
        for pad in fp.pads
        if pad.net == cell["gnd"]
    }
    residual = {
        pin: v
        for pin, v in distribute(plan["injection"], aliases).items()
        if pin not in allowed and abs(v) > 1e-4
    }
    if residual:
        raise ValueError("additional DC terminals")
    mesh = operating_cases.Mesh(bb, fills)

    def scene(flow):
        validate(bb, flow)
        s = thermal.Scene(
            bb,
            fills,
            dict(plan, injection=flow),
            pitch=pitch,
            budget=budget,
            grid_factory=mesh,
            sheet_pitch=sheet_pitch,
        )
        if s.missing or s.unknown or any(row["state"] != "nominal" for row in s.rows):
            raise ValueError("unresolved host sheet or package")
        return s

    maps = [
        scene(flow).q for flow in (a, b, cycle.combine(a, b), c, cycle.combine(a, c))
    ]
    s = thermal.Scene(
        bb,
        fills,
        dict(plan, injection={}),
        pitch=pitch,
        budget=budget,
        grid_factory=mesh,
        sheet_pitch=sheet_pitch,
    )
    th = s._network()
    edge = heat.switching_loss(vi, io, dict(dev["edge"], f_sw_Hz=freq, t_i_s=op["t_i"]))
    if not math.isfinite(edge) or edge < 0:
        raise ValueError("invalid edge loss")
    iin = io * vo / vi
    history = []
    for _ in range(40):
        k = iin / io
        ripple = vi * k * (1 - k) / (freq * L)
        if not 0 < k < 1 or ripple >= 2 * io:
            return {"state": "unsupported mode", "history": history, "verified": False}
        mean, pulse = cycle.average(maps, io, k, ripple)
        s.q = mean + pulse
        i2 = io**2 + ripple**2 / 12
        cond = i2 * k * dev["ron"]
        winding = i2 * dev["dcr"]
        for ref, power, slope, t0 in [
            (ctrl, cond + edge, cond * dev["alpha"], heat.R_ON_T_REF_C),
            (ind, winding, winding * materials.ALPHA_CU, materials.T_REF_C),
            (rect, (io - iin) * dev["vf"], 0.0, 25.0),
        ]:
            j = s.refs.index(ref)
            s.p[j] = power + slope * (plan["ambient"] - t0)
            s.s[j] = slope
        result = s.solve_sources(th)
        if result["state"] != "estimated":
            return {"state": result["state"], "history": history, "verified": False}
        residual = vi * iin - vo * io - result["total_W"]
        history.append((iin, residual))
        if abs(residual) < 1e-6:
            break
        iin -= residual / vi
    else:
        return {"state": "nonconverged", "history": history, "verified": False}
    final = cycle.combine(a, b, io, iin)
    fresh = scene(final)
    if not math.isfinite(result["energy_residual_W"]) or abs(
        result["energy_residual_W"]
    ) > 1e-6 * max(1.0, result["total_W"]):
        raise ArithmeticError("thermal residual")
    if not np.allclose(fresh.q, mean, rtol=1e-5, atol=1e-10):
        raise ArithmeticError("mean sheet mismatch")
    check = None
    if check_waveform:
        # Two Gauss samples per linear current ramp integrate each quadratic
        # sheet loss exactly. Re-solve signed contacts, independent of the five maps.
        direct = np.zeros_like(s.q)
        for weight, flow in waveform(a, b, c, io, iin, ripple):
            sample = scene(flow)
            direct += weight * sample.q
        if not np.allclose(direct, s.q, rtol=1e-5, atol=1e-10):
            raise ArithmeticError("switched sheet mismatch")
        check = float(np.abs(direct - s.q).sum())
    return dict(
        waveform_l1_W=check,
        state="diagnostic",
        verified=False,
        scenario=info,
        history=history,
        pitch_mm=s.grid.pitch,
        sheet_pitch_mm=sheet_pitch,
        mean_injection=final,
        mean_rows=fresh.rows,
        contact_shares=aliases,
        dcr_ohm=dev["dcr"],
        over_limit=[r["net"] for r in fresh.rows if r.get("over_limit")],
        pulse_W=float(pulse.sum()),
        input_A=iin,
        output_A=io,
        ripple_A=ripple,
        package_C={r: v["junction_C"] for r, v in result["packages"].items()},
        **{
            k: result[k]
            for k in (
                "total_W",
                "peak_rise_K",
                "junction_C",
                "energy_residual_W",
                "copper_W",
                "high_parts",
            )
        },
    )


def overlay(board, net, amps, *, scale=1.04):
    """Propose optional parallel copper on unlocked straight runs of a declared output.

    Return arguments for critical_write.append_items(zones=...). Never edits the
    board. Check all-net refill deltas, assembly, exits, loops and DRC afterwards.
    """
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    from haslam.board.model import poly_to_rings

    from . import escape
    from .copper import net_clearance

    if (
        not net
        or not math.isfinite(amps)
        or amps <= 0
        or not math.isfinite(scale)
        or scale < 1
    ):
        raise ValueError("invalid output target")
    priority = 1 + max([z.priority or 0 for z in board.zones] + [0])
    zones = []
    for layer in board.stackup.copper:
        width = scale * escape._current_width(board, amps, layer)
        shapes = [
            LineString([t.start, t.end]).buffer(width / 2)
            for t in board.tracks
            if t.net == net
            and t.layer == layer
            and not t.locked
            and t.mid is None
            and t.width < width
        ]
        if not shapes:
            continue
        for part in thermal._polys(unary_union(shapes)):
            zones.append(
                (
                    net,
                    layer,
                    poly_to_rings(part),
                    "export",
                    priority,
                    board.rules.track_min or escape._spec(board, net)[0],
                    {"clearance": net_clearance(board, net)},
                )
            )
    return zones


def waveform(a, b, c, output, input_A, ripple):
    """Signed pad excitations at the Gauss points of both buck states."""
    if not (
        math.isfinite(output) and 0 < input_A < output and 0 <= ripple < 2 * output
    ):
        raise ValueError("outside continuous conduction")
    duty = input_A / output
    for state, fraction in ((0, 1 - duty), (1, duty)):
        for sign in (-1, 1):
            current = output + sign * ripple / math.sqrt(12.0)
            yield (
                fraction / 2,
                {
                    pin: current * a.get(pin, 0.0)
                    + input_A * b.get(pin, 0.0)
                    + (state * current - input_A) * c.get(pin, 0.0)
                    for pin in sorted(a.keys() | b.keys() | c.keys())
                },
            )
