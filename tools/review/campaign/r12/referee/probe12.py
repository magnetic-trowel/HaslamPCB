# SPDX-License-Identifier: GPL-3.0-or-later
"""Electrical diagnostics for the v32 field solver on a fixed window.

The solver and acceptance checks are unchanged. A scoped observer consumes
the same branch currents passed to the heat map, including plated sections.
No copper intervention, inferred operating point, or optimization score.
"""
from __future__ import annotations
from collections import defaultdict
from types import FunctionType
import time, math, resource, hashlib
import numpy as np
import gates12 as g
from gates12 import n, l, r, i, f, d, plain
r.independent()
SCHEMA = 'haslam.referee.fixed-probe/12'

def masks(board, names):
    seen = defaultdict(list)
    for tr in board.tracks:
        if tr.net in names:
            seen[tr.net, tr.layer].append(n.sh.LineString(n.track_coords(tr)).buffer(tr.width / 2, quad_segs=32))
    for point in board.vias:
        if point.net in names:
            span = [board.stackup.copper.index(a) for a in point.layers if a in board.stackup.copper]
            if len(span) >= 2:
                for layer in board.stackup.copper[min(span):max(span) + 1]:
                    seen[point.net, layer].append(n.sh.Point(point.x, point.y).buffer(point.size / 2, quad_segs=32))
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.net in names:
                for lam in board.stackup.copper:
                    if lam in pad.layers:
                        seen[pad.net, lam].append(n.transform.place_geom(n.pad_shape(pad, lam), fp.x, fp.y, fp.rot, fp.side))
    for net, bylayer in board.copper.items():
        if net in names:
            for layer, parts in bylayer.items():
                seen[net, layer].extend(parts)
    return seen

def pointmask(polys, xy):
    if not polys:
        return np.zeros(len(xy), dtype=bool)
    p = n.sh.union_all(polys)
    n.sh.prepare(p)
    return n.sh.intersects_xy(p, xy[:, 0], xy[:, 1])

def partition(bm, network, port, cfg):
    """Classify each branch midpoint once. Keep unresolved area separate from via and pour heat."""
    m = bm.m
    labels = network.labels
    plated0 = network.n.off['v']
    power = np.asarray(port.power)
    xy = network.mid[:, :2]
    geometry = masks(bm.b, set(cfg['loads']))
    currents = np.abs(port.current)
    out = {}
    for net in cfg['loads']:
        lab = m.nets.index(net)
        mask = labels == lab
        rows = np.flatnonzero(mask)
        total = float(power[rows].sum())
        plate = rows[rows >= plated0]
        sheet = rows[rows < plated0]
        classes = {}
        layers = {}
        plated_sections = []
        via_power = float(power[plate].sum())

        def summary(ix):
            if not len(ix):
                return dict(W=0.0, branches=0)
            loss = float(power[ix].sum())
            density = currents[ix] / network.section[ix]
            best = ix[np.argmax(density)]
            return dict(W=loss, branches=len(ix), peak_A_mm2=float(density.max()), peak_mm=xy[best].tolist(), loss_weighted_rms_A_mm2=float(np.sqrt(np.dot(power[ix], density * density) / loss)) if loss else None)
        layerids = network.a[0][sheet]
        for j, layer in enumerate(m.layers):
            metal = sheet[layerids == j]
            if not len(metal):
                continue
            q = xy[metal]
            z = pointmask(bm.fills.get(net, {}).get(layer.name, []), q)
            t = pointmask(geometry[net, layer.name], q)
            parts = {'fill_only': metal[z & ~t], 'overlap': metal[z & t], 'nonfill': metal[~z & t], 'off_center': metal[~z & ~t]}
            groups = {key: summary(idx) for key, idx in parts.items()}
            layers[layer.name] = dict(groups=groups, **summary(metal))
            for k, pi in parts.items():
                classes.setdefault(k, []).append(pi)
        sections = defaultdict(list)
        for v in plate:
            ia, ib = (network.a[0][v], network.b[0][v])
            key = '/'.join((m.layers[j].name for j in sorted((ia, ib))))
            sections[key].append(v)
        for name, ix in sections.items():
            vals = currents[ix]
            peak = ix[int(np.argmax(vals))]
            d2 = float(np.dot(vals, vals))
            sum_A = float(vals.sum())
            plated_sections.append(dict(pair=name, total_absolute_A=sum_A, peak_A=float(vals.max()), xy_mm=xy[peak].tolist(), equivalent_paths=sum_A ** 2 / d2 if d2 else None, **summary(ix)))
        combined = {key: summary(np.concatenate(ix)) for key, ix in classes.items()}
        classified = math.fsum([via_power] + [v['W'] for v in combined.values()])
        if not math.isclose(total, classified, rel_tol=1e-11, abs_tol=0.0):
            raise ArithmeticError('branch classification changed energy')
        out[net] = dict(W=total, plated_W=via_power, layers=layers, classes=combined, sections=plated_sections)
    amount = math.fsum((x['W'] for x in out.values()))
    if not math.isclose(amount, port.values['loss_W'], rel_tol=1e-10):
        raise ArithmeticError('unassigned driven loss')
    return out

