# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local front-layer comparison of two reserve() attempts. Requires Matplotlib."""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, PathPatch
from matplotlib.path import Path as PlotPath
from shapely.geometry import Point
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of, pad_poly
from haslam.stage.copper import _track_geom


def geometry(ax, shape, color):
    if shape.is_empty:
        return
    if shape.geom_type != "Polygon":
        for part in getattr(shape, "geoms", []):
            geometry(ax, part, color)
        return
    shape = orient(shape)
    path = PlotPath.make_compound_path(*(PlotPath(list(r.coords), closed=True)
                                       for r in [shape.exterior, *shape.interiors]))
    ax.add_patch(PathPatch(path, facecolor=color, linewidth=0))


def panel(ax, path, title, focus):
    board = load(str(path))
    channels = json.loads(path.with_suffix(".channels.json").read_text())
    layer = board.stackup.copper[0]
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(title, loc="left", color="#e3edf2", fontsize=15, pad=14)
    bounds = []
    for net, layers in fills_of(str(path)).items():
        for g in layers.get(layer, []):
            bounds.extend([Point(*g.bounds[:2]), Point(*g.bounds[2:])])
            geometry(ax, g, "#27475b")
    for t in board.tracks:
        if t.layer == layer:
            geometry(ax, _track_geom(t), "#486780")
    for f in board.footprints:
        for p in f.pads:
            if layer in p.layers:
                geometry(ax, pad_poly(f, p, layer), "#ffba58" if p.net in focus else "#7b9aab")
    for via in board.vias:
        for radius, color in [(via.size/2, "#a4bfce"), (via.drill/2, "#0c1a27")]:
            ax.add_patch(Circle((via.x, via.y), radius, color=color, lw=0))
    for net, lay, w, a, b in channels["tracks"]:
        if lay == layer:
            ax.plot(*zip(a, b), color="#ffba58" if net in focus else "#53e3c4",
                    linewidth=2.8, solid_capstyle="round")
    for r in channels["nets"]:
        p = r.get("port")
        if p and p["layer"] == layer:
            ax.scatter(p["x"], p["y"], s=70, edgecolors="#ffffff", linewidths=1.4, zorder=4,
                       facecolors="#ffba58" if r["net"] in focus else "#53e3c4")
    return bounds + [Point(p.x, p.y) for f in board.footprints for p in f.pads] + [
        Point(p["x"], p["y"]) for r in channels["nets"] if (p := r.get("port"))]


def render(before, after, out):
    focus = {r["net"] for r in json.loads(before.with_suffix(".channels.json").read_text())["nets"]
             if not r.get("port")}
    fig, axes = plt.subplots(1, 2, figsize=(12, 7), facecolor="#0c1a27")
    fig.subplots_adjust(left=.055, right=.945, bottom=.17, top=.78, wspace=.16)
    fig.text(.055, .9, "A route out for the blocked pad", fontsize=25, color="white", weight="bold")
    fig.text(.055, .84, "Front copper    /    Matched core and scale    /    Isolated interface study",
             fontsize=12, color="#a4bfce")
    points = panel(axes[0], before, "01    Fixed copper", focus)
    points += panel(axes[1], after, "02    Rerouted and refilled", focus)
    x0, y0, x1, y1 = unary_union(points).buffer(1).bounds
    for ax in axes:
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
    fig.text(.055, .096, "●  Blocked net", color="#ffba58", fontsize=12)
    fig.text(.26, .096, "●  Other exit paths", color="#53e3c4", fontsize=12)
    fig.text(.51, .096, "○  Boundary port", color="white", fontsize=12)
    fig.text(.055, .04, "Paths show centerlines. The fixed-copper panel overlays routing proposals on the original fill.",
             color="#a4bfce", fontsize=10)
    fig.savefig(out, dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    render(*map(Path, sys.argv[1:]))
