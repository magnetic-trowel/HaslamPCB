# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative matched-grid ranking of primary and conditional electrical observations."""
from __future__ import annotations
from pathlib import Path
import math, itertools, time, collections
import probe12 as p, score10 as s
from probe12 import g, l, r, plain
import conditional10 as diag
r.independent()


def snapshot(v):
    return dict(errors=sum(v['errors'].values()), excluded_errors=sum(v['excluded_errors'].values()),
        opens=v['opens'], warnings=sum(v['warnings'].values()), excluded_warnings=sum(v['excluded_warnings'].values()))


def bare_fv(v):
    if not v or not v['complete']:
        return {}
    d = s.finite_volume(v)
    a = {k: d[k] for k in ('dc_W', 'max_drop_V')}
    a.update({'sense_V/' + k: rec for k, rec in d['sense_V'].items()})
    return a


def endpoint(row, core):
    out = {}

    def add(key, values, model='peec'):
        vals = list(values)
        if vals and all((v is not None and math.isfinite(v) for v in vals)):
            out.setdefault(key, {})[model] = s.interval(vals)
    if len(row) != 2:
        return out
    rows = [z['terminal'] for z in row]
    direct = [z['dc'] for z in rows]
    for name in ('maximum_A_mm2', 'via_W', 'via_peak_A', 'via_peak_A_mm2'):
        add('copper/' + name, [q['concentration'].get(name) for q in direct])
    for net in row[0]['inputs']['loads']:
        add('net_W/' + net, [t['by_net_W'][net] for t in direct])
        for name in ('loss_weighted_rms_A_mm2', 'via_W'):
            add('net_' + name + '/' + net, [t['concentration']['driven'][net].get(name) for t in direct])
        add('net_peak_A_mm2/' + net, [t['concentration']['driven'][net]['density_peak']['density_A_mm2'] for t in direct])
    for kind in ('fill_only', 'overlap', 'nonfill', 'off_center'):
        add('portion_W/' + kind, [math.fsum((q['classes'].get(kind, {}).get('W',
            0.0) for q in t['details']['partition'].values())) for t in row])
    for name in rows[0]['loops']:
        job = [t['loops'][name] for t in rows]
        for tag in ('drive', 'receiver'):
            if tag not in job[0]:
                continue
            tests = [q[tag] for q in job]
            add('probe_unit_W/' + name + '/' + tag, [q['loss_W'] for q in tests])
            add('probe_unit_peak_A_mm2/' + name + '/' + tag, [q['concentration']['maximum_A_mm2'] for q in tests])
            add('probe_unit_barrels_W/' + name + '/' + tag, [q['concentration']['via_W'] for q in tests])
            if 'moment' in tests[0]:
                for index, axis in enumerate('xyz'):
                    add('signed_moment_mm2/' + name + '/' + tag + '/' + axis, [q['moment']['real_mm2'][index] for q in tests])
        if 'coupling' in job[0]:
            for field in ('copper_mutual_H', 'shared_ohm', 'shared_V', 'inductive_V'):
                add('signed_' + field + '/' + name, [q['coupling'].get(field) for q in job])
    for name in row[0]['inputs']['sense']:
        add('signed_tap_V/' + name, [t['sense_V'][name] for t in direct])
    for name, x in core.get('rail_W', {}).items():
        out.setdefault('net_W/' + name, {}).update(x)
    return out


def electric(row, src):
    result = {}
    errors = []
    if len(row) != 2:
        return (result, ['incomplete electrical grids'])
    if not src['sources']:
        return (result, ['no electrostatic source'])
    if any(('electric' not in t for t in row)):
        return (result, [x.get('electric_error', 'unavailable') for x in row if 'electric' not in x])
    for net0 in src['sources']:
        net = net0['net']
        for model in ('panel', 'coverage'):
            m = [x['electric'][model]['sources'][net] for x in row]
            def add(key, values):
                vals = list(values)
                if all((v is not None and math.isfinite(v) for v in vals)):
                    result.setdefault(key, {})[model] = s.interval(vals)
            add('source_F/' + net, [t['source_F'] for t in m])
            if all((t['physical_column'] for t in m)):
                for v in ('to_reference_F', 'world_F', 'other_F'):
                    add(v + '/' + net, [t[v] for t in m])
            else:
                errors.append('Maxwell column sign ' + net + ' ' + model)
            complete = True
            for vic in net0['victims']:
                vals = [t['victims'][vic] for t in m]
                if not all((t['physical_pair'] for t in vals)):
                    errors.append('Maxwell pair sign ' + net + ' ' + vic + ' ' + model)
                    complete = False
                    continue
                add('victim_F/' + net + '/' + vic, [v[key] for v in vals for key in ('mutual_F', 'reverse_F')])
                if net0.get('dv_dt_V_s') is not None:
                    add('absolute_current_A/' + net + '/' + vic, [abs(v[key] * net0['dv_dt_V_s']) for v in vals for key in ('mutual_F',
                        'reverse_F')])
            if complete and net0['victims']:
                add('victims_F/' + net, [math.fsum((z[key] for z in v['victims'].values())) for v in m for key in ('mutual_F',
                    'reverse_F')])
    return ({k: x for k, x in result.items() if set(x) == {'panel', 'coverage'}}, errors)


