# SPDX-License-Identifier: GPL-3.0-or-later
"""Ordered perimeter escape for dense four-sided packages on two-sided assemblies.

Usage: stage_rows.py MANIFESTS SAVED_TRIALS OUT CASE GROUP
The saved trial supplies poses and terminal classification. It need not have
completed routing. Preserve the ordering along each edge, expand pitch to
accommodate staggered barrels, then branch near the rear components. A search
proxy is never written as an extra physical pad. Recheck the actual routed
board at both the pilot and the copper-growth steps.
"""

import argparse
from collections import defaultdict
from copy import deepcopy
import json
import math
from pathlib import Path
from statistics import median

from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from haslam.board import pcbnew_io, transform
from haslam.board.kicad_file import load
from haslam.board.model import Pad
from haslam.route import critical_write, drc
from haslam.stage import alone, escape, interface, wire
from haslam.stage.copper import net_clearance
from haslam.stage.dc_screen import screen
from haslam.stage.heatsinks import tag_mismatches
from stage_launch import context, checked_growth, write_checked
from stage_negotiate import cell_case, verify


def perimeter(fp):
    """Identify four equal-radius rows, excluding any exposed pad at the centre."""
    locations = {
        p.number: complex(p.x - fp.x, p.y - fp.y)
        for p in fp.pads
        if p.number and p.kind == "smd" and "F.Cu" in p.layers
    }
    radius = max(max(abs(z.real), abs(z.imag)) for z in locations.values())
    sides = defaultdict(list)
    rays = {}
    for number, z in locations.items():
        if max(abs(z.real), abs(z.imag)) < radius - 1e-5:
            continue
        normal = math.copysign(1.0, z.real) if abs(z.real) > abs(z.imag) else 1j * math.copysign(1.0, z.imag)
        offset = (z / normal).imag
        sides[normal].append(offset)
        rays[number] = normal, offset
    if len(sides) != 4 or min(map(len, sides.values())) < 2:
        raise ValueError("expected four populated pad rows")
    gaps = [b - a for side in sides.values() for a, b in zip(sorted(side), sorted(side)[1:])]
    pitch = round(median(gaps), 6)
    if pitch <= 0 or min(gaps) < 0.95 * pitch:
        raise ValueError("irregular pad pitch")
    return rays, pitch, radius


def seed(board, core, ch, region, pitch, rays, launch):
    """Reserve rays to exits or vias. Route with via endpoints as temporary targets."""
    fps = deepcopy(board.footprints)
    fp = next(f for f in fps if f.uuid == core.uuid)
    active = {e["net"]: e for e in ch["nets"]}
    singles = {n for n, e in active.items() if len(e["pads"]) == 1 and e["exit"]}
    layer = board.stackup.copper[0]
    widths, _ = escape.layer_floors(board, active, board.stackup.copper)
    base = dict(tracks=[], vias=[], nets=[], slack=0.025)
    targets = []
    for pad in fp.pads:
        n = pad.net
        if n not in active or pad.number not in rays:
            targets.append(pad)
            continue
        normal, offset = rays[pad.number]

        def point(radial, along):
            z = complex(fp.x, fp.y) + normal * complex(radial, along)
            return z.real, z.imag

        width = widths[n, layer]
        left, top, right, bottom = region.bounds
        edge = {1: right - fp.x, -1: fp.x - left, 1j: bottom - fp.y, -1j: fp.y - top}[normal]
        turn = launch + 4.75 * pitch
        spread = offset * 1.6
        pts = [(pad.x, pad.y), point(launch, offset), point(turn, spread)]
        if n in singles:
            pts.append(point(edge + 1.75 * pitch, spread))
            port = dict(x=pts[-1][0], y=pts[-1][1], w_mm=width, current_A=None, layer=layer)
            base["nets"].append(
                dict(
                    active[n],
                    status="reserved",
                    walled=[],
                    w_mm=width,
                    vias=0,
                    length_mm=LineString(pts).length,
                    port=port,
                )
            )
        else:
            size, drill = escape.compact_via(board.rules, *escape._spec(board, n)[1:])
            for extra in (0.5, 2.0, 3.5):
                x, y = point(turn + extra * pitch, spread)
                if all(
                    m == n
                    or math.hypot(x - u, y - v)
                    > (size + s) / 2 + max(net_clearance(board, m), net_clearance(board, n))
                    for m, u, v, s, _ in base["vias"]
                ):
                    break
            else:
                raise ValueError("no staggered landing")
            pts.append((x, y))
            lx, ly = transform.to_local(x, y, fp.x, fp.y, fp.rot, fp.side)
            base["vias"].append((n, x, y, size, drill))
            targets.append(
                Pad(
                    pad.number,
                    n,
                    "thru_hole",
                    "circle",
                    (size, size),
                    lx,
                    ly,
                    0.0,
                    x,
                    y,
                    layers=board.stackup.copper,
                    drill=drill,
                )
            )
        base["tracks"].extend((n, layer, width, a, z) for a, z in zip(pts, pts[1:]))
    fp.pads = targets
    return fps, base, set(active) - singles


