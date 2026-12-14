# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect failed wire-first proposals without changing their copper.

Usage: stage_blockage.py ASSEMBLED FULL OUT [--attempt trial-3]
The CSV is a launch screen. Each row tests one pad in isolation, on its first
copper layer. A hit does not certify a route to a particular side or a legal
layer transition, nor prove an entire multi-pad tree is connectable. A miss
does not exclude a different width, a new pose, or an existing plated path.
"""

import argparse
import csv
import json
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import pad_poly
from haslam.stage import escape, wire
from haslam.stage.copper import net_clearance


def pieces(g):
    if g.is_empty:
        return
    if g.geom_type == "Polygon":
        yield g
    else:
        for child in getattr(g, "geoms", []):
            yield from pieces(child)


def domains(board, entry, proposals, *, minimum=False, omit=None):
    """Track centre and through-via centre domains, excluding all own proposals.

    The hole test covers off-pad launches and all layers. As with the channel
    finder, KiCad must still check pair-specific rules and actual emitted copper.
    """
    net = entry["net"]
    cu = board.stackup.copper
    rules = board.rules
    bound = unary_union(board.outline)
    inside = escape.inside(board, bound)
    obs = escape.obstacles(board, {}, net, bound)
    floors, gaps = escape.layer_floors(board, [net], cu)
    _, size, drill = escape._spec(board, net)
    if minimum:
        size, drill = escape.compact_via(rules, size, drill)
    hc, hh = rules.hole_clearance or 0.0, rules.hole_to_hole or 0.0
    clear = net_clearance(board, net)
    region = wire.envelope(board, cu).buffer(
        max(net_clearance(board, p.net) for f in board.footprints for p in f.pads if p.net)
    )
    for n, lay, w, a, b in proposals.get("tracks", []):
        if n != net and n != omit:
            obs[lay].append(("track", n, max(clear, net_clearance(board, n)), LineString([a, b]).buffer(w / 2)))
    holes = [Point(p.x, p.y).buffer(p.drill / 2) for f in board.footprints for p in f.pads if p.drill]
    for n, x, y, s, d in proposals.get("vias", []):
        if n != net and n != omit:
            holes.append(Point(x, y).buffer(d / 2))
            for lay in cu:
                obs[lay].extend(
                    [
                        ("via", n, max(clear, net_clearance(board, n)), Point(x, y).buffer(s / 2)),
                        ("hole", n, hc, Point(x, y).buffer(d / 2)),
                    ]
                )
    barred_vias = [hole.buffer(hh + drill / 2) for hole in holes]
    tracks = {}
    for layer in cu:
        width = (
            floors[net, layer]
            if minimum
            else max(entry["w_mm"], floors[net, layer], escape._current_width(board, entry.get("current_A"), layer))
        )
        barred = []
        for kind, _, gap, shape in obs[layer]:
            if kind in {"hole", "wire_keepout", "via_keepout"}:
                radius = gap + size / 2
            else:
                gap = max(gap, gaps[net, layer])
                radius = max(gap + size / 2, hc + drill / 2)
            if kind != "wire_keepout":
                barred_vias.append(shape.buffer(radius))
            if kind != "via_keepout":
                barred.append(shape.buffer(gap + width / 2))
        free = inside.buffer(-width / 2).difference(unary_union(barred))
        tracks[layer] = (width, list(pieces(free)), region.buffer(clear + width / 2, join_style=2))
    return tracks, inside.buffer(-size / 2).difference(unary_union(barred_vias))


def probe(dom, layer, pad, *, edge=False):
    """Would an isolated pad launch reach beyond the stage hull or a via site?

    'edge' only asks if a full-width round end can overlap a pad while
    its centre lies off pad. Require a quarter-width radial lap as a
    diagnostic heuristic. No permission to use reduced widths is implied.
    """
    tracks, sites = dom
    width, free, region = tracks[layer]
    start = pad.buffer(width / 4) if edge else pad
    reached = unary_union([s for s in free if s.intersection(start).area > 1e-9])
    via = sites.intersection(reached)
    status = (
        "outside"
        if reached.difference(region).area > 1e-9
        else "via_candidate"
        if via.area > 1e-9
        else "pocket"
        if reached.area
        else "no_start"
    )
    return status, reached, via


def pins(board, entry):
    # A failing 'exit' on a joined tree is a net-level failure. Test every
    # pad in that case. Otherwise focus on the terminals that failed to join.
    missed = set(entry["walled"]) - {"exit"}
    for f in board.footprints:
        for p in f.pads:
            if p.net != entry["net"] or (missed and f"{f.ref}.{p.number}" not in missed):
                continue
            layer = next(l for l in board.stackup.copper if escape._on(p, l))
            yield f, p, layer, pad_poly(f, p, layer)


def study(assembled, full, attempt):
    for case, path in enumerate(sorted(assembled.glob("*/stage.json")), 1):
        for group, g in enumerate(json.loads(path.read_text())["groups"]):
            if "error" not in g:
                continue
            trial = full / path.parent.name / "fallback" / f"g{group}" / attempt
            if not trial.with_suffix(".channels.json").exists():
                continue
            proposals = json.loads(trial.with_suffix(".channels.json").read_text())
            board = load(str(trial.with_suffix(".kicad_pcb")))
            for idx, e in enumerate(proposals["nets"], 1):
                if not e["walled"]:
                    continue
                fixed = domains(board, e, proposals)
                blank = domains(board, e, {})
                narrow = domains(board, e, {}, minimum=True)
                cache = {}
                for node, (f, p, layer, pad) in enumerate(pins(board, e), 1):
                    row = dict(
                        case=case,
                        group=group,
                        channel=idx,
                        pad_index=node,
                        scope="missed_pad" if set(e["walled"]) - {"exit"} else "exit_tree",
                        layer=layer,
                        width_mm=round(fixed[0][layer][0], 5),
                        current_A=e["current_A"],
                        min_mm=round(narrow[0][layer][0], 5),
                        proposed=probe(fixed, layer, pad)[0],
                        pads_only=probe(blank, layer, pad)[0],
                        edge_overlap=probe(blank, layer, pad, edge=True)[0],
                        minimum_probe=probe(narrow, layer, pad)[0],
                    )
                    witnesses = []
                    if row["proposed"] == "pocket" and row["pads_only"] == "outside":
                        witnesses = single_removals(board, proposals, e, layer, pad, fixed, cache)
                    row["removed_channel"] = " ".join(map(str, witnesses))
                    yield row, (board, proposals, e, f, p, layer, pad, fixed, blank, narrow)


def single_removals(board, proposals, e, layer, pad, fixed, cache):
    """Rip up each foreign channel bordering a pocket, keeping all others fixed.

    Only witnesses found here are informative. A blocked launch with no
    witness may require removing multiple channels or moving a component.
    """
    _, pocket, _ = probe(fixed, layer, pad)
    width = fixed[0][layer][0]
    candidates = set()
    for n, lay, w, a, b in proposals["tracks"]:
        if (
            n != e["net"]
            and lay == layer
            and pocket.distance(LineString([a, b]))
            <= (w / 2 + width / 2 + max(net_clearance(board, n), e["clearance_mm"]) + 0.001)
        ):
            candidates.add(n)
    for n, x, y, s, d in proposals["vias"]:
        if n != e["net"] and pocket.distance(Point(x, y)) <= (
            max(s / 2 + max(net_clearance(board, n), e["clearance_mm"]), d / 2 + (board.rules.hole_clearance or 0.0))
            + width / 2
            + 0.001
        ):
            candidates.add(n)
    for i, other in enumerate(proposals["nets"], 1):
        n = other["net"]
        if n in candidates:
            if n not in cache:
                cache[n] = domains(board, e, proposals, omit=n)
            if probe(cache[n], layer, pad)[0] == "outside":
                yield i


def examples(cases):
    """Select contrasting launch failures, independent of project or net names."""
    from collections import Counter

    def witness_ids(row):
        for number in row["removed_channel"].split():
            yield (row["case"], row["group"], int(number))

    hits = Counter(key for row, _ in cases for key in witness_ids(row))
    found = {}
    for row, data in cases:
        if row["layer"] != "F.Cu":
            continue
        if row["minimum_probe"] == "pocket":
            found.setdefault("pocket", (row, data, None, 0))
        elif (
            row["proposed"] == "no_start" and row["edge_overlap"] == "no_start" and row["minimum_probe"] == "outside"
        ):
            val = row["width_mm"] / row["min_mm"]
            if "width" not in found or val < found["width"][0]["width_mm"] / found["width"][0]["min_mm"]:
                found["width"] = (row, data, None, 0)
        else:
            for key in witness_ids(row):
                label = "single" if hits[key] == 1 else "shared"
                if label not in found or found[label][-1] < hits[key]:
                    found[label] = (row, data, key[-1], hits[key])
    return [(k, *found[k]) for k in ("pocket", "single", "shared", "width") if k in found]


def render(cases, output):
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Circle
    from shapely.geometry import box
    from stage_render import geometry

    examples_ = examples(cases)
    if not examples_:
        return
    ink, dim, teal, amber, danger = "#f4f6fc", "#a9bfce", "#6defcf", "#ffce65", "#ff786b"
    bg, cell, track, pad_color = "#0c1926", "#132638", "#487392", "#8da3b7"
    h = 2.40 + 2.96 * len(examples_)
    fig = plt.figure(figsize=(12.6, h), facecolor=bg)

    def text(x, y, label, color=ink, size=10, bold=False, **kwargs):
        fig.text(
            x / 12.6,
            1 - y / h,
            label,
            color=color,
            fontsize=size,
            weight="bold" if bold else "normal",
            va="top",
            **kwargs,
        )

    def rule(y):
        fig.add_artist(Line2D([0.45 / 12.6, 12.15 / 12.6], [1 - y / h] * 2, color="#315066", lw=0.8))

    text(0.45, 0.30, "Why the exit search stalled", size=24, bold=True)
    text(
        0.45,
        0.80,
        "Front copper   /   Unresolved stages   /   Geometry from routing proposals before refill",
        dim,
        11,
    )
    for x, color, label in (
        (0.45, amber, "Selected pad"),
        (2.43, danger, "Channel tested for removal"),
        (5.65, track, "Other routes"),
        (7.57, pad_color, "Other pads"),
        (9.26, teal, "Reachable track centres"),
    ):
        text(x, 1.16, "●", color, 11)
        text(x + 0.22, 1.19, label, ink, 9)
    text(0.45, 1.59, "FAILED PROPOSAL", dim, 9, True)
    text(4.29, 1.59, "GEOMETRY TEST", dim, 9, True)
    text(8.19, 1.59, "WHAT THE ROUTER CAN TRY", dim, 9, True)
    for i, (kind, row, data, witness, count) in enumerate(examples_):
        board, proposals, e, fp, p, layer, pad, fixed, blank, narrow = data
        drop = proposals["nets"][witness - 1]["net"] if witness else None
        changed = domains(board, e, proposals, omit=drop) if witness else narrow
        # Limit each viewport to the component and the surrounding routing
        # throat, centred towards the outside edge for peripheral pins.
        px, py = pad.centroid.coords[0]
        dx, dy = px - fp.x, py - fp.y
        width = max(pad.bounds[2] - pad.bounds[0], pad.bounds[3] - pad.bounds[1])
        span = max(3.6, min(7.8, width * 5.5))
        px += max(-span * 0.15, min(span * 0.15, dx * 0.25))
        py += max(-span * 0.15, min(span * 0.15, dy * 0.25))
        view = box(px - span * 0.5, py - span / 3, px + span * 0.5, py + span / 3)
        y = 1.84 + i * 2.96
        rule(y)
        for col, dom in enumerate((fixed, changed)):
            x = 0.45 + col * 3.84
            ax = fig.add_axes([x / 12.6, 1 - (y + 0.16 + 2.4) / h, 3.6 / 12.6, 2.4 / h], facecolor=cell)
            ax.set_aspect("equal")
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_visible(False)
            ax.set_xlim(view.bounds[0], view.bounds[2])
            ax.set_ylim(view.bounds[3], view.bounds[1])
            for f in board.footprints:
                for terminal in f.pads:
                    if escape._on(terminal, layer):
                        g = pad_poly(f, terminal, layer)
                        if g.intersects(view):
                            geometry(ax, g, pad_color)
                            if terminal.drill:
                                ax.add_patch(Circle((terminal.x, terminal.y), terminal.drill / 2, color=bg, lw=0))
            if not col or witness:
                for n, lay, w, a, b in proposals["tracks"]:
                    if lay == layer and (not col or n != drop):
                        g = LineString([a, b]).buffer(w / 2)
                        if g.intersects(view):
                            geometry(ax, g, danger if n == drop else track)
                for n, vx, vy, s, d in proposals["vias"]:
                    if not col or n != drop:
                        ax.add_patch(Circle((vx, vy), s / 2, color=danger if n == drop else track, lw=0))
                        ax.add_patch(Circle((vx, vy), d / 2, color=bg, lw=0))
            geometry(ax, pad, amber)
            status, reached, _ = probe(dom, layer, pad)
            if not reached.is_empty:
                geometry(ax, reached.intersection(view), teal + "50")
                for shape in pieces(reached):
                    for ring in [shape.exterior, *shape.interiors]:
                        ax.plot(*ring.xy, color=teal, lw=1.05, zorder=4)
            ax.plot(*pad.exterior.xy, color=amber, lw=1.6, zorder=5)
            # A scale bar in actual model units, identical for both panels.
            unit = 1 if span > 5 else 0.5
            xx, yy = px + span * 0.445, py + span * 0.28
            ax.plot([xx - unit, xx], [yy] * 2, color=bg, lw=4, zorder=6)
            ax.plot([xx - unit, xx], [yy] * 2, color=ink, lw=2, zorder=7)
            ax.text(
                xx - unit / 2,
                yy - 0.035 * span,
                f"{unit:g} mm",
                color=ink,
                ha="center",
                fontsize=7.4,
                bbox=dict(fc=bg, ec="none", pad=1.5),
                zorder=8,
            )
            title = (
                "Start blocked"
                if status == "no_start"
                else "Local pocket"
                if status == "pocket"
                else "Beyond stage"
                if status == "outside"
                else "Via candidate"
            )
            text(x, y + 2.65, f"{dom[0][layer][0]:.3f} mm   /   {title}", teal if status == "outside" else dim, 9)
        text(
            8.19,
            y + 0.20,
            f"CASE {row['case']:02}     GROUP {row['group']}     CHANNEL {row['channel']}",
            teal,
            9,
            True,
        )
        if kind == "pocket":
            heading = "Enclosed pad"
            note = "Removing all routes and using the\nfabrication minimum still leaves a\nclosed pocket with no via site."
            action = "Check the footprint and permitted\nvia technology before rerouting."
        elif kind == "width":
            heading = "Width at the pad"
            note = "Even with routes removed, a full-width\ncentreline cannot start on this pad.\nA minimum-width test opens a path."
            action = "Try a short taper. Verify current\ndensity and heating after refill."
        elif kind == "single":
            heading = "One route in the way"
            note = f"Removing channel {witness} alone opens a\npath beyond the stage at the original\nwidth. The red route needs a new path."
            action = "Reserve the pad launch first, then\nreroute the displaced channel."
        else:
            heading = "A shared bottleneck"
            note = f"Removing channel {witness} gives {count} pads\nan exit path when tested individually.\nThe image shows one of those pads."
            action = "Route the affected nets together.\nCheck for competition at the exit."
        text(8.19, y + 0.52, heading, size=14, bold=True)
        text(8.19, y + 0.96, note, dim, 10, linespacing=1.45)
        text(8.19, y + 1.99, action, ink, 10, True, linespacing=1.45)
    rule(h - 0.56)
    text(
        0.45,
        h - 0.33,
        "Paired views share a scale. A possible path to any edge does not certify the required side, simultaneous routing or current capacity.",
        dim,
        9,
    )
    fig.savefig(output, dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("assembled", "full", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--attempt", default="trial-3")
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    cases = list(study(args.assembled, args.full, args.attempt))
    if not cases:
        raise RuntimeError("No failed channels for this attempt")
    with (args.out / "launches.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(cases[0][0]))
        writer.writeheader()
        writer.writerows(row for row, _ in cases)
    render(cases, args.out / "unresolved.png")


if __name__ == "__main__":
    main()