def observed(bm, cfg, nsub=2):
    records = {}

    def observe(b0, c0, s):
        solve, map0 = f.ports(b0, c0, s)

        def tap(inj, hz):
            got = solve(inj, hz)
            if hz == 0 and (not records):
                records['partition'] = partition(bm, map0, got[0], cfg)
            return got
        return (tap, map0)
    routine = FunctionType(f.terminal_experiment.__code__, dict(vars(f), ports=observe))
    with f.em.Operator.temporary_kernels():
        response = routine(bm, cfg, nsub, (1, 3, 5))
    if 'partition' not in records:
        raise RuntimeError('missing branch diagnostics')
    return (response, records)

def electrostatic(bm, sources):
    """One source switched by +1 V. Independent columns retain both signs."""
    out = {}
    for tag, partial in [('panel', False), ('coverage', True)]:
        started = time.perf_counter()
        solver = f.capacitive._solver(bm.b, bm, partial)
        cols = {}
        for src in sources['sources']:
            for net in [src['net'], *src['victims']]:
                if net not in cols:
                    cols[net] = f.matrix9.m.electrostatics(solver, net)
        data = {}
        for src in sources['sources']:
            net = src['net']
            col = cols[net]
            v = col['column_F']
            assert col['self_F'] > 0 and col['residual'] <= col['tolerance']
            victims = {}
            for ref in src['victims']:
                mutual, reverse = (-v[ref], -cols[ref]['column_F'][net])
                bound = math.sqrt(col['self_F'] * cols[ref]['self_F'])
                ok = 0 <= mutual <= bound and 0 <= reverse <= bound
                victims[ref] = dict(induced_C_per_V=-mutual, reverse_C_per_V=-reverse, mutual_F=mutual, reverse_F=reverse, reciprocity_F=abs(mutual - reverse), passivity_bound_F=bound, physical_pair=ok, current_A=-mutual * src['dv_dt_V_s'] if src.get('dv_dt_V_s') is not None else None)
            ref = -math.fsum((v[k] for k in src['reference']))
            vic = math.fsum((x['mutual_F'] for x in victims.values()))
            others = -math.fsum((x for k, x in v.items() if k != net and k not in src['reference'] and (k not in victims)))
            state = dict(source_F=col['self_F'], charge_C_per_V=col['self_F'], to_reference_F=ref, to_victims_F=vic, other_F=others, world_F=col['world_F'], positive_offdiag_F=col['positive_offdiag_F'], residual=col['residual'], panels=col['driven_panels'], victims=victims, physical_column=col['world_F'] >= 0 and (not col['positive_offdiag_F']))
            if not math.isclose(math.fsum((ref, vic, others, col['world_F'])), col['self_F'], rel_tol=1e-12):
                raise ArithmeticError('unassigned induced charge')
            data[net] = state
        out[tag] = dict(seconds=time.perf_counter() - started, sources=data)
        del solver
    return out