def connect(board, fps, proposal, region, order, external):
    names = {p.net for f in board.footprints for p in f.pads if p.net}
    for n in order:
        extra = [(layer, LineString([a, z]).buffer(w / 2)) for m, layer, w, a, z in proposal["tracks"] if m != n]
        extra.extend((None, Point(x, y).buffer(s / 2)) for m, x, y, s, _ in proposal["vias"] if m != n)
        rr = escape.channels(
            board,
            dict(fps=fps, layer="F.Cu", nets=[]),
            region,
            grid=0.075,
            joint=True,
            compact=True,
            skip=names - {n},
            internal=set(order) - external,
            extra=extra,
        )
        if not rr["nets"] or any(r["walled"] for r in rr["nets"]):
            raise ValueError("incomplete tree")
        for key in ("tracks", "nets", "vias"):
            proposal[key].extend(rr[key])
    wire.split_ports(proposal)
    return proposal


def run(t, trial, dest):
    if len(t.cells) != 1 or t.currents or not any(f.side == "B" for f in t.full.footprints):
        raise ValueError("requires a single unexcited stage on a double-sided assembly")
    c, b = t.cells[0], load(str(trial))
    ch = json.loads(trial.with_suffix(".channels.json").read_text())
    core = next(f for f in b.footprints if f.uuid == c["controller"])
    other = [f for f in b.footprints if f.uuid != core.uuid]
    if core.side != "F" or any(
        f.locked or len(f.pads) != 2 or any(p.kind != "smd" for p in f.pads) for f in other
    ):
        raise ValueError("requires movable two-pad SMD satellites")
    rays, pitch, radius = perimeter(core)
    poses = {f.uuid: (f.x + math.copysign(5 * pitch, f.x - core.x), f.y, f.rot, "B") for f in other}
    src = critical_write.stage(trial, dest, "rays")
    pcbnew_io.write_poses(str(trial), str(src), poses, allow_locked=False)
    board = load(str(src))
    t.contract.check(board)
    launch = round((round(radius / pitch) + 1.75) * pitch, 6)
    hull = launch + 5.75 * pitch
    gap = max(net_clearance(board, p.net) for f in board.footprints for p in f.pads if p.net)
    envelope = wire.envelope(board, board.stackup.copper).buffer(gap)
    area = box(core.x - hull, core.y - hull, core.x + hull, core.y + hull)
    region = unary_union([envelope, area]).convex_hull
    alone.set_outline(src, region.buffer(4.0).bounds)
    tag_mismatches(src, drc.run(src, dest / "bare-drc.json"))
    board = load(str(src))
    fps, base, pending = seed(board, core, ch, region, pitch, rays, launch)
    power = [c[k] for k in ("sw", "gnd", "vin", "vout")]
    order = [n for n in dict.fromkeys(power) if n in pending] + sorted(pending - set(power))
    policy = dict(method="wire", radial=True, rear_passives=True)
    for j, seq in enumerate((order, order[::-1])):
        try:
            proposal = connect(board, fps, deepcopy(base), region, seq, t.contract.external)
            pilot = dest / f"wide-{j}.kicad_pcb"
            pilot.with_suffix(".channels.json").write_text(json.dumps(proposal))
            m = verify(src, pilot, proposal, t.full, t.facts, t.cells, t.checks, region, policy)
        except ValueError as error:
            print(j, str(error))
            continue
        break
    else:
        raise ValueError("no connected row fan")
    b = load(str(pilot))
    stress_ports = deepcopy(m["escapes"])
    st = cell_case(t.full, b, t.facts, c, stress_ports, internal_load=True)
    before = screen(b, t.checks.fills(pilot), stress_ports, st["injection"])
    targets = {n: round(escape.compact_via(b.rules, *escape._spec(b, n)[1:])[0], 6) for n in power}
    path = dest / "g-0.kicad_pcb"
    ports = deepcopy(m["escapes"])
    rb, fills = checked_growth(t, pilot, path, ports, targets)
    stress_ports = deepcopy(ports)
    cell_case(t.full, rb, t.facts, c, stress_ports, internal_load=True)
    interface._verify_ports(path, stress_ports, fills=fills)
    after = screen(rb, fills, stress_ports, st["injection"])
    if not set(power) <= {r["net"] for r in after if not r.get("over_limit", True)}:
        raise ValueError("insufficient copper at internal load")
    st.update(
        ports=stress_ports,
        before=before,
        after=after,
        scope="isolated internal load, equal split across package pins",
    )
    result = write_checked(t, path, ports, policy)
    result["cell_stress"] = st
    (dest / "candidate.json").write_text(json.dumps(result, allow_nan=False))
    return result


