# SPDX-License-Identifier: GPL-3.0-or-later
"""Probe all conductors changed by paired edits. Independent of the nominees."""
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import math, time, resource
import probe12 as p
from probe12 import g, n, f, l, r
import score10 as score


def surface(board, fills):
    parts = p.masks(board, set(board.nets))
    for net, layers in fills.items():
        for layer, gs in layers.items():
            parts[net, layer].extend(gs)
    union = {k: n.sh.union_all(v) for k, v in parts.items()}
    barrels = defaultdict(list)
    for v in board.vias:
        barrels[v.net].append((v.x, v.y, v.size, v.drill, tuple(v.layers)))
    return (union, {k: sorted(v) for k, v in barrels.items()})


def geometry_delta(first, second):
    """Use real union differences. Track edits buried in an unchanged fill are not a new electrode."""
    a, aa = surface(*first)
    b, bb = surface(*second)
    rows = defaultdict(dict)
    empty = n.sh.Polygon()
    for net, layer in sorted(a.keys() | b.keys()):
        x = a.get((net, layer), empty)
        y = b.get((net, layer), empty)
        if not x.equals(y):
            rows[net][layer] = dict(added_mm2=y.difference(x).area, removed_mm2=x.difference(y).area)
    for net in aa.keys() | bb.keys():
        if aa.get(net) != bb.get(net):
            rows[net]['plating_changed'] = True
    return dict(rows)


