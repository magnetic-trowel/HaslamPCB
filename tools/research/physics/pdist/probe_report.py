# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Placement probe for the distribution term (haslam.physics.distribution, PD1): for each placed board of an
off/on pair, the term's utilisation per priced rail chain and the other place terms by kind, all measured with
one Terms object built on the input board (distribution on), so both arms are judged alike.

    python probe_report.py PROBE_DIR        # PROBE_DIR/{off,on}/<board>/{board,placed-s*}.kicad_pcb
"""
import json
import statistics
import sys
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.place.stubs import make_brief, make_terms


def poses(b):
    return {f.uuid: (f.x, f.y, f.rot, f.side) for f in b.footprints}


def hpwl(b):
    from collections import defaultdict
    pts = defaultdict(list)
    for f in b.footprints:
        for p in f.pads:
            if p.net:
                pts[p.net].append((p.x, p.y) if hasattr(p, 'x') else (f.x, f.y))
    tot = 0.0
    for n, ps in pts.items():
        if len(ps) > 1 and not n.upper().startswith('GND'):
            xs, ys = zip(*ps)
            tot += max(xs) - min(xs) + max(ys) - min(ys)
    return tot


def main(root):
    root = Path(root)
    out = {}
    for d in sorted((root / 'on').iterdir()):
        b0 = load(str(d / 'board.kicad_pcb'))
        brief, _ = make_brief(b0)
        T, _ = make_terms(b0, brief, distribution=True)
        rows = {}
        for arm in ('off', 'on'):
            for f in sorted((root / arm / d.name).glob('placed-s*.kicad_pcb')):
                b = load(str(f))
                P = poses(b)
                kinds = T.total_by_kind(P)
                dist = {r['id']: round(r['util'], 3) for r in T.breakdown(P) if r['kind'] == 'distribution'}
                rows.setdefault(arm, []).append(dict(seed=f.stem, dist=dist, kinds={k: round(v, 3) for k, v in kinds.items()},
                                                     hpwl=round(hpwl(b), 1)))
        out[d.name] = rows
        print(d.name)
        for arm, rs in rows.items():
            for r in rs:
                print(f"  {arm} {r['seed']}: hpwl {r['hpwl']:.0f}  dist {r['dist']}  "
                      f"other {round(sum(v for k, v in r['kinds'].items() if k != 'distribution'), 2)}")
    (root / 'report.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
