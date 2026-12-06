# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw written boards of a stage A/B side by side, the stage modules outlined.

    PYTHONPATH=haslam/src python stage_draw.py RUNS_DIR BOARD [--seed 0] [--arms none,auto] [--out PNG]

RUNS_DIR/<arm>/<board>-s<seed>/{board.kicad_pcb, report.json}. Per arm one panel: board outline, zones (filled
outline, light), tracks by layer, vias, pads; each stage module (report stages.placed) outlined: the hull of its parts'
pads and its zones (elastic:<stage name>:...), labelled with its name and the cells' hot-loop nH (loops_stage.json if
present, else the report's metrics).
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from shapely.geometry import MultiPoint  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

LAYER_COLOR = {"F.Cu": "#c0392b", "B.Cu": "#2e6fd1", "In1.Cu": "#2e9e4f", "In2.Cu": "#b07c18"}


def panel(ax, d, title):
    from haslam.board.kicad_file import load
    f = os.path.join(d, "board.kicad_pcb")
    b = load(f)
    rep = json.load(open(os.path.join(d, "report.json"))) if os.path.exists(os.path.join(d, "report.json")) else {}
    for o in b.outline or []:
        x, y = o.exterior.xy
        ax.plot(x, y, color="k", lw=0.8)
    for z in b.zones:
        if z.outline is None:
            continue
        c = LAYER_COLOR.get((z.layers or ["F.Cu"])[0], "#888")
        for p in getattr(z.outline, "geoms", [z.outline]):
            x, y = p.exterior.xy
            ax.fill(x, y, facecolor=c, alpha=0.25 if (z.name or "").startswith("elastic:stage") else 0.10,
                    edgecolor="none")
    for t in b.tracks:
        ax.plot([t.start[0], t.end[0]], [t.start[1], t.end[1]], color=LAYER_COLOR.get(t.layer, "#888"),
                lw=max(0.3, t.width * 2.2), solid_capstyle="round", alpha=0.85)
    for v in b.vias:
        ax.add_patch(plt.Circle((v.x, v.y), v.size / 2, color="#444", lw=0))
    for fp in b.footprints:
        for p in fp.pads:
            ax.add_patch(plt.Circle((p.x, p.y), 0.25, color="#d4a017", lw=0, alpha=0.8))
    by = {fp.ref: fp for fp in b.footprints}
    met = rep.get("metrics") or {}
    loops = met.get("hot_loop_nH") or {}
    ls = os.path.join(d, "loops_stage.json")
    if os.path.exists(ls):
        v = json.load(open(ls))
        if "_error" not in v:
            loops = v
    for sp in (rep.get("stages") or {}).get("placed") or []:
        pts = [(p.x, p.y) for r in sp["parts"] if r in by for p in by[r].pads]
        zs = [z.outline for z in b.zones if (z.name or "").startswith(f"elastic:{sp['name']}:") and z.outline is not None]
        g = unary_union([MultiPoint(pts).convex_hull.buffer(0.6)] + zs) if pts else None
        if g is None or g.is_empty:
            continue
        g = g.convex_hull
        x, y = g.exterior.xy
        ax.plot(x, y, color="#7d3c98", lw=1.6, ls="--")
        lab = sp["name"] + "".join(f"\n{c.split(':')[1]} {loops[c]:.2f} nH" for c in sp["cells"]
                                   if loops.get(c) is not None)
        ax.text(g.bounds[0], g.bounds[1] - 0.6, lab, color="#7d3c98", fontsize=7, va="bottom")
    ax.set_title(f"{title}\nKiCad unconnected {met.get('sig_unc')}+{met.get('gnd_unc')} gnd, "
                 f"clearance {met.get('clearance')}, vias {met.get('vias')}, track {met.get('track_mm')} mm", fontsize=8)
    ax.set_aspect("equal")
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.set_yticks([])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    ap.add_argument("board")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--arms", default="none,auto")
    ap.add_argument("--out")
    a = ap.parse_args()
    arms = a.arms.split(",")
    fig, axs = plt.subplots(1, len(arms), figsize=(8 * len(arms), 6.5))
    for ax, arm in zip(axs if len(arms) > 1 else [axs], arms):
        d = os.path.join(a.runs, arm, f"{a.board}-s{a.seed}")
        if os.path.exists(os.path.join(d, "board.kicad_pcb")):
            panel(ax, d, f"{a.board} seed {a.seed}, --stages {arm}")
    fig.tight_layout()
    out = a.out or os.path.join(a.runs, f"{a.board}-s{a.seed}.png")
    fig.savefig(out, dpi=170)
    print(out)


if __name__ == "__main__":
    main()