def recalc(native, dc, row, strict, src):
    raw = bare_fv(dc)
    v = dict(axes=dict(raw), extra={}, electric={}, missing=[], electric_gaps=[],
        probe_mm=[q['pitch_mm'] for q in row], complete=False)
    if not raw:
        v['missing'].append('FV support')
    if len(row) != 2 or len({q['mesh_sha256'] for q in row}) != 2:
        v['missing'].append('two valid field supports')
        return v
    assert row[0]['inputs'] == row[1]['inputs'] and row[0]['stackup'] == row[1]['stackup'] and (row[0]['window_mm'] == row[1]['window_mm'])
    v['electric'], v['electric_gaps'] = electric(row, src)
    if any(('terminal' not in q for q in row)):
        v['missing'].extend((str(q.get('terminal_error', 'terminal solution')) for q in row if 'terminal' not in q))
        return v
    field = dict(grids=row, inputs=row[0]['inputs'], stackup=row[0]['stackup'], harmonics=[1, 3, 5])
    if strict:
        original = s.metrics(native, dc, field)
        v['axes'] = original['axes']
        v['missing'] += list(original['missing'])
    if raw:
        audit = diag.numerical_axes(dc, field)
        if strict:
            assert v['axes'] == audit
        else:
            v['axes'] = audit
        if 'thermal_rise_K' not in audit:
            v['missing'].append('thermal')
    v['extra'] = endpoint(row, s.finite_volume(dc) if raw else {})
    v['missing'] = sorted(set(v['missing']))
    v['complete'] = not v['missing']
    return v


def one(root, folder, row, rec, plan, support, src):
    """Fail closed on a stale checksum, unsupported comparison, or changed field origin."""
    job = rec['job']
    board = rec['board']
    human = rec['arm'] == 'human'
    home = root / job
    g0 = r.read_cached(home, plan['native'], job, 'native')
    assert g0 is not None
    base = dict(**{k: rec[k] for k in ('board', 'id', 'arm', 'seed',
        'case', 'job', 'chosen')}, strict=g0['strict'], stage=rec['lock']['stage'],
        submitted=snapshot(g0['original']), refill=snapshot(g0['saved']),
        edit=(g0.get('edit') or {}).get('status'), mechanical=g0['geometry']['feasible_2d'],
        submitted_clean=g0['submitted_clean'], issues=g0['issues'], changed_fill=bool(g0['changed_fill_mm2']),
        file_sha=rec['lock']['files'][l.PCB], artifact_sha=l.digest(rec['lock']['files']),
        fields={}, measurements={}, declared={})
    base['inventory'] = {key: {k: v[k] for k in ('pads', 'islands',
        'floating_islands', 'open_groups', 'via', 'plan_area_mm2')} for key,
        v in g0['nets'].items()}
    dc = r.read_cached(home, plan['dc'], job, 'dc')
    if human:
        ex = g.readpacket(home / 'submitted_dc.json')
        assert ex['program'] == l.sha(g.__file__) and ex['job'] == job and (ex['case'] == rec['case']) and (ex['dc_code'] == plan['dc']) and (not ex['primary_credit'])
        base.update(submitted_human=ex['strict_as_saved'], submitted_issues=ex.get('submitted_issues',
            []), human_dc_s=ex.get('seconds'))
        dc = ex.get('dc')
        if 'nets' in ex:
            base['inventory'] = {key: {k: v[k] for k in ('pads', 'islands',
                'floating_islands', 'open_groups', 'via', 'plan_area_mm2')} for key,
                v in ex['nets'].items()}
    elif not base['strict']:
        assert dc is None and (not any(home.glob('probe-*.json')))
        return base
    cfg = plan['boards'][board]['geometry']
    if dc:
        assert dc['pitches_mm'] == cfg['reference_mm']
    base.update(fv=bare_fv(dc), fv_mm=cfg['reference_mm'], fv_seconds=(dc or {}).get('seconds'),
        fv_complete=bool(dc and dc['complete']))
    if not human:
        assert s.metrics(g0, dc, None)['axes'] == base['fv']
    code, _, _, asks = p.pages(root, folder, row, rec)
    probes = {}
    for q in asks:
        item = g.readpacket(home / ('probe-' + str(q) + '.json'))
        assert item['binding'] == code and item['pitch_mm'] == q and (item['window_mm'] == cfg['window_mm']) and (l.digest(item['stackup']) == cfg['stackup_sha256'])
        probes[q] = item
        term = item.get('terminal', {})
        d = term.get('dc', {})
        base['fields'][str(q)] = dict(shape=item['shape'], window=item['window_mm'],
            mesh=item['mesh_sha256'], peak_kib=item['peak_kib'], terminal_error=item.get('terminal_error'),
            electric_error=item.get('electric_error'), thermal_error=term.get('thermal_error'),
            elapsed_s=item['seconds'], cpu_s=item['cpu_s'], electric_s=item['electric_s'],
            terminal_s=item['terminal_s'], kcl=d.get('kcl_relative'), energy=d.get('energy_relative'),
            dc=d.get('loss_W'), by_net={net: w for net, w in d.get('by_net_W',
            {}).items() if net in item['inputs']['loads']}, concentration=d.get('concentration'),
            plating_and_fill=item.get('details', {}).get('partition'), thermal=term.get('thermal'),
            electrical=item.get('electric'), loops={k: dict(moment=t['drive'].get('moment'),
            receiver_moment=t.get('receiver', {}).get('moment'), coupling=t.get('coupling')) for k,
            t in term.get('loops', {}).items()})
    sets = {'nominal': cfg['nominal_mm'], **{k: v for k, v in support['selected'].items() if job in support['groups'][k]}}
    for label, nums in sets.items():
        base['declared'][label] = nums
        points = [probes[n] for n in nums if n in probes]
        base['measurements'][label] = recalc(g0, dc, points, base['strict'] and (not human), src)
    return base


