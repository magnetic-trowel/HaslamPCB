# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind field windows to input geometry alone. No candidate inspection or scoring."""
from __future__ import annotations
import os, sys, math, statistics, hashlib
from pathlib import Path
import run10 as r
r.independent()
import native10 as n, inputs10 as i, fields10 as f, lock10 as l, dc10 as d
from verify import plain
import re
if not __debug__:
    raise RuntimeError('the independent tests require assertions enabled')


def valid_label(value):
    if not isinstance(value, str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]*', value):
        raise ValueError('invalid benchmark identifier')
    return value
BASE = (0.3, 0.2)
LADDER = (0.25, 0.175, 0.15, 0.125, 0.225, 0.1875, 0.1625, 0.1375,
    0.1125, 0.1, 0.275, 0.2375, 0.2125, 0.19375, 0.18125, 0.16875,
    0.15625, 0.14375, 0.13125, 0.11875, 0.10625, 0.121875, 0.109375,
    0.096875, 0.09375, 0.0875, 0.08125)


def geometry(b):
    """Field and FV supports depend exclusively on the board outline and stack."""
    minx, miny, maxx, maxy = n.sh.union_all(b.outline).bounds
    assert minx < maxx and miny < maxy
    limits = [minx - 3, miny - 3, maxx + 3, maxy + 3]
    cols = maxx - minx + 6
    rows = maxy - miny + 6
    st, w, c = f.evaluate.assume_stackup(b)
    layers = len(st.copper)
    # Under a 7 GiB worker pool. R11 examples peaked at ~1.52 GiB for
    # 434.5k panels. Reserve 512 MiB runtime and 8 KiB per potential panel
    # at two layers (thicker kernels at four). One large solve at a time.

    def size(p):
        return math.ceil(cols / p) * math.ceil(rows / p) * layers

    def memory(p):
        return math.ceil(512 + (8 if layers == 2 else 12) * size(p) / 1024)
    limit = 6144
    a = [p for p in BASE + LADDER if memory(p) <= limit]
    assert a[:2] == list(BASE)
    return dict(outline_mm=[minx, miny, maxx, maxy], window_mm=limits,
        layers=layers, stackup_sha256=l.digest(plain(st.to_dict())), nominal_mm=list(BASE),
        support_mm=a, reference_mm=d.mesh_sizes(b, (0.1, 0.065)), requirements=[dict(pitch_mm=p,
        max_panels=size(p), predicted_MiB=memory(p)) for p in a])


def sourceconfig(b, src):
    """Probe identities bind before layouts are submitted. Do not infer voltage slew."""
    ids = set()
    for spec in src['sources']:
        assert isinstance(spec, dict)
        net = spec['net']
        assert net in b.nets and net not in ids
        ids.add(net)
        keys = [net]
        for obs in ('victims', 'reference'):
            assert isinstance(spec[obs], list)
            assert all((x in b.nets for x in spec[obs]))
            keys += spec[obs]
        assert len(set(keys)) == len(keys)
        slew = spec.get('dv_dt_V_s')
        assert slew is None or i.number(slew)
    return len(ids)


def generate(fixtures, sources, dest, pins, adjunct):
    """Verify input copper, fixture hashes and all terminal and auxiliary declarations."""
    if set(pins) != set(fixtures):
        raise ValueError('pin ledger and directory index disagree')
    assert fixtures.keys() == sources.keys()
    homes = {}
    humans = []
    observations = {}
    for name, folder in sorted(fixtures.items()):
        valid_label(name)
        home = Path(folder)
        q = pins[name]
        seeds = q['seeds']
        if not all((Path(fn).name == fn and fn not in ('', '.', '..') for fn in q['inputs'])):
            raise ValueError('expected plain fixture filenames')
        if q['inputs'] != {fn: l.sha(home / fn) for fn in q['inputs']}:
            raise ValueError('fixture input hash mismatch for ' + name)
        if q['original'] != l.sha(home / 'human.kicad_pcb'):
            raise ValueError('original hash mismatch')
        if any((path.name not in q['inputs'] for path in l.fixture(home).values())):
            raise ValueError('unpinned grading input')
        paths = l.fixture(home)
        human = paths['source' + l.PCB]
        file0 = l.hashes(l.board_files(human))
        b = n.load(human)
        cfg = i.inputs(home, b)
        if cfg['drives']:
            raise ValueError('use the R10 switching study for PWM waveforms')
        if not all((q['complete'] for q in cfg['closure'].values())):
            raise ValueError('undeclared loop closure')
        g = geometry(b)
        count = sourceconfig(b, sources[name])
        homes[name] = dict(case=l.digest(l.hashes(paths)), human=file0,
            seeds=seeds, geometry=g, source_sha256=l.digest(sources[name]))
        observations[name] = dict(free=q.get('movable'), footprints=len(b.footprints),
            nets=len(b.nets), layers=len(b.stackup.copper), rails=len(cfg['loads']),
            loops=len(cfg['loops']), receivers=sum(('receiver' in t for t in cfg['loops'].values())),
            closures=sum((v['complete'] for v in cfg['closure'].values())),
            sense=len(cfg['sense']), operating=len(cfg['drives']), electric=count,
            heaters=len(cfg['thermal']['part_W']))
        for seed in seeds:
            humans.append(dict(board=name, arm='human', id='published', seed=seed,
                chosen=True, data=str(home), file=str(human), files=file0, stage='layout'))
    bound = l.seal(humans)
    assert len(humans) == sum((len(x['seeds']) for x in homes.values()))
    for row in bound['rows']:
        assert row['case'] == homes[row['board']]['case']
    dest.mkdir(parents=True, exist_ok=True)
    packet = plain(dict(schema='haslam.referee.fixed-window/12', boards=homes,
        sources=l.digest(sources), frozen=adjunct or {}, program=l.sha(__file__),
        native=r.fingerprint('native'), dc=r.fingerprint('dc'), field=r.fingerprint('field'),
        footprint_support=observations, manifest=bound['manifest_sha256'],
        policy=dict(halo_mm=3, nsub=2, harmonics=[1, 3, 5], nominal='two predeclared pitches retained even if another board or control cannot use one',
        extra='first two topologically faithful shared supports in predeclared order only; reject any lumped link, split, join or unresolved terminal',
        published='as-submitted copper only. Refill gate reported separately. No forced replacement.')))
    for fn, obj in [('pins', pins), ('humans', humans), ('sources',
        sources), ('fixtures', fixtures), ('fieldplan', dict(packet, sha256=l.digest(packet)))]:
        p = dest / (fn + '.json')
        if p.exists():
            assert obj == l.read(p)
        else:
            l.write(p, obj)
    print('bound', len(homes), len(humans), l.sha(dest / 'fieldplan.json'), l.sha(dest / 'humans.json'), flush=True)


def freeze(inputs, pins, sources, target, expected):
    """Start from the neutral, pinned enrollment ledger. Do not open candidate artifacts."""
    if l.sha(pins) != expected:
        raise ValueError('wrong enrollment digest')
    index = l.read(inputs)
    locations = {k: str((inputs.parent / Path(v)).resolve()) for k, v in index.items()}
    evidence = dict(pins=l.sha(pins), inputs=l.sha(inputs), sources=l.sha(sources))
    generate(locations, l.read(sources), target, l.read(pins), evidence)
    if evidence != dict(pins=l.sha(pins), inputs=l.sha(inputs), sources=l.sha(sources)):
        raise ValueError('enrollment changed during freeze')