def pages(root, folder, row, rec):
    """Union of the frozen and permitted supplementary grids, with exact measurements reused."""
    plan = g.pin(folder)
    code = dict(schema=SCHEMA, program=l.sha(__file__), gates=l.sha(g.__file__), fieldplan=l.digest(plan), job=rec['job'], board=rec['board'])
    board = rec['board']
    spec = plan['boards'][board]
    config = spec['geometry']
    sources = l.read(folder / 'sources.json')[board]
    assert l.digest(sources) == spec['source_sha256']
    scope = g.readpacket(root / 'support' / (board + '.json'))
    assert scope['program'] == code['gates'] and scope['config'] == config and (scope['fieldplan'] == code['fieldplan'])
    menu = scope['selected']
    group = scope['groups']
    j = rec['job']
    asks = list(config['nominal_mm'])
    for name, values in menu.items():
        if j in group[name] and len(values) == 2:
            asks.extend(values)
    valid = {u['pitch'] for u in scope['trace'] if j in u['passed']}
    asks = [pitch for pitch in dict.fromkeys(asks) if pitch in valid]
    return (code, config, sources, asks)

def measure(root, folder, row, rec, pitch):
    start = time.perf_counter()
    cpu = time.process_time()
    code, cf, sources, asks = pages(root, folder, row, rec)
    assert pitch in asks
    dest = root / rec['job'] / ('probe-' + str(pitch) + '.json')
    if dest.exists():
        q = g.readpacket(dest)
        assert q['binding'] == code and q['pitch_mm'] == pitch
        return (rec['board'], pitch, 'cached')
    plan = g.pin(folder)
    native, saved = g.entry(root, plan, row, rec)
    assert saved is not None
    path, board, fills = saved
    g.normal(board, cf)
    cfg = i.inputs(row['data'], board)
    assert not cfg['drives'], 'PWM excursions use the original switching study'
    bm, diag = g.mesh(path, board, fills, cf['window_mm'], pitch)
    assert not diag
    assert math.isclose(pitch, bm.m.pitch, rel_tol=0, abs_tol=0)
    doc = dict(binding=code, pitch_mm=pitch, nsub=2, shape=bm.m.lab.shape, window_mm=cf['window_mm'], mesh_sha256=hashlib.sha256(bm.m.lab.tobytes() + bm.m.cov.tobytes()).hexdigest(), stackup=board.stackup.to_dict(), inputs=cfg, topology=bm.topology, mesh_s=time.perf_counter() - start)
    begin = time.perf_counter()
    if sources['sources']:
        try:
            doc['electric'] = electrostatic(bm, sources)
        except (ValueError, ArithmeticError, KeyError, RuntimeError) as ex:
            doc['electric_error'] = str(ex)
    doc['electric_s'] = time.perf_counter() - begin
    begin = time.perf_counter()
    try:
        doc['terminal'], doc['details'] = observed(bm, cfg)
    except (ValueError, ArithmeticError, KeyError, RuntimeError) as ex:
        doc['terminal_error'] = str(ex)
    doc['terminal_s'] = time.perf_counter() - begin
    r.independent()
    assert l.bind(row) == rec and l.sha(__file__) == code['program'] and (l.sha(g.__file__) == code['gates'])
    doc.update(seconds=time.perf_counter() - start, cpu_s=time.process_time() - cpu, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    g.save(dest, doc)
    return (rec['board'], rec['arm'], pitch, doc.get('terminal_error'), doc.get('electric_error'), *(round(doc[k], 2) for k in ('seconds', 'terminal_s', 'electric_s')), round(doc['peak_kib'] / 1024))
