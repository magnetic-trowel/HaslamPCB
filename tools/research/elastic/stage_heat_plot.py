# SPDX-License-Identifier: GPL-3.0-or-later
"""Private switch copper view. Arguments are two matched g*/result.json files, then an output path."""
import json
from pathlib import Path
import sys

import matplotlib.pyplot as plt
from shapely.geometry import Point
from shapely.ops import unary_union

from stage_render import geometry, load, fills_of, pad_poly, _track_geom


def snapshot(record):
    module = json.loads(record.read_text())["module"]
    case = json.loads((record.parent.parent / "sheet.json").read_text())
    sheet = next(r for r in case if r["cells"] == module["cells"])
    sw, = (n for n, role in module["roles"].items() if role == "sw")
    row = next(r for r in sheet["nets"] if r["net"] == sw)
    path = module["source"]["stage_board"]
    b = load(path)
    traces = [t for t in b.tracks if t.net == sw]
    layer, = set(t.layer for t in traces)
    width, = set(t.width for t in traces)
    return module, b, layer, sw, fills_of(path), width, row


def plot(before, after, output):
    data = [snapshot(p) for p in (before, after)]
    assert data[0][0]["cells"] == data[1][0]["cells"] and data[0][2:4] == data[1][2:4]
    fig, axes = plt.subplots(1, 2, figsize=(12, 7), facecolor="#101d2c")
    fig.subplots_adjust(left=.04, right=.96, wspace=.14, bottom=.23, top=.78)
    fig.text(.05, .9, "Sizing the switch trace for internal current", color="white", weight="bold", fontsize=23)
    fig.text(.05, .842, f'{data[0][2]}   /   Same placement and load   /   Nominal DC sheet model   /   Isolated KiCad refill',
             color="#c7d7e5", fontsize=12)
    extent = []
    for i, (ax, (m, b, layer, sw, fills, w, row)) in enumerate(zip(axes, data)):
        ax.set_aspect("equal")
        ax.set_axis_off()
        for net, layers in fills.items():
            for p in layers.get(layer, []):
                geometry(ax, p, "#224e62")
                extent.append(p)
        for t in b.tracks:
            if t.layer == layer:
                geometry(ax, _track_geom(t), "#ff994f" if t.net == sw else "#4dc9bf")
                extent.append(_track_geom(t))
        for f in b.footprints:
            for p in f.pads:
                if layer in p.layers or "*.Cu" in p.layers:
                    g = pad_poly(f, p, layer)
                    geometry(ax, g, "#ffc184" if p.net == sw else "#91afc3")
                    extent.append(g)
        for v in b.vias:
            geometry(ax, Point(v.x, v.y).buffer(v.size/2), "#adc7da")
            geometry(ax, Point(v.x, v.y).buffer(v.drill/2), "#101d2c")
        for rec in m["escapes"]:
            p = rec["port"]
            if p["layer"] == layer:
                ax.scatter(p["x"], p["y"], s=110, facecolor="none", edgecolor="white", linewidth=1.5, zorder=9)
        x = .05 + i*.49
        fig.text(x, .182, ("Internal sizing" if i else "Boundary sizing") + f"  /  {w:.3f} mm", color="white",
                 fontsize=15, weight="bold")
        fig.text(x, .12, f'{row["rise_K"]:.1f} K rise     {row["drop_mV"]:.2f} mV drop     {1000*row["loss_W"]:.2f} mW',
                 color="#c7d7e5", fontsize=13)
    a, b, c, d = unary_union(extent).buffer(.45).bounds
    for ax in axes:
        ax.set_xlim(a, c)
        ax.set_ylim(d, b)
    fig.text(.05, .038, "●  Switch copper", color="#ffb478", fontsize=11)
    fig.text(.25, .038, "●  Other tracks", color="#4dc9bf", fontsize=11)
    fig.text(.44, .038, "○  External exit", color="white", fontsize=11)
    fig.text(.63, .038, "Values apply to the switch net only.", color="#a2b8c7", fontsize=11)
    fig.savefig(output, dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    plot(*map(Path, sys.argv[1:]))
