# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A picture of the placement or of the finished board, made to be read by the designer (front red, back blue, ground grey)."""
import math

import numpy as np
from shapely.geometry import Polygon

from .design import pieces

FRONT, BACK, GROUND, SIGNAL_VIA = "#c8281e", "#1e50c8", "#707070", "#208040"


def draw(board, plan, path, net_names=False):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x0, y0, x1, y1 = board.area.bounds
    w, h = x1 - x0, y1 - y0
    scale = min(16 / w, 13 / h, 0.45)                       # inch per mm
    points = scale * 72
    fig, ax = plt.subplots(figsize=(w * scale + 0.6, h * scale + 0.6), dpi=110)

    def fill(shape, **style):
        for g in pieces(shape):
            if not g.is_empty:
                ax.fill(*g.exterior.xy, **style)
    for g in pieces(board.area):
        ax.plot(*g.exterior.xy, "k-", lw=1.2)
    if plan:
        for z in plan["pours"]:
            if z["prio"]:
                fill(Polygon(z["poly"]), color="#f2a29a" if z["layer"] == "F" else "#9ab8f2", alpha=0.8, lw=0)
        for _, layer, width, pts in plan["tracks"]:
            ax.plot(*zip(*pts), color=FRONT if layer == "F" else BACK, lw=max(0.5, width * points), alpha=0.75, solid_capstyle="round",
                    zorder=3 if layer == "F" else 2)
        for net, x, y, size, _ in plan["vias"]:
            ax.add_patch(plt.Circle((x, y), size / 2, color="#9a9a9a" if net == board.ground else SIGNAL_VIA, lw=0, zorder=4))
    for _, q, copper in board.pads():
        for layer, g in copper.items():
            fill(g, color=GROUND if q["net"] == board.ground else "#e0a030" if layer == "F" else "#50a0d0", lw=0, zorder=5, alpha=0.9)
    for p in board.placed():
        body = p.body()
        bx, by = body.bounds[2] - body.bounds[0], body.bounds[3] - body.bounds[1]
        fill(body, fill=False, ec="#404040" if p.pose[3] == "F" else "#3060c0", lw=0.6, zorder=6)
        size = max(4, min(10, 0.5 * min(bx, by) * points, 1.3 * max(bx, by) * points / max(1, len(p.ref))))
        ax.text(body.centroid.x, body.centroid.y, p.ref, fontsize=size, ha="center", va="center", zorder=8, weight="bold", clip_on=True,
                rotation=90 if by > 1.5 * bx else 0)
        for q in p.pads if net_names else ():
            if q["net"] and q["net"] != board.ground and not q["net"].startswith("unconnected-"):
                c = p.centre(q)
                ax.text(c.x, c.y, q["net"].split("/")[-1][:9], fontsize=4, ha="center", va="center", zorder=9, color="#003000", clip_on=True)
    ax.set_xlim(x0 - 0.5, x1 + 0.5)
    ax.set_ylim(y1 + 0.5, y0 - 0.5)
    ax.set_aspect("equal")
    step = max(1, round(w / 14))
    ax.set_xticks(np.arange(math.ceil(x0), x1, step))
    ax.set_yticks(np.arange(math.ceil(y0), y1, step))
    ax.tick_params(labelsize=6)
    ax.grid(lw=0.2)
    fig.tight_layout(pad=0.2)
    fig.savefig(path)
    plt.close(fig)
