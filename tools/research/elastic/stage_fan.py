# SPDX-License-Identifier: GPL-3.0-or-later
"""Reserve a common outbound row for interleaved bridge phases and returns.

Usage: stage_fan.py MANIFESTS OUT CASE GROUP [--attempt pass-0.kicad_pcb]
The optional attempt points at a stage_retry_compact pilot with its blank
.pilot.kicad_pcb and .channels.json. Otherwise synthesize that pilot here.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.board.kicad_file import load
from haslam.route import critical_write, drc
from haslam.route.critical_recheck import pad_poly
from haslam.stage import alone, escape, interface, wire
from haslam.stage.copper import net_clearance, stage_info
from haslam.stage.dc_screen import qualify, screen
from haslam.stage.phase_capacity import phase_targets, stress
from stage_launch import context, write_checked


def fan_layout(b, controller, phase_loads, region, spread):
    """Ordered parallel pin sets. Return lanes are rerouted after reserving the phases.

    Work in outward and transverse coordinates. Each group has a separate
    current-sized straight trunk overlapping both pins, splayed after the
    land. The prototype handles axis-aligned rows. Refill and stressed solves
    determine whether this pitch can carry the current.
    """
    fp = next(f for f in b.footprints if f.uuid == controller)
    groups = {n: [p for p in fp.pads if p.net == n] for n in phase_loads}
    if len(groups) < 2 or not all(len(g) == 2 for g in groups.values()):
        raise ValueError("need parallel pairs on a common package side")
    pads = [p for group in groups.values() for p in group]
    layer = fp.side + ".Cu"
    if any(p.drill or not escape._on(p, layer) for p in pads):
        raise ValueError("need solder lands on the component side")
    if max(p.x for p in pads) - min(p.x for p in pads) < 1e-5:
        normal = 1 if pads[0].x > fp.x else -1
    elif max(p.y for p in pads) - min(p.y for p in pads) < 1e-5:
        normal = 1j if pads[0].y > fp.y else -1j
    else:
        raise ValueError("no single straight edge")

    def local(x, y):
        return complex(x, y) / normal

    def world(u, v):
        z = complex(u, v) * normal
        return z.real, z.imag

    on_row = [local(p.x, p.y).imag for p in pads]
    pitch = min(abs(a - b) for i, a in enumerate(on_row) for b in on_row[:i])
    if pitch <= 0:
        raise ValueError("duplicate phase terminals")
    u0 = local(pads[0].x, pads[0].y).real
    adjacent = {
        p.net
        for p in fp.pads
        if p.net and abs(local(p.x, p.y).real - u0) < 1e-5 and min(on_row) < local(p.x, p.y).imag < max(on_row)
    } - set(groups)
    edge = max(local(x, y).real for x, y in region.exterior.coords)
    tracks, rows = [], []
    middle = sum(on_row) / len(on_row)
    for net, pair in groups.items():
        v = sum(local(p.x, p.y).imag for p in pair) / 2
        if abs(abs(local(pair[0].x, pair[0].y).imag - v) - pitch / 2) > 1e-5:
            raise ValueError("intervening terminal")
        offset = spread * pitch * (1 if v > middle + 1e-5 else -1 if v < middle - 1e-5 else 0)
        gap = net_clearance(b, net)
        width = max(escape.lane_width(b, net, phase_loads[net], layer), b.rules.track_min) + b.rules.track_min / 10
        outer = max(local(x, y).real for p in pair for x, y in pad_poly(fp, p, layer).exterior.coords)
        tip = outer + gap + 3 * b.rules.track_min / 4
        end = world(edge + max(4 * gap, gap + width / 2), v + offset)
        points = [world(u0, v), world(tip, v)]
        if offset:
            points.append(world(tip + abs(offset), v + offset))
        points.append(end)
        tracks.extend((net, layer, width, a, z) for a, z in zip(points, points[1:]))
        rows.append(
            dict(
                net=net,
                pads=[f"{fp.ref}.{p.number}" for p in pair],
                exit=True,
                status="reserved",
                walled=[],
                current_A=None,
                w_mm=width,
                clearance_mm=gap,
                length_mm=LineString(points).length,
                vias=0,
                priced_mm=0.0,
                priced_other_mm=0.0,
                port=dict(x=end[0], y=end[1], layer=layer, w_mm=width, current_A=None),
            )
        )
    return rows, tracks, adjacent


def reserve(t, blank, raw, dest, spread):
    b = load(str(blank))
    t.contract.check(b)
    if len(t.cells) != 1 or b.tracks or b.vias:
        raise ValueError("need an isolated, blank bridge pose")
    targets = phase_targets(b, t.cells, t.facts, raw["nets"])
    if not targets or any(r["state"] != "ready" for r in targets):
        raise ValueError("need known phase loads and separable exits")
    loads = {r["net"]: r["load_A"] for r in targets}
    names = {p.net for f in b.footprints for p in f.pads if p.net}
    region = wire.envelope(b, b.stackup.copper).buffer(max(net_clearance(b, n) for n in names))
    rows, tracks, others = fan_layout(b, t.cells[0]["controller"], loads, region, spread)
    replaced = others | set(loads)
    ch = {k: [item for item in raw[k] if item[0] not in replaced] for k in ("tracks", "vias")}
    ch.update(nets=[deepcopy(e) for e in raw["nets"] if e["net"] not in replaced], slack=raw["slack"])
    ch["tracks"].extend(tracks)
    ch["nets"].extend(rows)
    extra = [(l, LineString([a, z]).buffer(w / 2)) for _, l, w, a, z in ch["tracks"]]
    extra.extend((None, Point(x, y).buffer(s / 2)) for _, x, y, s, _ in ch["vias"])
    if others:
        result = escape.channels(
            b,
            dict(fps=b.footprints, layer=b.stackup.copper[0], nets=[]),
            region,
            grid=b.rules.track_min / 4,
            joint=True,
            compact=True,
            skip=names - others,
            internal=others - t.contract.external,
            extra=extra,
        )
        for k in ("tracks", "vias", "nets"):
            ch[k].extend(result[k])
    if any(e["walled"] for e in ch["nets"]):
        raise ValueError("unrouted branches")
    wire.split_ports(ch)
    dst = critical_write.stage(blank, dest, "fan")
    dst.with_suffix(".channels.json").write_text(json.dumps(ch))
    with critical_write.seeded_uuids(critical_write.uuid_seed(blank.read_bytes().hex(), ch)):
        interface._write_channels(dst, ch)
        zones = wire.spread(b, ch, [stage_info(b, c) for c in t.cells], region)
        critical_write.append_items(dst, dst, zones=zones)
    verdict = drc.summary(drc.run(dst, dst.with_suffix(".interface-drc.json")))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"fan refill failed {verdict}")
    ports = [e for e in ch["nets"] if e["exit"]]
    for e in ports:
        e["current_A"] = e["port"]["current_A"] = t.currents.get(e["net"])
    t.contract.check(load(str(dst)))
    wire.movable_ports(dst, t.cells, t.full, t.checks, ports, relocate=t.contract.external & t.currents.keys())
    return dst, ports


def qualify_fan(t, path, ports, dest):
    """Recheck both nominal supply flows and independent phase excitations."""
    b = load(str(path))
    before = stress(b, t.checks.fills(path), t.cells, t.facts, ports)
    if before["state"] not in ("overload", "estimated"):
        raise ValueError("unsupported starting stress")
    for j, factor in enumerate((5.0, 6.5, 9.0)):
        trial = deepcopy(ports)
        dst = dest / f"land-{j}.kicad_pcb"
        targets = {r["net"]: max(factor * b.rules.track_min, r["full_output_width_mm"]) for r in before["results"]}
        targets.update(
            {
                n: max(3.75 * b.rules.track_min, 2 * escape._current_width(b, amps, b.stackup.copper[0]))
                for n, amps in t.currents.items()
                if n not in targets
            }
        )
        try:
            x, fills = wire.overlaid(path, dst, t.cells, t.full, t.checks, trial, protect=True, targets=targets)
            dc = qualify(screen(x, fills, trial, t.injection))
            bypass = {r["net"] for r in dc["results"] if r.get("max_via_util", 0) > 1 and r["external"]}
            if bypass:
                other = critical_write.stage(dst, dest, f"bypass-{j}")
                driven = {k for k, v in t.injection.items() if v}
                x, fills = wire.movable_ports(
                    other, t.cells, t.full, t.checks, trial, relocate=bypass, bypass=dict.fromkeys(bypass, driven)
                )
                dst = other
            stage = stress(x, fills, t.cells, t.facts, trial)
            if stage["state"] != "estimated":
                continue
            corner = stress(x, fills, t.cells, t.facts, trial, corners=True)
            if corner["state"] != "estimated":
                continue
            for r in stage["results"]:
                rec = next(e for e in trial if e["net"] == r["net"])
                rec["port"]["design_current_A"] = r["load_A"]
            m = write_checked(
                t,
                dst,
                trial,
                dict(method="wire", phase_fan=True, targets_mm=targets),
                required={n for n, v in t.currents.items() if v},
            )
        except ValueError as exc:
            print(j, str(exc))
            continue
        m.update(phase_stress=stage, phase_corners=corner, phase_initial=before)
        m["output_audit"] += [
            dict(
                cell=r["cell"],
                net=r["net"],
                I_out_A=r["load_A"],
                port_width_mm=r["port_width_mm"],
                full_output_width_mm=r["full_output_width_mm"],
                meets_full_output=r["meets_full_output"],
            )
            for r in stage["results"]
        ]
        (dest / "candidate.json").write_text(json.dumps(m, allow_nan=False))
        return m
    raise ValueError("no stress-qualified fan")


def render(module, pilot, case, group):
    """Matched-scale front-layer details of the reserved contact and surrounding copper."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle
    from haslam.route.critical_recheck import fills_of
    from haslam.stage.copper import _track_geom
    from stage_render import geometry

    final = Path(module["source"]["stage_board"])
    results = module["phase_corners"]["results"]
    nets = {r["net"] for r in results}
    src = json.loads(pilot.with_suffix(".channels.json").read_text())["nets"]
    before = {e["net"]: e["port"] for e in src if e["net"] in nets}
    after = {e["net"]: e["port"] for e in module["escapes"] if e["net"] in nets}
    if (
        set(before) != nets
        or set(after) != nets
        or not all(p and p["layer"] == "F.Cu" for p in [*before.values(), *after.values()])
    ):
        return
    board = load(str(final))
    pins = [Point(p.x, p.y) for fp in board.footprints for p in fp.pads if p.net in nets]
    x0, y0, x1, y1 = unary_union(pins + [Point(p["x"], p["y"]) for p in after.values()]).bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    span = max((y1 - y0) + 1.7, (x1 - x0) + 2.0)
    bg, ink, dim = "#0c1926", "#f5f8fe", "#afc6dc"
    colors = dict(zip(sorted(nets, key=lambda n: after[n]["y"]), ["#61e4ce", "#ffd16b", "#c1a6ff"]))
    draw = max(r["load_A"] for r in results)
    fig = plt.figure(figsize=(12.8, 8.1), facecolor=bg)
    fig.text(0.038, 0.910, "Wider exits for paired phase pins", fontsize=22, color=ink, weight="bold")
    fig.text(
        0.038,
        0.853,
        f"Case {case:02}   /   Group {group}      •      Refilled front copper      •      White rings show the reserved exit width      •      {draw:.3f} A per phase test",
        fontsize=11,
        color=dim,
    )
    for j, (path, ports, label) in enumerate(
        ((pilot, before, "First connected route"), (final, after, "Shared launch from each pair"))
    ):
        x = 0.038 + j * 0.355
        ax = fig.add_axes((x, 0.239, 0.33, 0.53), facecolor="#132a3d")
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        fig.text(x, 0.789, label, fontsize=14, weight="bold", color=ink)
        b = load(str(path))
        layer = "F.Cu"
        for n, layers in fills_of(str(path)).items():
            for g in layers.get(layer, []):
                geometry(ax, g, colors.get(n, "#35566d"))
        for t in b.tracks:
            if t.layer == layer:
                geometry(ax, _track_geom(t), colors.get(t.net, "#6586a2"))
        for f in b.footprints:
            for p in f.pads:
                if escape._on(p, layer):
                    g = pad_poly(f, p, layer)
                    geometry(ax, g, colors.get(p.net, "#7393aa"))
                    if p.net in nets:
                        ax.plot(*g.exterior.xy, lw=0.95, color=bg, zorder=3)
                if p.drill:
                    ax.add_patch(Circle((p.x, p.y), p.drill / 2, color=bg, lw=0))
        for v in b.vias:
            ax.add_patch(Circle((v.x, v.y), v.size / 2, color=colors.get(v.net, "#5e7f96"), lw=0))
            ax.add_patch(Circle((v.x, v.y), v.drill / 2, color=bg, lw=0))
        for p in ports.values():
            for color, lw in [(bg, 3.2), (ink, 1.8)]:
                ax.add_patch(Circle((p["x"], p["y"]), p["w_mm"] / 2, ec=color, lw=lw, fill=False))
        xx, yy = cx + span * 0.43, cy + span * 0.186
        ax.plot([xx - 0.5, xx], [yy, yy], color=bg, lw=5)
        ax.plot([xx - 0.5, xx], [yy, yy], color=ink, lw=2)
        ax.text(
            xx - 0.25,
            yy - span * 0.031,
            "0.5 mm",
            color=ink,
            ha="center",
            fontsize=8,
            bbox=dict(fc=bg, ec="none", pad=1.5),
        )
        ax.set_xlim(cx - span / 2, cx + span / 2)
        ax.set_ylim(cy + span / 2, cy - span / 2)
        width = min(p["w_mm"] for p in ports.values())
        fig.text(x, 0.194, f"Minimum exit width   {width:.3f} mm", fontsize=12, color=ink)
    fig.text(0.75, 0.789, "Peak rise by phase", fontsize=14, weight="bold", color=ink)
    fig.text(0.75, 0.742, "Worst single-pin test", fontsize=11, color=dim)
    for j, (net, color) in enumerate(colors.items()):
        row = next(r for r in results if r["net"] == net)
        y = 0.64 - j * 0.136
        fig.text(0.75, y, f"●   {row['rise_K']:.2f} K", weight="bold", fontsize=17, color=color)
        fig.text(0.75, y - 0.048, f"{row['loss_W'] * 1000:.2f} mW peak loss", fontsize=11, color=dim)
    goal = max(r["full_output_width_mm"] for r in results)
    fig.text(0.75, 0.237, "Required exit width", fontsize=11, color=dim)
    fig.text(0.75, 0.194, f"{goal:.3f} mm", fontsize=12, color=ink)
    fig.text(
        0.038,
        0.118,
        "Each test applies the full phase current to one pin. The highest rise and loss shown for each pair may occur on different pins.",
        color=ink,
        fontsize=10.5,
    )
    fig.text(
        0.038,
        0.065,
        "Isolated DC estimates exclude package heat, switching loss and simultaneous phase interaction.",
        color=dim,
        fontsize=10.5,
    )
    fig.savefig(final.parent / "phases.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifests", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("case", type=int)
    ap.add_argument("group", type=int)
    ap.add_argument("--attempt", type=Path)
    args = ap.parse_args()
    manifest = sorted(args.manifests.glob("*/stage.json"))[args.case - 1]
    ctx = context(manifest, args.group)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    base = args.attempt
    if base is None:
        base = out / "initial.kicad_pcb"
        pose = base.with_suffix(".pilot.kicad_pcb")
        source = ctx.src.parent / "stage.work" / f"g{args.group}" / "cell-0-parent-0/t0/poses.kicad_pcb"
        try:
            wire.spread_pose(source, pose, ctx.cells, original=ctx.full, silk=True, corridor=True)
        except ValueError as error:
            if "no distinct expanded" not in str(error):
                raise
            critical_write.stage(source, out, "initial.pilot")
        # This pass seeds geometry only. The replacement and all retained
        # exits are checked under the true loads in reserve and qualify_fan.
        wire.route(pose, base, ctx.cells, ctx.full, {}, ctx.checks, grid=0.075, adaptive=True, compact=True)
    blank = critical_write.stage(base.with_suffix(".pilot.kicad_pcb"), out, "blank")
    alone.set_outline(blank, unary_union(load(str(base)).outline).bounds)
    raw = json.loads(base.with_suffix(".channels.json").read_text())
    for factor in (0.5, 1.0, 1.5):
        try:
            pilot, ports = reserve(ctx, blank, raw, out, factor)
            module = qualify_fan(ctx, pilot, ports, out)
        except ValueError as error:
            print(factor, str(error))
            continue
        print("Qualified exits", len(module["ports"]))
        render(module, base, args.case, args.group)
        break
    else:
        raise ValueError("fan search failed")