def numerical_diffs(x, y, same=False):
    signs = {}
    deltas = {}
    for axis in sorted(x.keys() | y.keys()):
        a = x.get(axis, {})
        b = y.get(axis, {})
        sign = s.compare_axis(a, b)
        if same and sign != 'unavailable':
            assert a == b, axis
            sign = 'same'
        signs[axis] = sign
        if sign == 'unavailable':
            continue
        q = {}
        for method in sorted(a):
            left = a[method]
            right = b[method]
            q[method] = dict(delta=left['median'] - right['median'], low=left['low'] - right['high'],
                high=left['high'] - right['low'], left=left['median'], right=right['median'])
            assert q[method]['low'] <= q[method]['delta'] <= q[method]['high']
            if sign == 'lower':
                assert q[method]['high'] <= 0
            if sign == 'higher':
                assert q[method]['low'] >= 0
        deltas[axis] = q
    return (signs, deltas)


def compare(x, y, scope, with_deltas):
    """Only compare like-for-like signed measurements. Human references carry no primary credit."""
    assert x['case'] == y['case'] and (x['board'], x['seed']) == (y['board'], y['seed'])
    name = lambda v: v['arm'] + '/' + v['id']
    same = x['artifact_sha'] == y['artifact_sha']
    v = dict(board=x['board'], seed=x['seed'], left=name(x), right=name(y),
        left_arm=x['arm'], right_arm=y['arm'], selected=x['chosen'] and y['chosen'],
        scope=scope, same=same, outcome='missing', full=False, common_mm=[],
        direction={}, observations={}, electric={})
    if any((not z['strict'] and z['arm'] != 'human' for z in (x, y))):
        v['outcome'] = 'held'
        return v
    human = 'human' in (x['arm'], y['arm'])
    if human and scope not in ('nominal', 'paired', 'FV'):
        return v
    assert x['fv_mm'] == y['fv_mm']
    if scope == 'FV':
        if not x['fv_complete'] or not y['fv_complete']:
            return v
        p1, p2 = (x['fv'], y['fv'])
        v['outcome'] = 'FV'
    else:
        if not (x['measurements'].get(scope) and y['measurements'].get(scope)):
            return v
        u, w = (x['measurements'][scope], y['measurements'][scope])
        if u['probe_mm'] != w['probe_mm'] or len(u['probe_mm']) != 2:
            return v
        for q in u['probe_mm']:
            t = str(q)
            assert x['fields'][t]['window'] == y['fields'][t]['window'] and x['fields'][t]['shape'] == y['fields'][t]['shape']
        v['common_mm'] = u['probe_mm']
        p1 = u['axes']
        p2 = w['axes']
        v['full'] = u['complete'] and w['complete']
        v['observations'], sensor = numerical_diffs(u['extra'], w['extra'], same)
        v['electric'], elect = numerical_diffs(u['electric'], w['electric'], same)
        if with_deltas:
            v.update(observation_delta=sensor, electric_delta=elect)
    v['direction'], diff = numerical_diffs(p1, p2, same)
    if with_deltas:
        v['delta'] = diff
    vals = set(v['direction'].values())
    if 'unavailable' in vals:
        v['full'] = False
    if v['full']:
        v['outcome'] = 'same-artifact' if same else 'tradeoff' if 'reversal' in vals or {'lower',
            'higher'} <= vals else 'unresolved' if 'overlap' in vals else 'left-dominates' if 'lower' in vals else 'right-dominates' if 'higher' in vals else 'equal'
    v['human_diag'] = human
    return v


