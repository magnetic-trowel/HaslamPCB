# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold-saved check. Bind fixed windows and mesh topology; no objective data."""
from __future__ import annotations
import os, sys, math, time, resource
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict, Counter
import plan12 as p
from plan12 import l, r, n, f, i, d, plain
r.independent()
VERSION = 'haslam.referee.gates/12'


def readpacket(fn):
    doc = l.read(fn)
    assert doc.pop('sha256') == l.digest(doc)
    return doc


def save(fn, info):
    doc = plain(info)
    l.write(fn, dict(doc, sha256=l.digest(doc)))


def pin(path):
    a = readpacket(path / 'fieldplan.json')
    assert a['program'] == l.sha(p.__file__)
    assert a['native'] == r.fingerprint('native') and a['dc'] == r.fingerprint('dc') and (a['field'] == r.fingerprint('field'))
    assert a['sources'] == l.digest(l.read(path / 'sources.json'))
    return a


def entry(root, plan, row, rec):
    p.valid_label(rec['board'])
    assert l.bind(row) == rec
    spec = plan['boards'][row['board']]
    assert spec['case'] == rec['case'] and row['seed'] in spec['seeds']
    h = root / rec['job']
    native = r.read_cached(h, plan['native'], rec['job'], 'native')
    if native is None:
        raise RuntimeError('native audit missing')
    path, b, fills = r.native_sources(h, native)
    human = rec['arm'] == 'human'
    if human:
        assert rec['lock']['files'] == spec['human']
        path = path.with_name('candidate.kicad_pcb')
        assert l.sha(path) == spec['human'][l.PCB]
        b = n.load(path)
        fills = n.saved_copper(l.read(h / 'native/islands.json')[0])[0]
        if not native['submitted_clean']:
            return (native, None)
    elif not native['strict']:
        return (native, None)
    return (native, (path, b, fills))


def normal(b, config):
    f.canonical_order(b)
    b.stackup, _, _ = f.evaluate.assume_stackup(b)
    assert l.digest(plain(b.stackup.to_dict())) == config['stackup_sha256']
    assert d.mesh_sizes(b, (0.1, 0.065)) == config['reference_mm']
    # This verifies the fixed halo encloses actual copper; never recenter on it.
    sh = n.sh
    win = sh.box(*config['window_mm'])
    assert all((win.covers(x) for x in b.outline))
    for t in b.tracks:
        assert win.covers(sh.LineString(n.track_coords(t)).buffer(t.width / 2))
    for v in b.vias:
        assert win.covers(sh.Point(v.x, v.y).buffer(v.size / 2))
    for fp in b.footprints:
        for pad in fp.pads:
            for layer in b.stackup.copper:
                if layer in pad.layers:
                    shape = n.transform.place_geom(n.pad_shape(pad, layer), fp.x, fp.y, fp.rot, fp.side)
                    if pad.net and (not shape.is_empty):
                        assert win.covers(shape)


def mesh(path, b, fills, window, pitch):
    bm = f.BoardMesh(str(path), window, pitch, nsub=2, b=b, fills=fills, topology='check')
    diagnostics = {k: v for k, v in bm.topology.items() if k in ('splits', 'joins', 'unresolved') and v}
    if bm.n_bridges:
        diagnostics['lumped_links'] = bm.n_bridges
    return (bm, diagnostics)


