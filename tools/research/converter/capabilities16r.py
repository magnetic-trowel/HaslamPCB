# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Check actual use of layout operators and replay residual widening opportunities."""
from collections import Counter,defaultdict
from math import dist
from pathlib import Path
import sys
from joint16 import read,save,parts
from board15 import load,Return
from evolve16d import tracks_of,obstacles
from shift16j import open_side
from stage15 import WIDTHS


def survey(d):
    j = read(d/'joint.json')
    limit = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
    protected = read(d/'policy.json').get('protected',[])
    stats = Counter()
    methods = Counter()
    layouts = {}
    for k in sorted(j['ranked'],key=lambda k:j['records'][k]['metrics']['loss_W']):
        x = j['records'][k]
        key = x['layout']
        if key in layouts:
            continue
        r = read(d/(key+'.route'))
        b = load(d/(key+'.kicad_pcb'))
        ts = tracks_of(b)
        vs = [(v.x,v.y,v.net) for v in b.vias]
        angles = r.get('angles',{})
        bus = Return(**r['distribution_bus']) if r.get('pour') and 'distribution_bus' in r else None
        obs = obstacles(parts(x['model']),r['pos'],angles,vs,bus)
        m = r.get('mutation') or {}
        w = m.get('work',{})
        o = r.get('opening',{}) if not r['parent'] else {}
        a = x['intent']
        amps = dict(zip(ts,a['section_A'],strict=True))
        fresh = not r['parent']
        work = Counter()
        open_side(ts,obs,limit,a['loads'],protected,work,amps)
        joins = defaultdict(list)
        for t in ts:
            if t.net in a['loads']:
                for p in t[:2]:
                    joins[t.net,t.layer,p].append(t.width)
        local = sum(all(len(v)==2 and max(v)>t.width for v in
                        (joins[t.net,t.layer,p] for p in t[:2]))
                    for t in ts if t.net in a['loads'])
        methods[m.get('method',r['strategy'])] += 1
        data = dict(layouts=1,starts=int(fresh),graded_starts=int(fresh and r['intent'].get('early',False)),
                    edited=int(not fresh),offsets=o.get('offsets',0)+w.get('offsets',0),
                    used_offset=int(bool(o.get('offsets') or w.get('offsets'))),
                    paths=w.get('single_paths',0),joint_paths=w.get('joint_paths',0),
                    rotated=int(any(angles.values())),pours=int(bool(r['pour'])),
                    moved=int(fresh and bool(r.get('moved_for_width'))),
                    narrow_between_wide=local,residual=work['offsets'],more_possible=int(bool(work['offsets'])),
                    geometric_squares=work['saved_squares'],sharp_fallback=int(m.get('method')=='sharp'
                    and r['requested']!='sharp'))
        stats.update(data)
        layouts[key] = dict(data,key=k)
    return dict(stats=stats,methods=methods,layouts=layouts)


def audit(root):
    summary = {}
    per_run = {}
    for name,job in read(root/'manifest.json').items():
        row = per_run[name] = survey(root/name)
        arm = summary.setdefault(job['arm'],dict(stats=Counter(),methods=Counter()))
        for k in arm:
            arm[k].update(row[k])
    save(root/'operators.json',dict(summary=summary,runs=per_run))
    print(summary)


def fitting(root):
    from host16p import envelope
    from clearance16r import Fitter
    from remap16q import control_fit
    outputs = {}
    for name,j in read(root/'manifest.json').items():
        d = root/name
        result = read(d/'joint.json')
        served = defaultdict(set)
        moves = Counter()
        for layout in sorted({result['records'][k]['layout'] for k in result['ranked']}):
            r = read(d/(layout+'.route'))
            env = envelope(d/(layout+'.kicad_pcb'),r,r['model'])
            solver = Fitter(env)
            for i,h in enumerate(j['hosts']):
                site = j['sites'][h['site']]
                rigid = control_fit(env,site,h)
                if rigid:
                    served['center'].add(i)
                    served['clearance'].add(i)
                    moves['center'] += 1
                elif solver.fit(site,h):
                    served['clearance'].add(i)
                    moves['added'] += 1
        outputs[name] = dict(poses=moves,hosts={k:len(served[k]) for k in ('center','clearance')})
    save(root/'fitting.json',outputs)


if __name__=='__main__':
    audit(Path(sys.argv[1]))
    fitting(Path(sys.argv[1]))