def audit(root, folder, file):
    started = time.perf_counter()
    rows = g.frozen(root, root / 'audit.json')
    plan = g.pin(folder)
    manifest = l.read(root / 'manifest.json')
    support = {}
    src = l.read(folder / 'sources.json')
    candidates = []
    groups = collections.defaultdict(list)
    for row, rec in rows:
        board = rec['board']
        if board not in support:
            supp = g.readpacket(root / 'support' / (board + '.json'))
            support[board] = supp
            assert supp['fieldplan'] == l.digest(plan) and supp['program'] == l.sha(g.__file__) and (supp['lock'] == l.digest([r for _,
                r in rows if r['board'] == board]))
        victim = one(root, folder, row, rec, plan, support[board], src[board])
        candidates.append(victim)
        groups[rec['board'], rec['seed']].append(victim)
    coverage = {}
    comparisons = []
    fronts = {}
    for match, items in groups.items():
        for scope in ('nominal', 'nominated', 'paired', 'all', 'FV'):
            pool = [y for y in items if (scope in ('all', 'FV') or y['chosen']) and (scope not in ('all',
                'nominated') or y['arm'] != 'human')]
            outcomes = collections.Counter()
            disqualified = set()
            eligible = {v['artifact_sha'] for v in pool if v['arm'] != 'human' and v['strict'] and v['measurements'].get(scope,
                {}).get('complete')}
            for x, y in itertools.combinations(pool, 2):
                if x['arm'] == 'human':
                    x, y = (y, x)
                if scope == 'FV' and (not (x['chosen'] and y['chosen'])) and (len(items) > 12):
                    continue
                q = compare(x, y, scope, x['chosen'] and y['chosen'] or len(items) <= 9)
                comparisons.append(q)
                outcomes[q['outcome']] += 1
                if y['arm'] != 'human' and x['arm'] != 'human' and q['full']:
                    if q['outcome'] == 'left-dominates':
                        disqualified.add(y['artifact_sha'])
                    if q['outcome'] == 'right-dominates':
                        disqualified.add(x['artifact_sha'])
            key = match[0] + '-' + str(match[1]) + '/' + scope
            fronts[key] = dict(artifacts=len(eligible), surviving=sorted(eligible - disqualified),
                dominated=sorted(disqualified), outcomes=dict(outcomes))
    for arm in sorted({u['arm'] for u in candidates}):
        items = [z for z in candidates if z['arm'] == arm and z['chosen']]
        coverage[arm] = dict(labels=len(items), distinct=len({v['artifact_sha'] for v in items}),
            strict=sum((z['strict'] for z in items)), fv=sum((z.get('fv_complete',
            False) for z in items)), full={name: sum((z['measurements'].get(name,
            {}).get('complete', False) for z in items)) for name in ('nominal',
            'nominated', 'paired', 'all', 'human')})
    result = dict(manifest=manifest['manifest_sha256'], fieldplan=l.digest(plan),
        file=l.sha(__file__), program=l.sha(p.__file__), coverage=coverage,
        records=candidates, comparisons=comparisons, pareto=fronts)
    g.save(file, result)
    print('verified', len(candidates), 'labels', len({z['job'] for z in candidates}),
        'jobs', len(comparisons), 'pairs', round(time.perf_counter() - started,
        1), 's', flush=True)
    print(coverage, flush=True)