def physical(root, folder, row, rec, grids, nets, targets):
    plan = g.pin(folder)
    gate, saved = g.entry(root, plan, row, rec)
    if not gate['strict'] or saved is None:
        raise ValueError('withheld')
    path, b, fills = saved
    config = plan['boards'][row['board']]['geometry']
    g.normal(b, config)
    work = []
    for pitch in grids:
        start = time.perf_counter()
        cpu = time.process_time()
        bm, bad = g.mesh(path, b, fills, config['window_mm'], pitch)
        if bad:
            raise ValueError('unqualified changed-net support')
        bound = g.readpacket(root / rec['job'] / ('probe-' + str(pitch) + '.json'))
        if bound['window_mm'] != config['window_mm'] or bound['mesh_sha256'] != p.hashlib.sha256(bm.m.lab.tobytes() + bm.m.cov.tobytes()).hexdigest():
            raise ValueError('changed field geometry')
        info = dict(pitch=pitch, models={})
        for label, partial in (('panel', False), ('coverage', True)):
            es = f.capacitive._solver(b, bm, partial)
            cols = {}
            for net in sorted(set(nets) | targets):
                try:
                    cols[net] = f.matrix9.m.electrostatics(es, net)
                except (ArithmeticError, ValueError, RuntimeError, KeyError) as exc:
                    cols[net] = dict(error=str(exc))
            info['models'][label] = cols
            del es
        info.update(wall_s=time.perf_counter() - start, cpu_s=time.process_time() - cpu,
            peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        work.append(info)
    return work


def measure_columns(work, nets, targets):
    metrics = {}
    unavailable = []
    for net in sorted(nets):
        for label in ('panel', 'coverage'):
            raw = [m['models'][label] for m in work]
            rows = [q[net] for q in raw]
            if any(('error' in z for z in rows)):
                unavailable.append([net, label, 'unsolved source'])
                continue
            metrics.setdefault('self_F/' + net, {})[label] = score.interval([z['self_F'] for z in rows])
            if all((z['world_F'] >= 0 and (not z['positive_offdiag_F']) for z in rows)):
                metrics.setdefault('world_F/' + net, {})[label] = score.interval([z['world_F'] for z in rows])
            else:
                unavailable.append([net, label, 'column sign'])
            for t in sorted(targets - {net}):
                rev = [q[t] for q in raw]
                if any(('error' in r or net not in r['column_F'] or t not in v['column_F'] for v,
                    r in zip(rows, rev))):
                    unavailable.append([net, label, t, 'no reciprocal support'])
                    continue
                vals = []
                for v, r in zip(rows, rev):
                    x, y = (-v['column_F'][t], -r['column_F'][net])
                    if not 0 <= min(x, y) <= max(x, y) <= math.sqrt(v['self_F'] * r['self_F']):
                        break
                    vals.extend((x, y))
                if len(vals) != 2 * len(rows):
                    unavailable.append([net, label, t, 'nonphysical pair'])
                    continue
                metrics.setdefault('pickup_F/' + net + '→' + t, {})[label] = score.interval(vals)
    return ({k: v for k, v in metrics.items() if set(v) == {'panel', 'coverage'}}, unavailable)


def evaluate(task):
    root, folder, item, first, second = task
    info = dict(item=item, status='withheld')
    if not item['after_id']:
        return dict(info, status='no submitted change')
    row, rec = first
    other, r2 = second
    if rec['case'] != r2['case']:
        raise ValueError('unmatched fixture')
    if rec['lock'].get('before', rec['lock']['files']) != r2['lock'].get('before'):
        raise ValueError('unmatched edit parents')
    plan = g.pin(folder)
    a, left = g.entry(root, plan, row, rec)
    b, right = g.entry(root, plan, other, r2)
    if not a['strict'] or not b['strict']:
        return info
    nets = geometry_delta(left[1:], right[1:])
    info['changed'] = nets
    if not nets:
        return dict(info, status='unchanged geometry')
    board = row['board']
    marks = g.readpacket(root / 'support' / (board + '.json'))
    grids = marks['selected'].get('all', [])
    if len(grids) != 2:
        return dict(info, status='no common topology', ungraded=sorted(nets))
    targets = set(l.read(Path(row['data']) / 'roles.json').get('preserve_nets', []))
    for source in l.read(folder / 'sources.json')[board]['sources']:
        targets.update(source['victims'])
    info.update(checked_receivers=sorted(targets), grid_mm=grids)
    left = physical(root, folder, row, rec, grids, nets, targets)
    right = physical(root, folder, other, r2, grids, nets, targets)
    u, e1 = measure_columns(left, nets, targets)
    v, e2 = measure_columns(right, nets, targets)
    signs = {k: score.compare_axis(v.get(k, {}), u.get(k, {})) for k in u.keys() | v.keys()}
    missing = [net for net in nets if signs.get('self_F/' + net, 'unavailable') == 'unavailable']
    return dict(info, before=u, after=v, before_raw=left, after_raw=right,
        direction=signs, unavailable=[e1, e2], ungraded=missing, status='partial' if missing or e1 or e2 else 'complete')


def run(root, folder, pairfile, digest, workers):
    if l.sha(pairfile) != digest:
        raise ValueError('pair map changed')
    enrolled = g.frozen(root, root / 'audit.json')
    index = {(rec['board'], rec['seed'], rec['arm'], rec['id']): (row, rec) for row, rec in enrolled}
    tasks = []
    for item in l.read(pairfile):
        key = (item['board'], item['seed'], item['arm'])
        rows = []
        for k in ('before', 'after'):
            x = index[key + (item[k + '_id'],)] if item[k + '_id'] else None
            if x and k + '_files' in item and (item[k + '_files'] != x[1]['lock']['files']):
                raise ValueError('wrong pair files')
            rows.append(x)
        tasks.append((root, folder, {k: item[k] for k in ('board', 'seed', 'arm', 'before_id', 'after_id')}, *rows))
    with ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1) as pool:
        records = list(pool.map(evaluate, tasks))
    if l.sha(pairfile) != digest or enrolled != g.frozen(root, root / 'audit.json'):
        raise ValueError('changed audit')
    result = dict(program=l.sha(__file__), pairs_sha256=digest, manifest=l.sha(root / 'manifest.json'),
        plan=l.sha(folder / 'fieldplan.json'), records=records)
    g.save(root / 'changed.json', result)
    print('changed conductors', len(records), 'paired attempts', flush=True)
