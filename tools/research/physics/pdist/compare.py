# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Endpoint of pdist-pd1: the routed width verdict (width_gate_coverage.py output) on the rail nets the distribution
term prices, arm `on` vs arm `off`, paired per board and seed; bootstrap 95 % intervals over boards.

    python compare.py WGC_DIR SCREEN.jsonl --off b065e1ab --on 8a4d6726
"""
import argparse
import json
import math
import random
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('wgc', help='width_gate_coverage.py output dir(s), comma-separated: runs of one board merge')
ap.add_argument('screen')
ap.add_argument('--off', required=True)
ap.add_argument('--on', required=True)
a = ap.parse_args()

priced = {}
for line in open(a.screen):
    r = json.loads(line)
    nets = {n for c in r.get('chains') or [] if c['u'] >= 0.3 for n in c['nets']}
    if nets:
        priced[r['id']] = nets


def measures(nets_json, nets):
    """fails, mean log(drop / allowance), max hot rise over the priced nets judged."""
    fails, ratios, rise, n = 0, [], 0.0, 0
    for net in nets:
        v = (nets_json or {}).get(net)
        if not v or not v.get('judged'):
            continue
        n += 1
        fails += v.get('physics_verdict') == 'fail'
        if v.get('drop_mv') is not None and v.get('drop_allow_mv'):
            ratios.append(math.log(max(v['drop_mv'], 1e-3) / v['drop_allow_mv']))
        rise = max(rise, v.get('hot_rise_c') or 0.0)
    return dict(n=n, fails=fails, lr=sum(ratios) / len(ratios) if ratios else None, rise=rise)


docs = {}
for wdir in a.wgc.split(','):
    for f in sorted(Path(wdir).glob('*.json')):
        d = json.loads(f.read_text())
        if d['board'] in docs:
            docs[d['board']]['runs'].update(d['runs'])
        else:
            docs[d['board']] = d
per_board = {}
for d in docs.values():
    nets = priced.get(d['board'])
    if not nets:
        continue
    arms = {}
    for run in d['runs'].values():
        arm = 'on' if run['method'] == a.on[:8] else 'off' if run['method'] == a.off[:8] else None
        if arm:
            arms[(arm, run['attempt'])] = measures(run.get('nets'), nets)
    pairs = [(arms[('off', s)], arms[('on', s)]) for s in (0, 1) if ('off', s) in arms and ('on', s) in arms]
    if pairs:
        per_board[d['board']] = pairs


def diff(key):
    out = {}
    for b, pairs in per_board.items():
        ds = [p[1][key] - p[0][key] for p in pairs if p[0][key] is not None and p[1][key] is not None]
        if ds:
            out[b] = sum(ds) / len(ds)
    return out


def boot(vals, n=4000, seed=1):
    v = list(vals)
    if not v:
        return None
    rng = random.Random(seed)
    ms = sorted(sum(rng.choice(v) for _ in v) / len(v) for _ in range(n))
    return sum(v) / len(v), ms[int(0.025 * n)], ms[int(0.975 * n)]


print(f'boards with paired runs: {len(per_board)}')
for key, what in (('fails', 'failing priced nets per board-seed (on - off)'),
                  ('lr', 'mean log(drop / allowance) over priced nets (on - off)'),
                  ('rise', 'hottest priced-net rise, K (on - off)')):
    d = diff(key)
    r = boot(d.values())
    if r:
        better = sum(x < 0 for x in d.values())
        worse = sum(x > 0 for x in d.values())
        print(f'{what}: {r[0]:+.3f} [{r[1]:+.3f}, {r[2]:+.3f}]  boards better {better} / worse {worse} / n {len(d)}')
tot = {arm: sum(p[i]['fails'] for ps in per_board.values() for p in ps) for i, arm in ((0, 'off'), (1, 'on'))}
print('failing priced nets in all:', tot)
