# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local rip-up of isolated, wire-first proposals using pad escape witnesses.

Usage: stage_negotiate.py ASSEMBLED FULL OUT CASE GROUP [--attempt trial-3]
Use the same source and operating facts as the stored proposal. A candidate
is an isolated connectivity result. Unknown currents stay unknown. The
independent output sizing audit reports uncovered operating points.
"""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.intent.facts import typical
from haslam.physics.feeds import pad_currents
from haslam.route import critical_write, drc
from haslam.stage import wire, escape, interface
from haslam.stage.copper import net_clearance, stage_info
from haslam.stage.dc_screen import qualify, screen
from haslam.stage.options import operating_facts
from stage_synth import source_circuit, boundary_currents, measured_quotes, export
from stage_blockage import pins, domains, probe, single_removals


def conflicts(board, proposals):
    """Keep the blocked pin and the foreign channel whose removal frees it."""
    for e in proposals["nets"]:
        if not e["walled"]:
            continue
        fixed = domains(board, e, proposals)
        cache = {}
        for fp, p, layer, pad in pins(board, e):
            if probe(fixed, layer, pad)[0] != "pocket":
                continue
            for number in single_removals(board, proposals, e, layer, pad, fixed, cache):
                yield fp, p, layer, pad, proposals["nets"][number - 1]["net"]


def corner_price(b, conflict, grid):
    """Encourage an early turn to the next layer, away from a neighbouring pin.

    Offer a low cost landing one via pitch outward and one pitch tangential
    to the pad row. A large front-layer price makes reaching the other side
    through that opening attractive. All normal hard checks still apply.
    """
    fp, p, layer, pad, blocker = conflict
    others = [q for q in fp.pads if q.net == blocker and escape._on(q, layer)]
    if not others:
        return {}
    q = min(others, key=lambda q: math.hypot(p.x - q.x, p.y - q.y))
    tangent = complex(p.x - q.x, p.y - q.y)
    if abs(tangent) < 1e-6:
        return {}
    tangent /= abs(tangent)
    normal = 1j * tangent
    if (normal.conjugate() * complex(p.x - fp.x, p.y - fp.y)).real < 0:
        normal = -normal
    _, size, _ = escape._spec(b, p.net)
    clearance = net_clearance(b, p.net)
    pitch = size + clearance
    center = complex(p.x, p.y) + pitch * (normal + tangent)
    opening = Point(center.real, center.imag).buffer(pitch / 2 + grid)
    board = unary_union(b.outline)
    # A one-grid detour through priced copper costs more than a board crossing.
    return {blocker: {layer: [(board.difference(opening), board.length / grid)]}}


def repair(b, ch, currents, rip, grid, region, *, prices=None):
    """Solve only the conflict neighbourhood. Freeze all unaffected routes."""
    cu = b.stackup.copper
    names = {p.net for f in b.footprints for p in f.pads if p.net}
    info = dict(fps=b.footprints, nets=[], layer=cu[0])
    retry = {e["net"] for e in ch["nets"] if e["walled"]}
    active = retry | rip
    internal = {e["net"] for e in ch["nets"] if not e["exit"]}
    kept = {key: [item for item in ch[key] if item[0] not in active] for key in ("tracks", "vias")}
    kept.update(
        slack=max(ch["slack"], escape.SLACK_PX * grid), nets=[e for e in ch["nets"] if e["net"] not in active]
    )
    for nets in (retry, rip - retry):
        if not nets:
            continue
        extra = [(l, LineString([a, z]).buffer(w / 2)) for _, l, w, a, z in kept["tracks"]]
        extra.extend((None, Point(x, y).buffer(size / 2)) for _, x, y, size, _ in kept["vias"])
        reserved = escape.channels(
            b,
            info,
            region,
            extra=extra,
            grid=grid,
            skip=names - nets,
            internal=internal,
            currents=currents,
            joint=True,
            copper_price=prices,
        )
        for k in ("tracks", "vias", "nets"):
            kept[k].extend(reserved[k])
    wire.split_ports(kept)
    return kept


def output_audit(b, cells, facts, ports):
    """Compare against defined output current even if the load graph is incomplete."""
    checks = []
    for c in cells:
        amps = typical(facts.get("cells", {}).get(c["id"], {}).get("I_out_A"))
        for e in ports:
            if amps and e["net"] == c.get("vout"):
                p = e["port"]
                width = escape._current_width(b, amps, p["layer"])
                checks.append(
                    dict(
                        cell=c["id"],
                        I_out_A=amps,
                        port_width_mm=p["w_mm"],
                        full_output_width_mm=width,
                        meets_full_output=p["w_mm"] + 0.0001 >= width,
                    )
                )
    return checks


def verify(trial, dst, proposal, full, facts, cells, checks, region, policy):
    b = load(str(trial))
    contract = checks.contract(full, cells)
    ports = [deepcopy(e) for e in proposal["nets"] if e["net"] in contract.external]
    if {e["net"] for e in ports if e.get("port")} != contract.external:
        raise ValueError("missing escape")
    critical_write.stage(trial, dst.parent, dst.stem)
    infos = [stage_info(b, c) for c in cells]
    with critical_write.seeded_uuids(critical_write.uuid_seed(trial.read_bytes().hex(), proposal)):
        interface._write_channels(dst, proposal)
        if zones := wire.spread(b, proposal, infos, region):
            critical_write.append_items(dst, dst, zones=zones)
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"failed refill {verdict}")
    contract.check(load(str(dst)))
    routed, fills = wire.movable_ports(dst, cells, full, checks, ports)
    dc = qualify(screen(routed, fills, ports, pad_currents(full, facts)))
    if dc["over_limit"]:
        raise ValueError("overloaded after refill")
    quotes = measured_quotes(dst, [c["id"] for c in cells], facts, report, fills=fills)
    module = export(dst, cells, quotes, 1.0, outside_of=full, interface=dict(nets=ports), fills=fills)
    module.update(
        interface_policy=policy,
        dc_screen=dc,
        capacity_verified=False,
        output_audit=output_audit(b, cells, facts, ports),
    )
    return module


def cell_case(full, b, facts, c, ports, *, internal_load=False):
    """Separate design-load stress case for a synchronous integrated buck.

    A cell can have a declared output current without a recognized off-stage
    load. Do not infer a new whole-board load. Keep original currents intact.
    """
    from haslam.excite import dc

    if c["class"] != "buck" or not c.get("integrated_switches") or c["switches"].get("rectifier"):
        raise ValueError("expected an integrated synchronous buck")
    values = facts["cells"][c["id"]]
    amps, vin, vout = (typical(values.get(k)) for k in ("I_out_A", "V_in_V", "V_out_V"))
    if not amps or not vin or not vout or not (0 < vout < vin and amps > 0):
        raise ValueError("missing buck operating point")
    _, pl, _ = dc._nominal_plan(deepcopy(full), facts, None)
    feed = pl.feeds[c["vout"]]["cell"]
    if feed["id"] != c["id"]:
        raise ValueError("mismatched DC feed")
    eta = feed["eta"]
    draw = amps * vout / (vin * eta)
    ctrl = next(fp for fp in b.footprints if fp.uuid == c["controller"])
    ind = next(fp for fp in b.footprints if fp.uuid == c["inductor"])
    injection, pins = {}, {}

    def add(fp, net, value):
        keys = sorted({f"{fp.ref}.{p.number}" for p in fp.pads if p.net == net})
        if not keys or any(k in injection for k in keys):
            raise ValueError("ambiguous stress case")
        for k in keys:
            injection[k] = value / len(keys)
        pins.setdefault(net, []).extend(keys)

    add(ctrl, c["vin"], -draw)
    add(ctrl, c["gnd"], draw if internal_load else draw - amps)
    add(ctrl, c["sw"], amps)
    add(ind, c["sw"], -amps)
    add(ind, c["vout"], amps)
    required = {c["vin"], c["gnd"]}
    if internal_load:
        if c["vout"] in {e["net"] for e in ports}:
            raise ValueError("internal load has an external consumer")
        add(ctrl, c["vout"], -amps)
    else:
        required.add(c["vout"])
    if not required <= {e["net"] for e in ports}:
        raise ValueError("missing power port")
    for rec in ports:
        net = rec["net"]
        if net in pins:
            if rec["port"].get("current_A") is not None:
                raise ValueError("keep recognized board loads authoritative")
            rec["current_A"] = rec["port"]["current_A"] = abs(math.fsum(injection[k] for k in pins[net]))
    return dict(
        cell=c["id"],
        I_out_A=amps,
        V_in_V=vin,
        V_out_V=vout,
        eta=eta,
        injection=injection,
        pins=pins,
        basis="declared full output, DC feed efficiency, equal current per pin number",
        scope="isolated integrated buck stress, no additional whole-board load",
        capacity_verified=False,
    )


def reinforce_switch(b, c, stress, grid):
    """Try one extra barrel over the ideal equal-share minimum at each transition."""
    from haslam.board.model import poly_to_rings
    from haslam.route.critical_modules import DT_MAX_K
    from haslam.route.critical_physics import via_current
    from shapely.ops import nearest_points

    net = c["sw"]
    amps = stress["I_out_A"]
    width, size, drill = escape._spec(b, net)
    original = [v for v in b.vias if v.net == net]
    if not original or any(v.type != "through" or (v.size, v.drill) != (size, drill) for v in original):
        raise ValueError("need matching through vias")
    _, sites = domains(b, dict(net=net, w_mm=width, current_A=amps), {})
    # Keep separated lands so the sheet model resolves unequal current sharing.
    margin = grid / 5
    spacing = max(size, drill + (b.rules.hole_to_hole or 0.0)) + 3 * margin
    legal = sites.buffer(-margin)
    for v in original:
        legal = legal.difference(Point(v.x, v.y).buffer(spacing))
    count = math.ceil(amps / via_current(drill, dT=DT_MAX_K))
    additions, hulls = [], []
    for v in original:
        center = Point(v.x, v.y)
        group = [center]
        for _ in range(count):
            choices = legal.intersection(center.buffer(2.5 * size + grid))
            if choices.is_empty:
                break
            pt = nearest_points(choices, center)[0]
            group.append(pt)
            additions.append((net, pt.x, pt.y, size, drill))
            legal = legal.difference(pt.buffer(spacing))
        hulls.append(unary_union(group).convex_hull.buffer(size / 2))
    zones = []
    priority = max([z.priority or 0 for z in b.zones] + [0])
    for layer in b.stackup.copper:
        target = max(escape._current_width(b, amps, layer), count * size)
        segments = [
            LineString([t.start, t.end]).buffer(target / 2) for t in b.tracks if t.net == net and t.layer == layer
        ]
        if not segments:
            continue
        from stage_blockage import pieces

        for shape in pieces(unary_union(segments + hulls)):
            zones.append(
                (
                    net,
                    layer,
                    poly_to_rings(shape),
                    "stage-branch",
                    priority + 1 + len(zones),
                    b.rules.track_min,
                    {"clearance": net_clearance(b, net)},
                )
            )
    return zones, additions


def qualify_cell(module, full, facts, cells, checks, dest):
    """Replay four independently excited nets, retaining the complete interface."""
    if len(cells) != 1:
        raise ValueError("separate cells required")
    c = cells[0]
    path = Path(module["source"]["stage_board"])
    b = load(str(path))
    exits = deepcopy(module["escapes"])
    stress = cell_case(full, b, facts, c, exits)
    stress["before"] = screen(b, checks.fills(path), exits, stress["injection"])
    for role in ("vout", "gnd"):
        net = c[role]
        dst = dest / f"direct-{role}.kicad_pcb"
        critical_write.stage(path, dest, dst.stem)
        b, _ = wire.movable_ports(dst, cells, full, checks, exits, relocate={net}, bypass={net: stress["pins"][net]})
        path = dst
    zones, added = reinforce_switch(b, c, stress, module["interface_policy"]["grid"])
    dst = dest / "bank.kicad_pcb"
    critical_write.stage(path, dest, dst.stem)
    with critical_write.seeded_uuids(critical_write.uuid_seed(path.read_bytes().hex(), zones, added)):
        critical_write.append_items(
            dst, dst, zones=zones, vias=[(*v, critical_write.new_uuid(), False) for v in added]
        )
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"bank refill failed {verdict}")
    b = load(str(dst))
    checks.contract(full, cells).check(b)
    fills = checks.fills(dst)
    interface._verify_ports(dst, exits, fills=fills)
    for rec in exits:
        p = rec["port"]
        if p["w_mm"] + 0.0001 < escape._current_width(b, p.get("current_A"), p["layer"]):
            raise ValueError("undersized stress landing")
    results = screen(b, fills, exits, stress["injection"])
    stress.update(after=results, added_vias=len(added), ports=deepcopy(exits))
    (dest / "stress.json").write_text(json.dumps(stress))
    if not set(stress["pins"]) <= {r["net"] for r in results if r["state"] == "nominal" and not r["over_limit"]}:
        raise ValueError("unresolved or overloaded power path")
    original = {e["net"]: e["port"].get("current_A") for e in module["escapes"]}
    for e in exits:
        e["current_A"] = e["port"]["current_A"] = original[e["net"]]
        if "previous_port" in e:
            e["previous_port"]["current_A"] = original[e["net"]]
    interface._verify_ports(dst, exits, fills=fills)
    quotes = measured_quotes(dst, [c["id"]], facts, report, fills=fills)
    out = export(dst, cells, quotes, 1.0, outside_of=full, interface=dict(nets=exits), fills=fills)
    dc = qualify(screen(b, fills, exits, pad_currents(full, facts)))
    if dc["over_limit"]:
        raise ValueError("overloaded after reinforcement")
    out.update(
        interface_policy=module["interface_policy"],
        dc_screen=dc,
        capacity_verified=False,
        output_audit=output_audit(b, cells, facts, exits),
        cell_stress=stress,
        source=dict(module["source"], stage_board=str(dst)),
    )
    return out


def render(trial, module, out, *, case=None, group=None):
    """Draw the repaired corner from the final KiCad geometry and actual fill."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle
    from haslam.route.critical_recheck import fills_of, pad_poly
    from haslam.stage.copper import _track_geom
    from stage_render import geometry

    b = load(str(trial))
    previous = json.loads(trial.with_suffix(".channels.json").read_text())
    witnesses = conflicts(b, previous)
    path = module["source"]["stage_board"]
    final = load(path)
    witness = next((w for w in witnesses if any(v.net == w[1].net for v in final.vias)), None)
    if witness is None:
        return
    _, pad, layer, _, blocker = witness
    target = pad.net
    via = min((v for v in final.vias if v.net == target), key=lambda v: math.hypot(v.x - pad.x, v.y - pad.y))
    fills = fills_of(path)
    verdict = drc.summary(json.loads(Path(path).with_suffix(".interface-drc.json").read_text()))
    label = f"Case {case:02}   /   Group {group}" if case is not None and group is not None else "Local repair"
    first_side = "front" if layer == final.stackup.copper[0] else "back"
    other_side = "back" if first_side == "front" else "front"
    ink, muted, teal, gold = "#f4f6fc", "#abc4d4", "#6defcf", "#ffce65"
    bg, cell, pad_color = "#0c1926", "#132638", "#7992a6"
    colors = {target: gold, blocker: teal}
    fig = plt.figure(figsize=(13.2, 6.4), facecolor=bg)
    fig.text(0.038, 0.888, "A short turn frees the adjacent pad", fontsize=23, color=ink, weight="bold")
    fig.text(
        0.038,
        0.82,
        f"{label}     •     Matched views from above     •     Copper drawn at physical width",
        fontsize=11,
        color=muted,
    )
    for j, title in enumerate(
        ("01   Blocked proposal", f"02   Repaired {first_side}", f"03   Repaired {other_side}")
    ):
        x0 = 0.038 + j * 0.317
        fig.text(x0, 0.721, title, fontsize=13, color=ink, weight="bold")
        ax = fig.add_axes((x0, 0.26, 0.293, 0.425), facecolor=cell)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
        lay = layer if j < 2 else final.stackup.copper[-1 if other_side == "back" else 0]
        draw_board = b if j == 0 else final
        cx, cy = (pad.x + via.x) / 2, (pad.y + via.y) / 2
        span = max(3.9, math.hypot(pad.x - via.x, pad.y - via.y) * 2)
        ax.set_xlim(cx - span / 2, cx + span / 2)
        ax.set_ylim(cy + span * 0.35, cy - span * 0.35)
        if j:
            for n, layers in fills.items():
                for shape in layers.get(lay, []):
                    geometry(ax, shape, colors.get(n, "#425c71"))
        for f in draw_board.footprints:
            for p in f.pads:
                if escape._on(p, lay):
                    geometry(ax, pad_poly(f, p, lay), colors.get(p.net, pad_color))
        if j:
            for t in final.tracks:
                if t.layer == lay:
                    geometry(ax, _track_geom(t), colors.get(t.net, "#5480a0"))
            vias = [(v.net, v.x, v.y, v.size, v.drill) for v in final.vias]
        else:
            for n, l, w, a, z in previous["tracks"]:
                if l == lay:
                    geometry(ax, LineString([a, z]).buffer(w / 2), colors.get(n, "#5480a0"))
            vias = previous["vias"]
        for n, x, y, size, d in vias:
            ax.add_patch(Circle((x, y), size / 2, color=colors.get(n, "#5480a0"), lw=0))
            ax.add_patch(Circle((x, y), d / 2, color=bg, lw=0))
        if j:
            ax.add_patch(Circle((via.x, via.y), via.size * 0.64, ec=ink, fill=False, ls=(0, (2, 2)), lw=1.2))
        xx, yy = cx + span * 0.45, cy + span * 0.304
        ax.plot([xx - 0.5, xx], [yy] * 2, color=bg, lw=5)
        ax.plot([xx - 0.5, xx], [yy] * 2, color=ink, lw=2)
        ax.text(
            xx - 0.25,
            yy - span * 0.032,
            "0.5 mm",
            color=ink,
            ha="center",
            fontsize=8,
            bbox=dict(fc=bg, ec="none", pad=1.5),
        )
    for x, label, color in (
        (0.038, "●  Trapped signal", gold),
        (0.252, "●  Displaced route", teal),
        (0.48, "◌  New signal via", ink),
        (0.707, "●  Other copper", pad_color),
    ):
        fig.text(x, 0.197, label, color=color, fontsize=11)
    fig.text(
        0.038,
        0.111,
        f"{len(module['ports'])} exits rechecked after refill     /     {verdict['errors']} KiCad errors     /     {verdict['unconnected']} opens     /     {via.drill:.2f} mm drill, {via.size:.2f} mm land",
        color=ink,
        fontsize=11,
        weight="bold",
    )
    fig.text(
        0.038,
        0.054,
        "This isolated interface check does not establish current capacity or whole-board thermal performance.",
        color=muted,
        fontsize=10,
    )
    fig.savefig(out, dpi=165)
    plt.close(fig)