def submitted_dc(root, folder, row, rec):
    start = time.perf_counter()
    cpu = time.process_time()
    plan = pin(folder)
    native, saved = entry(root, plan, row, rec)
    assert row['arm'] == 'human'
    a = dict(job=rec['job'], case=rec['case'], board=row['board'],
        program=l.sha(__file__), dc_code=plan['dc'], authority='submitted',
        strict_as_saved=False, primary_credit=False, gate_clean=native['submitted_clean'],
        errors=native['original']['errors'], opens=native['original']['opens'],
        exclusions=native['original']['excluded_errors'], refill_clean=native['refill_clean'],
        fill_change=native['changed_fill_mm2'], issues=native['issues'],
        native_strict=native['strict'])
    h = root / rec['job']
    out = h / 'submitted_dc.json'
    if out.exists():
        prior = readpacket(out)
        for k, v in a.items():
            if k != 'strict_as_saved':
                assert v == prior[k]
        return (prior['board'], prior['strict_as_saved'], 'cached')
    if saved:
        path, b, fills = saved
        spec = plan['boards'][row['board']]
        groups = n.graph(b, fills)
        split = [net for net, stat in groups.items() if stat['open_groups']]
        issues = []
        source = n.load(l.fixture(row['data'])['source' + l.PCB])
        info = n.check_identity(source, b, l.read(Path(row['data']) / 'fixed.json'),
            issues, 'submitted', source_path=l.fixture(row['data'])['source' + l.PCB],
            submitted_path=path)
        a.update(nets=groups, disconnected=split, submitted_issues=issues, submitted_geometry=info)
        a['strict_as_saved'] = not split and (not issues)
        if not split and (not set(issues) - {'submitted mechanical feasibility'}):
            cfg = i.inputs(row['data'], b)
            solve = d.dc_study(b, fills, cfg)
            assert solve['pitches_mm'] == spec['geometry']['reference_mm']
            a['dc'] = solve
        assert l.sha(path) == spec['human'][l.PCB]
    assert l.bind(row) == rec and l.sha(__file__) == a['program']
    a.update(seconds=time.perf_counter() - start, cpu_s=time.process_time() - cpu,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    save(out, a)
    return (a['board'], a['strict_as_saved'], a.get('dc', {}).get('complete',
        False), round(a['seconds'], 1), a['peak_kib'])


def checkset(root, folder, group):
    """Qualify geometry independently of objectives; one proposal cannot bias the primary pitches."""
    plan = pin(folder)
    start = time.perf_counter()
    cpu = time.process_time()
    board = group[0][0]['board']
    config = plan['boards'][board]['geometry']
    lockhash = l.digest([rec for row, rec in group])
    code = l.sha(__file__)
    dest = root / 'support' / (board + '.json')
    if dest.exists():
        prior = readpacket(dest)
        assert prior['lock'] == lockhash and prior['config'] == config and (prior['program'] == code)
        return (board, 'cached')
    copies = {}
    chosen = set()
    humans = set()
    issues = {}
    for row, rec in group:
        assert rec['board'] == board
        job = rec['job']
        if job in copies:
            if rec['chosen']:
                chosen.add(job)
            continue
        gates, saved = entry(root, plan, row, rec)
        if saved is None:
            continue
        path, b, fills = saved
        if row['arm'] == 'human':
            if any((entry['open_groups'] for entry in n.graph(b, fills).values())):
                continue
            humans.add(job)
        try:
            normal(b, config)
            win = n.sh.box(*config['window_mm'])
            for metal in (fills, b.copper):
                assert all((win.covers(part) for bylayer in metal.values() for polygons in bylayer.values() for part in polygons if not part.is_empty))
            i.inputs(row['data'], b)
        except (ValueError, AssertionError, ArithmeticError, RuntimeError, KeyError) as exc:
            issues[job] = f'{type(exc).__name__} {exc}'
            continue
        copies[job] = saved
        if rec['chosen']:
            chosen.add(job)
    chosen -= humans
    groups = {'nominated': sorted(chosen), 'paired': sorted(chosen | humans),
        'human': sorted(humans), 'all': sorted(set(copies) - humans)}
    groups = {k: sorted(set(v) & copies.keys()) for k, v in groups.items() if set(v) & copies.keys()}
    picks = {k: [] for k in groups}
    nominal = config['nominal_mm']
    trace = []
    individual = {key: [] for key in copies}
    for p0 in config['support_mm']:
        targets = set(copies) if p0 in nominal else set().union(*(set(groups[k]) for k,
            v in picks.items() if len(v) < 2))
        if not targets:
            break
        passed = []
        problems = {}
        for key in sorted(targets):
            try:
                bm, bad = mesh(*copies[key], config['window_mm'], p0)
                if bad:
                    problems[key] = bad
                else:
                    passed.append(key)
                    if len(individual[key]) < 2:
                        individual[key].append(p0)
                del bm
            except (ValueError, ArithmeticError, RuntimeError, KeyError) as exc:
                problems[key] = {'mesh_error': str(exc)}
        for k, req in groups.items():
            if len(picks[k]) < 2 and set(req) <= set(passed):
                picks[k].append(p0)
        trace.append(dict(pitch=p0, passed=passed, withheld=problems))
    info = dict(schema=VERSION, board=board, program=code, config=config,
        fieldplan=l.digest(plan), lock=lockhash, problems=issues, groups=groups,
        selected=picks, individual=individual, trace=trace, elapsed_s=time.perf_counter() - start,
        cpu_s=time.process_time() - cpu, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    assert all((l.bind(row) == rec for row, rec in group)) and l.sha(__file__) == code
    save(dest, info)
    return (board, len(copies), len(issues), picks, round(info['elapsed_s'], 1), info['peak_kib'])


def frozen(root, path):
    rows = l.read(path)
    seal = l.seal(rows)
    assert seal == l.read(root / 'manifest.json')
    return list(zip(rows, seal['rows'], strict=True))


def batch(root, folder, mode, workers):
    """Separate as-saved processing always keeps refill failures on the original receipt."""
    assert 1 <= workers <= 4 and mode in ('topology', 'submitted')
    pool = ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1)
    calls = {}
    for row, rec in frozen(root, root / 'audit.json'):
        if mode == 'topology':
            calls.setdefault(rec['board'], []).append((row, rec))
        elif mode == 'submitted' and row['arm'] == 'human':
            calls[rec['job']] = (row, rec)
    with pool:
        tasks = [pool.submit(checkset, root, folder, c) if mode == 'topology' else pool.submit(submitted_dc,
            root, folder, *c) for c in calls.values()]
        for task in as_completed(tasks):
            print(task.result(), flush=True)
