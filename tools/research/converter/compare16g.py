# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-score time-limited search windows and audit electrical and geometric edits."""
from collections import Counter,defaultdict
from math import dist
from pathlib import Path
import csv
import sys

import compare16f2 as comparison
from joint16 import read,save,require,parts,WIDTHS,signature,digest,network
from audit16 import independent
from shutil import copyfile
from compact16f import blockers
from evolve16d import load,tracks_of,obstacles,Return
from check16f2 import challenge


def limits(d,leader):
    """Length of modeled power traces where design-rule clearance to
    a specific obstacle prevents widening to the largest allowed width.
    This is a geometric diagnostic, not an electrical loss estimate.
    """
    route = read(d/(leader['layout']+'.route'))
    b = load(d/leader['board'])
    ts = tracks_of(b)
    vs = [(v.x,v.y,v.net) for v in b.vias]
    plane = Return(**route['distribution_bus']) if route['pour'] else None
    obs = obstacles(parts(route['model']),route['pos'],route.get('angles',{}),vs,plane)
    width = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
    summary = Counter()
    for row in blockers(ts,obs):
        if row['net'] not in route['intent']['loads']:
            continue
        length = dist(row['start'],row['end'])
        summary['power_mm'] += length
        if row['limit']<width and row['width']<width:
            category = row['kind']
            if category=='land or zone':
                category = 'zone' if ts[row['track']].layer else 'land'
            summary[category+'_mm'] += length
    return dict(summary,width_mm=width)


def telemetry(d,report,rows):
    ledger = read(d/'ledger.json')
    records = read(d/'joint.json')['records']
    group = {x['id']:x for x in rows}
    by = {(x['layout'],x['model']):x for x in rows if 'loss_W' in x}
    methods,coverage,edits,verified = Counter(),Counter(),defaultdict(Counter),{}
    geometries = set()
    for name,item in ledger.items():
        if not d.name.startswith('h-') and int(name[1:])>=report['completed']:
            continue
        methods[item['strategy']] += 1
        if 'copper' in item:
            geometries.add(item['copper'])
        if item['strategy'] in ('reserve','graded') and 'copper' in item:
            route = read(d/(name+'.route'))
            methods['pass_'+str(route.get('reservation_pass','unknown'))] += 1
            methods['support_displacements'] += len(route.get('moved_for_width',[]))
    for k,x in group.items():
        rec = records[k]
        if x['status']=='verified':
            coverage.update(rec['intent'].get('section_coverage',{}))
        if 'loss_W' not in x:
            continue
        row = ledger[x['layout']]
        if x['model']!=row['model']:
            method = 'electrical'
            base = by.get((x['layout'],row['model']))
        else:
            base = by.get((x['parent'],x['model']))
            method = x['method'] or x['strategy']
        if not base or base['stack']!=x['stack']:
            continue
        if method in ('shove','cluster') and (row.get('mutation') or {}).get('work',{}).get('opened_mm',0):
            method = 'opened'
        for axis in ('loss_W','copper_W','max_C','loop_nJ','ripple_V'):
            label = 'improved' if x[axis]<base[axis] else 'worse' if x[axis]>base[axis] else 'tie'
            edits[method][axis+'_'+label] += 1
        verified[k] = dict(parent=base['id'],method=method,
                           delta_W=x['loss_W']-base['loss_W'],delta_copper_W=x['copper_W']-base['copper_W'])
    detail = dict(actions=methods,sections=coverage,edits=edits,matched=verified,
                  unique_copper=len(geometries),verified_physical=len({x['key'] for x in by.values()}))
    if d.name.startswith(('g-','h-')):
        bank = read(d/('bank-%04d.json'%report['completed']))
        require(set(bank['front'])==set(read(d/('round-%04d.json'%report['completed']))['front']),
                'strategy and publication archive differ')
        detail['bank'] = bank
    return detail