def run(doc, g, trial, dest, *, case=None):
    dest.mkdir(exist_ok=True, parents=True)
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    work = src.parent / "stage.work"
    full = source_circuit(src, load(str(work / "board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]: s for s in build(full, facts=False)["structures"]}
    cells = [by[k] for k in data["groups"][g]["cells"]]
    checks = interface.InterfaceChecks()
    contract = checks.contract(full, cells)
    currents = boundary_currents(
        full, {r for _, r in contract.parts}, contract.external, facts, include_internal=True
    )
    b = load(str(trial))
    contract.check(b)
    ch = json.loads(trial.with_suffix(".channels.json").read_text())
    if b.tracks or b.vias or any(not z.footprint for z in b.zones):
        raise ValueError("need a blank pose")
    if any(e.get("current_A") != currents.get(e["net"]) for e in ch["nets"]):
        raise ValueError("proposal uses different current assumptions")
    witnesses = list(conflicts(b, ch))
    if not witnesses:
        raise ValueError("no single-channel witness")
    rip = {w[-1] for w in witnesses}
    region = wire.envelope(b, b.stackup.copper).buffer(
        max(net_clearance(b, p.net) for f in b.footprints for p in f.pads if p.net)
    )
    grid = ch["slack"] / escape.SLACK_PX
    trials = [{}] + [price for w in witnesses if (price := corner_price(b, w, grid))]
    for i, prices in enumerate(trials):
        switches = {c["sw"] for c in cells}
        # Reserve room around both ends of switch-node transitions. Otherwise
        # a signal can isolate a bank of vias from the rest of the trace.
        for regions in prices.values():
            reserved = [Point(x, y).buffer(size * 2) for n, x, y, size, _ in ch["vias"] if n in switches]
            if reserved:
                for l in b.stackup.copper:
                    if l not in regions:
                        regions[l] = [(unary_union(reserved), 100.0)]
        attempt = repair(b, ch, currents, rip, grid, region, prices=prices)
        dst = dest / f"pass-{i}.kicad_pcb"
        dst.with_suffix(".channels.json").write_text(json.dumps(attempt))
        missing = [e["net"] for e in attempt["nets"] if e["walled"]]
        if missing:
            print(i, "unrouted channels", len(missing))
            continue
        policy = dict(method="wire", negotiated=True, grid=grid, displaced=len(rip), corner=bool(prices))
        try:
            module = verify(trial, dst, attempt, full, facts, cells, checks, region, policy)
        except ValueError as exc:
            print(i, str(exc))
            continue
        module["source"] = dict(board=str(src), stage_board=str(dst))
        (dest / "isolated.json").write_text(json.dumps(module))
        if module["output_audit"] and any(not a["meets_full_output"] for a in module["output_audit"]):
            module = qualify_cell(module, full, facts, cells, checks, dest)
        (dest / "candidate.json").write_text(json.dumps(module))
        render(trial, module, dest / "repaired.png", case=case, group=g)
        print(i, "isolated geometry", len(module["ports"]), "ports", module["output_audit"])
        return
    raise ValueError("failed local rip-up")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("assembled", "full", "dest"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("index", type=int)
    parser.add_argument("group", type=int)
    parser.add_argument("--attempt", default="trial-3")
    args = parser.parse_args()
    path = sorted(args.assembled.glob("*/stage.json"))[args.index - 1]
    trial = args.full / path.parent.name / "fallback" / f"g{args.group}" / (args.attempt + ".kicad_pcb")
    run(path, args.group, trial, args.dest.resolve(), case=args.index)