def render(module, trial, case, group):
    """Actual widths on both faces, at one scale. No design or net labels."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle
    from haslam.route.critical_recheck import fills_of, pad_poly
    from haslam.stage.copper import _track_geom
    from stage_render import geometry

    path = Path(module["source"]["stage_board"])
    b = load(str(path))
    raw = load(str(trial))
    lanes = json.loads(trial.with_suffix(".channels.json").read_text())
    blocked = {r["net"] for r in lanes["nets"] if r["walled"]}
    st = module["cell_stress"]
    peak = max((r for r in st["before"] if "rise_K" in r), key=lambda r: r["rise_K"])
    improved = next(r for r in st["after"] if r["net"] == peak["net"])
    board_cols = ["#5d85a4", "#ffbe55", "#55ead0", "#be9fff"]

    def color(n):
        if n == peak["net"]:
            return board_cols[3]
        return board_cols[1] if n in blocked else board_cols[0]

    fills = fills_of(str(path))
    exits = module["escapes"]
    front, back = b.stackup.copper[0], b.stackup.copper[-1]
    bounds = (
        unary_union([Point(p["x"], p["y"]) for r in exits + lanes["nets"] if (p := r.get("port"))])
        .buffer(0.9)
        .bounds
    )
    x0, y0, x1, y1 = bounds
    bg, ink, dim = "#091825", "#f2f6fc", "#b3ccdf"
    fig = plt.figure(figsize=(15.5, 8.1), facecolor=bg)
    fig.text(0.034, 0.90, "Opening four rows of tightly spaced pins", color=ink, fontsize=24, weight="bold")
    fig.text(
        0.034,
        0.842,
        f"Case {case:02}   /   Group {group}      •      {len(blocked)} blocked nets in the first proposal      •      {len(exits)} verified exits after routing      •      Both faces viewed from above",
        color=dim,
        fontsize=12,
    )
    panels = [
        (raw, front, "Initial proposal", lanes["nets"]),
        (b, front, "Routed front", exits),
        (b, back, "Routed back", exits),
    ]
    for j, (board, layer, title, records) in enumerate(panels):
        x = 0.034 + j * 0.317
        fig.text(x, 0.737, title, color=ink, fontsize=15, weight="bold")
        ax = fig.add_axes((x, 0.337, 0.298, 0.355), facecolor="#11293c")
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        if j:
            for net, sheets in fills.items():
                for g in sheets.get(layer, []):
                    geometry(ax, g, color(net))
            for track in board.tracks:
                if track.layer == layer:
                    geometry(ax, _track_geom(track), color(track.net))
        else:
            for n, l, w, a, z in lanes["tracks"]:
                if layer == l:
                    geometry(ax, LineString([a, z]).buffer(w / 2), color(n))
        for f in board.footprints:
            for p in f.pads:
                if p.net and escape._on(p, layer):
                    fill = color(p.net)
                    geometry(ax, pad_poly(f, p, layer), fill if fill != board_cols[0] else "#9cbacc")
        holes = lanes["vias"] if j == 0 else [(v.net, v.x, v.y, v.size, v.drill) for v in board.vias]
        for n, u, v, size, drill in holes:
            ax.add_patch(Circle((u, v), size / 2, color=color(n), lw=0))
            ax.add_patch(Circle((u, v), drill / 2, color=bg, lw=0))
        for f in board.footprints:
            for p in f.pads:
                if p.drill and escape._on(p, layer):
                    ax.add_patch(Circle((p.x, p.y), p.drill / 2, color=bg, lw=0))
        ports = [p for r in records if (p := r.get("port")) and p["layer"] == layer]
        for p in ports:
            ax.add_patch(Circle((p["x"], p["y"]), 0.18, edgecolor=board_cols[2], fill=False, lw=1.1))
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
        ax.plot([x0 + 1, x0 + 3], [y1 - 0.8] * 2, color=ink, lw=2)
        ax.text(x0 + 2, y1 - 1.1, "2 mm", color=ink, ha="center", fontsize=8)
        caption = f"{len(ports)} {'proposed' if j == 0 else 'verified'} exits on this face"
        fig.text(x, 0.290, caption, color=dim, fontsize=11)
    for x, label, idx in [
        (0.034, "●   Initially blocked nets", 1),
        (0.267, "●   Hottest original branch", 3),
        (0.51, "○   Exit locations", 2),
        (0.707, "●   Other copper", 0),
    ]:
        fig.text(x, 0.215, label, color=board_cols[idx] if idx else "#9cbacc", fontsize=12, weight="bold")
    fig.text(
        0.034,
        0.132,
        f"At {st['I_out_A']:.3f} A internal load, widening the connected pilot lowered the highlighted branch’s estimated peak rise from {peak['rise_K']:.2f} K to {improved['rise_K']:.2f} K.",
        color=ink,
        fontsize=12,
    )
    fig.text(
        0.034,
        0.073,
        f"Isolated DC model with equal current per package pin. {len(module['unknown_current_nets'])} boundary currents remain unknown. Signal integrity and package temperatures need separate checks.",
        color=dim,
        fontsize=10.5,
    )
    fig.savefig(path.parent / "rows.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifests", "trials", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("case", type=int)
    parser.add_argument("group", type=int)
    args = parser.parse_args()
    manifest = sorted(args.manifests.glob("*/stage.json"))[args.case - 1]
    ctx = context(manifest, args.group)
    trial = args.trials / manifest.parent.name / "fallback" / f"g{args.group}" / "trial-3.kicad_pcb"
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    module = run(ctx, trial, dest)
    print("Recovered exits", len(module["ports"]))
    render(module, trial, args.case, args.group)