def controlled(root,leaders,rail):
    """Untimed factorial check. Fix each winning board and exchange only
    the circuit assignment, then re-export and solve from scratch.
    """
    arms = ('r2','g')
    cases = {}
    for arm in arms:
        name = arm+'-'+rail
        source = root/name
        key = leaders[name]['id']
        cases[arm] = read(source/(key+'.json'))['model']
    if signature(cases['g'])!=signature(cases['r2']):
        return dict(status='different packages')
    table = {}
    for arm in arms:
        name = arm+'-'+rail
        source = root/name
        layout = leaders[name]['layout']
        out = root/('control-'+name)
        out.mkdir(exist_ok=True)
        for file in (layout+'.route',layout+'.kicad_pcb','input.json'):
            copyfile(source/file,out/file)
        for donor,m in cases.items():
            k = layout+'-'+digest(m)[:12]
            if k==leaders[name]['id']:
                data = read(source/(k+'.cold'))
            else:
                save(out/(k+'.json'),dict(layout=layout,model=m,compensation=network(m)))
                independent((out,k))
                data = read(out/(k+'.cold'))
            row = {a:data[a] for a in ('flags','error','values') if a in data}
            if 'values' in row:
                row['copper_W'] = max(x['copper_W'] for x in data['rows'])
                row['loop_nJ'] = max(.5*e['loop_H']*e['start'][0]**2 for x in data['rows']
                                     for e in x['events'])*1e9
            table[arm+'-board-'+donor+'-circuit'] = row
    return table


def release_controls(root,v):
    from zipfile import ZipFile,ZIP_DEFLATED
    from render16e import panel
    pair = []
    for rail in ('boost','crossing'):
        rows = v['control'][rail]
        if 'status' in rows:
            return
        valid = [(row['values'][0],name) for name,row in rows.items()
                 if 'values' in row and not row.get('flags')]
        if not valid:
            return
        _,name = min(valid)
        arm,_,donor,_ = name.split('-')
        original = v['leaders'][arm+'-'+rail]
        n = donor+'-'+rail
        model = read(root/n/(v['leaders'][n]['id']+'.json'))['model']
        k = original['layout']+'-'+digest(model)[:12]
        d = root/(('control-' if k!=original['id'] else '')+arm+'-'+rail)
        data = read(d/(k+'.cold'))
        loss,ripple,temp,_ = data['values']
        r = dict(original,id=k,board=k+'.kicad_pcb',sha=data['sha'],loss_W=loss,ripple_V=ripple,max_C=temp,
                 min_efficiency=min(x['efficiency'] for x in data['rows']),
                 display='%s / %g kHz'%('M16f.2' if arm=='r2' else 'M16g',model['fs']/1000))
        if not (d/'challenge.json').exists() or read(d/'challenge.json')['id']!=k:
            challenge(d,k)
        rows[name]['challenge'] = read(d/'challenge.json')
        pair.append((d,r))
    panel(pair,'Untimed crossover',root/'controls.png',revision='M16g')
    with ZipFile(root/'controls.zip','w',ZIP_DEFLATED) as z:
        for d,r in pair:
            for filename in (r['layout']+'.route',r['board'],r['id']+'.cold',r['id']+'.json','challenge.json','input.json'):
                z.write(d/filename,d.name+'/'+filename)


def finish(root,spice=True):
    comparison.NAMES.update(r2='M16f.2')
    comparison.run(root,['r2','g'],True,revision='M16g')
    v = read(root/'verified.json')
    v['axes'] = ['loss_W','ripple_V','max_C','negative_headroom_A']
    with (root/'all.csv').open(newline='') as stream:
        table = list(csv.DictReader(stream))
    v['unique_valid'] = len({x['key'] for x in table if x['loss_W']})
    v['details'] = {}
    v['leaders'] = {}
    for key,report in v['summary'].items():
        d = root/key
        arm,rail = key.split('-')
        rows = [r for r in table if r['arm']==arm and r['rail']==rail]
        for x in rows:
            for name in ('loss_W','copper_W','max_C','loop_nJ','ripple_V','headroom_A','min_efficiency'):
                if not x[name]:
                    del x[name]
                else:
                    x[name] = float(x[name])
        leader = next(r for r in rows if r['id']==report['winner'])
        data = read(d/(leader['id']+'.json'))
        v['leaders'][key] = dict(leader,**{a:data['model'][a] for a in ('L','fs','C')})
        v['details'][key] = telemetry(d,report,rows)
        v['details'][key]['leader_constraints'] = limits(d,leader)
        v['details'][key].update(spec=read(d/'input.json')['spec'],seed=read(d/'input.json')['seed'])
        if spice:
            result = d/'challenge.json'
            if not result.exists() or read(result)['id']!=report['winner']:
                challenge(d,report['winner'])
            v['details'][key]['ngspice'] = read(result)
    if spice:
        v['control'] = {rail:controlled(root,v['leaders'],rail) for rail in ('boost','crossing')}
        release_controls(root,v)
    save(root/'comparison.json',v)


if __name__=='__main__':
    finish(Path(sys.argv[1]),'--no-spice' not in sys.argv)
