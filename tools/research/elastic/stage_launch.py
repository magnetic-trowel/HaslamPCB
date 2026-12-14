# SPDX-License-Identifier: GPL-3.0-or-later
"""Retry an isolated pose with distinct physical targets and measured branch widening.

Usage: stage_launch.py MANIFESTS SAVED_TRIALS OUT CASE GROUP
CASE is one-based in sorted manifest order. GROUP is zero-based.
"""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.physics.feeds import pad_currents
from haslam.route import critical_write, drc
from haslam.stage import interface, wire
from haslam.stage.dc_screen import qualify, screen, width_feedback
from haslam.stage.launch import terminal_faces
from haslam.stage.options import operating_facts
from stage_flex import planar_proposal, supported
from stage_negotiate import output_audit
from stage_synth import boundary_currents, export, measured_quotes, source_circuit


def context(manifest, group):
    data = json.loads(manifest.read_text())
    src = Path(data["board"])
    full = source_circuit(src, load(str(src.parent / "stage.work" / "board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]: s for s in build(full, facts=False)["structures"]}
    cells = [by[k] for k in data["groups"][group]["cells"]]
    checks = interface.InterfaceChecks()
    contract = checks.contract(full, cells)
    refs = {r for _, r in contract.parts}
    currents = boundary_currents(full, refs, contract.external, facts, include_internal=True)
    branches = boundary_currents(full, refs, set(), facts, include_internal=True)
    return SimpleNamespace(
        src=src,
        full=full,
        facts=facts,
        cells=cells,
        checks=checks,
        contract=contract,
        currents=currents,
        branches=branches,
        injection=pad_currents(full, facts),
    )


def write_checked(t, path, ports, policy, *, required=()):
    """Independent final refill and exact source, exit and nominal current checks."""
    b = load(str(path))
    report = path.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(path, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"failed refill {verdict}")
    t.contract.check(b)
    fills = t.checks.fills(path)
    if len(ports) != len(t.contract.external) or {r["net"] for r in ports} != t.contract.external:
        raise ValueError("missing or duplicated port")
    for row in ports:
        if row["port"]["current_A"] != t.currents.get(row["net"]):
            raise ValueError("changed current")
    interface._verify_ports(path, ports, fills=fills)
    audit = output_audit(b, t.cells, t.facts, ports)
    if any(not a["meets_full_output"] for a in audit):
        raise ValueError("undersized declared output")
    dc = qualify(screen(b, fills, ports, t.injection))
    if not supported(dc, required):
        raise ValueError(f"nominal overload or dropped coverage {dc['over_limit']}")
    quotes = measured_quotes(path, [c["id"] for c in t.cells], t.facts, report, fills=fills)
    m = export(path, t.cells, quotes, 1.0, outside_of=t.full, interface=dict(nets=ports), fills=fills)
    m.update(
        source=dict(board=str(t.src), stage_board=str(path)),
        output_audit=audit,
        dc_screen=dc,
        interface_policy=policy,
        capacity_verified=False,
    )
    (path.parent / "candidate.json").write_text(json.dumps(m, allow_nan=False))
    return m


def checked_growth(t, src, dst, ports, targets, *, additions=(), extra_zones=()):
    """Do not commit the trial if a pour masks a pad or blocks another landing."""
    b = load(str(src))
    zones = wire.reinforce(b, targets, max([z.priority or 0 for z in b.zones] + [0]))
    zones.extend(extra_zones)
    critical_write.stage(src, dst.parent, dst.stem)
    with critical_write.seeded_uuids(critical_write.uuid_seed(src.read_bytes().hex(), zones, additions)):
        critical_write.append_items(
            dst, dst, zones=zones, vias=[(*v, critical_write.new_uuid(), False) for v in additions]
        )
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"failed growth {verdict}")
    t.contract.check(load(str(dst)))
    return wire.movable_ports(dst, t.cells, t.full, t.checks, ports)


def spread_tree(t, dest, pose):
    """Pilot a constrained multi-output tree, then size it using simultaneous branch demands.

    Final exit sizing covers both the actual source balance and the full
    declared output. Only the source balance excites the nominal DC check.
    """
    from haslam.intent.facts import typical
    from haslam.stage import escape
    from stage_negotiate import reinforce_switch

    dest.mkdir(parents=True, exist_ok=True)
    source = t.src.parent / "stage.work" / f"g{pose[0]}" / pose[1]
    blank = dest / "pose.kicad_pcb"
    try:
        wire.spread_pose(source, blank, t.cells, original=t.full, silk=True, corridor=True)
    except ValueError as error:
        if "no distinct expanded" not in str(error):
            raise
        blank = source
    sizing = dict(t.currents)
    for c in t.cells:
        amps = typical(t.facts.get("cells", {}).get(c["id"], {}).get("I_out_A"))
        if amps and c.get("vout") in t.contract.external:
            net = c["vout"]
            sizing[net] = max(sizing.get(net, 0.0), amps)
    pilot = dest / "wire.kicad_pcb"
    grid = 0.075
    ch = wire.route(blank, pilot, t.cells, t.full, sizing, t.checks, grid=grid, adaptive=True, compact=True)
    ports = ch["nets"]
    for e in ports:
        e["port"]["current_A"] = e["current_A"] = t.currents.get(e["net"])
    b = load(str(pilot))
    first = qualify(screen(b, t.checks.fills(pilot), ports, t.injection))
    required = {r["net"] for r in first["results"] if r["state"] == "nominal"}
    required.update(
        tr.net for tr in b.tracks if tr.width + 0.0001 < escape._current_width(b, t.branches.get(tr.net), tr.layer)
    )
    zones = wire.reservoir(b, t.cells, ports)
    priority = max([z.priority or 0 for z in b.zones] + [0])
    targets = {}
    for row in first["results"]:
        if row["state"] != "nominal":
            continue
        n = row["net"]
        layers = {tr.layer for tr in b.tracks if tr.net == n}
        if not layers:
            continue
        # A symmetrical spreading band around the rated conductor. Give
        # clipping at least two process line widths on each side.
        w = max(escape._current_width(b, t.branches.get(n), l) for l in layers)
        targets[n] = w + max(w, 4 * b.rules.track_min)
    zones.extend(wire.reinforce(b, targets, priority + len(zones)))
    additions = []
    for row in first["results"]:
        if row.get("max_via_util", 0.0) <= 1:
            continue
        cell = next((c for c in t.cells if c["sw"] == row["net"]), None)
        if cell is None:
            continue
        more, holes = reinforce_switch(b, cell, dict(I_out_A=t.branches[cell["sw"]]), grid)
        for zone in more:
            zones.append((*zone[:4], priority + len(zones) + 1, *zone[5:]))
        additions.extend(holes)
    dst = dest / "plus.kicad_pcb"
    checked_growth(t, pilot, dst, ports, {}, additions=additions, extra_zones=zones)
    policy = dict(
        method="wire",
        adaptive=True,
        compact=True,
        before=first,
        targets_mm=targets,
        added_vias=len(additions),
        sizing_A=sizing,
    )
    return write_checked(t, dst, ports, policy, required=required)


def run(t, trial, dest):
    dest.mkdir(exist_ok=True, parents=True)
    b = load(str(trial))
    fps = terminal_faces(b, b.footprints)
    duplicates = sum(len(f.pads) - len(v.pads) for f, v in zip(b.footprints, fps))
    planar = planar_proposal(b, t.branches, t.contract.external, "all", compact=False)
    pilot = dest / "pilot.kicad_pcb"
    lanes = wire.route(trial, pilot, t.cells, t.full, t.currents, t.checks, planar=planar)
    ports = lanes["nets"]
    routed = load(str(pilot))
    before = qualify(screen(routed, t.checks.fills(pilot), ports, t.injection))
    policy = dict(method="wire", redundant_targets=duplicates, planar=sorted(planar), before=before)
    path = pilot
    if before["over_limit"]:
        path = dest / "wider.kicad_pcb"
        widths = width_feedback(before["results"], routed.tracks)
        # Allow one minimum track on each side for clipping at the next refill.
        targets = {n: w + 2 * b.rules.track_min for n, w in widths.items()}
        checked_growth(t, pilot, path, ports, targets)
        policy["targets_mm"] = targets
    required = {r["net"] for r in before["results"] if r["state"] == "nominal"}
    return write_checked(t, path, ports, policy, required=required)


def render(module, case, group):
    """Paired front-layer views with net names withheld and physical copper widths."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle
    from shapely.geometry import box
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import fills_of, pad_poly
    from haslam.stage import escape
    from haslam.stage.copper import _track_geom
    from stage_render import geometry

    policy = module["interface_policy"]
    before = {r["net"]: r for r in policy["before"]["results"] if r.get("over_limit")}
    after = {r["net"]: r for r in module["dc_screen"]["results"] if r["net"] in before}
    path = Path(module["source"]["stage_board"])
    b = load(str(path))
    layer = b.stackup.copper[0]
    shapes = [_track_geom(t) for t in b.tracks if t.net in before and t.layer == layer]
    if not shapes:
        return
    labels = sorted(before)
    colors = dict(zip(labels, ["#ffce65", "#6defcf", "#ac97ff", "#ff9277"]))
    ink, dim, bg = "#f4f6fc", "#abc4d4", "#0c1926"
    bounds = unary_union(shapes).buffer(1.1).bounds
    cx, cy = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
    span = max(bounds[2] - bounds[0], (bounds[3] - bounds[1]) * 1.6)
    view = box(cx - span / 2, cy - span / 3.2, cx + span / 2, cy + span / 3.2)
    fig = plt.figure(figsize=(12.6, 7.3), facecolor=bg)
    fig.text(0.04, 0.90, "Copper growth after the first connected route", fontsize=21, color=ink, weight="bold")
    fig.text(
        0.04,
        0.838,
        f"Case {case:02}   /   Group {group}      •      Front copper after refill      •      {policy['redundant_targets']} redundant router targets removed, all physical pads retained",
        fontsize=11,
        color=dim,
    )
    for i, (src, title, rows) in enumerate(
        (
            (path.parent / "pilot.kicad_pcb", "First connected route", before),
            (path, "After local reinforcement", after),
        )
    ):
        x0 = 0.04 + i * 0.47
        fig.text(x0, 0.748, title, color=ink, weight="bold", fontsize=14)
        ax = fig.add_axes((x0, 0.240, 0.45, 0.485), facecolor="#142738")
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        board = load(str(src))
        for net, layers in fills_of(str(src)).items():
            for g in layers.get(layer, []):
                geometry(ax, g, colors.get(net, "#314e63"))
        for f in board.footprints:
            for p in f.pads:
                if escape._on(p, layer):
                    geometry(ax, pad_poly(f, p, layer), colors.get(p.net, "#7e97ae"))
        for track in board.tracks:
            if track.layer == layer:
                geometry(ax, _track_geom(track), colors.get(track.net, "#53718d"))
        for v in board.vias:
            ax.add_patch(Circle((v.x, v.y), v.size / 2, color=colors.get(v.net, "#53718d"), lw=0))
            ax.add_patch(Circle((v.x, v.y), v.drill / 2, color=bg, lw=0))
        ax.set_xlim(view.bounds[0], view.bounds[2])
        ax.set_ylim(view.bounds[3], view.bounds[1])
        xx, yy = cx + span * 0.44, cy + span * 0.26
        ax.plot([xx - 1, xx], [yy, yy], color=bg, lw=5)
        ax.plot([xx - 1, xx], [yy, yy], color=ink, lw=2)
        ax.text(
            xx - 0.5,
            yy - span * 0.025,
            "1 mm",
            color=ink,
            ha="center",
            fontsize=8,
            bbox=dict(fc=bg, ec="none", pad=1.5),
        )
        for k, n in enumerate(labels[:2]):
            row = rows[n]
            fig.text(
                x0 + k * 0.225,
                0.181,
                f"●   {row['rise_K']:.2f} K    /    {row['loss_W'] * 1000:.2f} mW",
                fontsize=11,
                color=colors[n],
                weight="bold",
            )
    fig.text(
        0.04,
        0.095,
        "Estimated peak rise and loss for each highlighted branch, using identical loads. The estimates exclude package heat.",
        fontsize=10,
        color=dim,
    )
    fig.text(
        0.04,
        0.047,
        f"{len(module['ports'])} exits checked after refill. {len(module['unknown_current_nets'])} boundary currents remain unknown.",
        fontsize=10,
        color=dim,
    )
    fig.savefig(path.parent / "branches.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifests", "trials", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("case", type=int)
    parser.add_argument("group", type=int)
    parser.add_argument("--attempt", default="trial-3")
    parser.add_argument(
        "--tree-pose",
        choices=("alone", "seed"),
        help="retry the whole tree from the isolated or optimization pose",
    )
    a = parser.parse_args()
    manifest = sorted(a.manifests.glob("*/stage.json"))[a.case - 1]
    source = a.trials / manifest.parent.name / "fallback" / f"g{a.group}" / f"{a.attempt}.kicad_pcb"
    t = context(manifest, a.group)
    if a.tree_pose:
        pose = "alone.kicad_pcb" if a.tree_pose == "alone" else "cell-0-parent-0/t0/poses.kicad_pcb"
        module = spread_tree(t, a.out.resolve(), (a.group, pose))
    else:
        module = run(t, source, a.out.resolve())
        render(module, a.case, a.group)
    print("Isolated exits", len(module["ports"]))
