# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Side-by-side pictures of one board routed with the distribution term off and on (pdist-pd1): all copper grey, the
priced rail chains in colour at their drawn width, their sources (star) and loads (dot), and the term's
source-to-load hops dashed. The title of each panel gives each chain's utilisation u on that placement.

    python render.py BOARD_ID OUT.png [--seed 0] [--off b065e1ab] [--on 8a4d6726]
"""
import argparse
import glob
import gzip
import math
import os
import shutil
import tempfile

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

from haslam.board.kicad_file import load  # noqa: E402
from haslam.physics.structures import txy  # noqa: E402
from haslam.place.stubs import make_brief, make_terms  # noqa: E402

STORE = os.path.expanduser('~/haslam-baselines/boards')
CORPUS = os.path.expanduser('~/haslam-boards/boards')
COLOURS = ['#d62728', '#ff7f0e', '#1f77b4', '#9467bd', '#2ca02c', '#8c564b']


def run_board(bid, method, seed):
    g = glob.glob(f'{STORE}/{bid}/runs/*.{method}.a{seed}/output.kicad_pcb.gz')
    if not g:
        return None
    tmp = tempfile.mkdtemp(prefix='pdr-')
    dst = os.path.join(tmp, 'board.kicad_pcb')
    with gzip.open(g[0], 'rb') as f, open(dst, 'wb') as o:
        shutil.copyfileobj(f, o)
    return load(dst)


def utils(b, T):
    P = {f.uuid: (f.x, f.y, f.rot, f.side) for f in b.footprints}
    return {r['id']: r['util'] for r in T.breakdown(P) if r['kind'] == 'distribution'}


def panel(ax, b, T, title, chains):
    P = {f.uuid: (f.x, f.y, f.rot, f.side) for f in b.footprints}
    T.total(P)                                          # sync the term state to this board's poses
    rows = {r['id']: r for r in T.breakdown(P) if r['kind'] == 'distribution'}
    colour = {}
    for k, s in enumerate(chains):
        for n in s.info['nets']:
            colour.setdefault(n, COLOURS[k])
    for poly in b.outline:
        for ring in [poly.exterior] + list(poly.interiors):
            x, y = ring.xy
            ax.plot(x, y, color='black', lw=1.0)
    for f in b.footprints:
        for c in f.courtyard:
            try:
                from shapely import affinity
                g = affinity.rotate(c, -f.rot, origin=(0, 0)) if f.side == 'F' else \
                    affinity.rotate(affinity.scale(c, -1, 1, origin=(0, 0)), -f.rot, origin=(0, 0))
                g = affinity.translate(g, f.x, f.y)
                x, y = g.exterior.xy
                ax.plot(x, y, color='#bbbbbb', lw=0.4)
            except Exception:  # noqa: BLE001
                pass
    for t in b.tracks:
        c = colour.get(t.net)
        if c is None:
            ax.plot([t.start[0], t.end[0]], [t.start[1], t.end[1]], color='#9a9a9a' if t.layer == 'F.Cu' else '#cfcfcf',
                    lw=0.5, solid_capstyle='round', zorder=1)
    for t in b.tracks:
        c = colour.get(t.net)
        if c is not None:
            # drawn at its real width: points per mm from the axes' data scale
            ax.plot([t.start[0], t.end[0]], [t.start[1], t.end[1]], color=c, alpha=0.85,
                    lw=max(0.8, t.width * ax._pt_per_mm), solid_capstyle='round', zorder=3)
    for f in b.footprints:
        for p in f.pads:
            c = colour.get(p.net)
            if c:
                ax.add_patch(plt.Rectangle((p.x - p.size[0] / 2, p.y - p.size[1] / 2), p.size[0], p.size[1],
                                           color=c, alpha=0.5, lw=0, zorder=2))
    lab = []
    for k, s in enumerate(chains):
        comp = s.comps[0]
        for ta, tb in comp.hops:
            xa, ya = txy(T.st, ta)
            xb, yb = txy(T.st, tb)
            ax.plot([xa, xb], [ya, yb], ls='--', color=COLOURS[k], lw=0.9, zorder=4)
        srcs = {id(ta): ta for ta, _ in comp.hops}
        for ta in srcs.values():
            x, y = txy(T.st, ta)
            ax.plot(x, y, marker='*', ms=11, color=COLOURS[k], mec='black', mew=0.5, zorder=5)
        for _, tb in comp.hops:
            x, y = txy(T.st, tb)
            ax.plot(x, y, marker='o', ms=5, color=COLOURS[k], mec='black', mew=0.4, zorder=5)
        net = s.info['nets'][0].split('/')[-1]
        lab.append(f"{net} {s.info['I_A']:.2f} A: u {rows[s.id]['util']:.2f}")
    ax.set_title(title + '\n' + '; '.join(lab), fontsize=8)
    ax.set_aspect('equal')
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.set_yticks([])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('board')
    ap.add_argument('out')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--off', default='b065e1ab')
    ap.add_argument('--on', default='8a4d6726')
    a = ap.parse_args()
    b0 = load(f'{CORPUS}/{a.board}/board.kicad_pcb')
    brief, _ = make_brief(b0)
    T, _ = make_terms(b0, brief, distribution=True)
    boards = [(b0, 'human placement and routing'), (run_board(a.board, a.off, a.seed), f'term off, seed {a.seed}'),
              (run_board(a.board, a.on, a.seed), f'term on, seed {a.seed}')]
    us = [utils(b, T) for b, _ in boards if b]
    ids = sorted({k for u in us for k in u}, key=lambda k: -max(u.get(k, 0.0) for u in us))
    ids = [k for k in ids if max(u.get(k, 0.0) for u in us) >= 0.05][:len(COLOURS)] or ids[:1]
    by = {s.id: s for s in T.structs if s.kind == 'distribution'}
    chains = [by[k] for k in ids]
    xs = [p.bounds for b, _ in boards if b for p in b.outline]
    w = max(x[2] for x in xs) - min(x[0] for x in xs)
    h = max(x[3] for x in xs) - min(x[1] for x in xs)
    fig_w = 15.0
    fig, axs = plt.subplots(1, 3, figsize=(fig_w, fig_w / 3 * h / w + 0.9))
    for ax, (b, title) in zip(axs, boards):
        ax._pt_per_mm = (fig_w / 3 * 72) / (w * 1.08)
        if b is None:
            ax.set_title(title + ': no run')
            ax.axis('off')
            continue
        panel(ax, b, T, title, chains)
    fig.suptitle(a.board, fontsize=10)
    fig.tight_layout()
    fig.savefig(a.out, dpi=170)
    print(a.out)


if __name__ == '__main__':
    main()
