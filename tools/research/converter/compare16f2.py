# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare only fully completed batches. Cold truth from fresh exported copper."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import csv
import sys
from zipfile import ZipFile,ZIP_DEFLATED

from joint16 import read,save,file_hash,require,DEFAULT,vector,digest
from compare16d import brute,raw
from compact16f import load,describe,tracks_of
from render16e import panel

NAMES = dict(e='M16e',f='M16f',r1='Round 1',r2='Round 2',g='M16g',h='M16h')


def window(d):
    profile = read(d/'timing.json')
    limits = [f for f in sorted(d.glob('round-*.json')) if read(f)['seconds']<=profile['limit_s']]
    require(limits,'no completed batch')
    return int(limits[-1].stem.split('-')[1]),read(limits[-1]),profile


def study(d,cold=True):
    count,last,timing = window(d)
    j = read(d/'joint.json')
    ledger = read(d/'ledger.json')
    def inside(name):
        return name in last['accepted'] if 'accepted' in last else int(name[1:])<count
    items = {k:r for k,r in j['records'].items() if inside(r['layout'])}
    expected = {k:vector(x['metrics'],DEFAULT) for k,x in items.items() if x['status']=='verified'}
    require(set(brute(expected,4))==set(last['front']),'saved frontier mismatch')
    controls = {}
    rows = []
    errors = Counter()
    matched = 0
    corner_errors = Counter()
    arm,rail = d.name.split('-')
    if cold:
        audit = read(d/'audit.json')
        require(not any(audit[k] for k in ('missed','extra','bad_witnesses','unaccounted_valid','unexpected_invalid')),
                'independent control failed')
    for k,r in items.items():
        name = r['layout']
        route = read(d/(name+'.route'))
        path = d/((k if cold else name)+'.kicad_pcb')
        data = read(d/(k+'.cold')) if cold else dict(read(d/(k+'.json')),sha=route['sha'])
        require(file_hash(path)==data['sha'],'changed board')
        key = digest([route['copper'],route['stack'],{a:b for a,b in route.get('angles',{}).items() if b},r['model']])
        x = dict(id=k,layout=name,key=key,arm=arm,rail=rail,board=path.name,sha=data['sha'],
                 status=r['status'],stack=route['stack'],controller=r['model']['card']['mpn'],
                 strategy=ledger[name]['strategy'],method=route.get('mutation',{}).get('method'),
                 parent=route['parent'],cases=len(data.get('rows',[])))
        x.update(model=digest(r['model']))
        rows.append(x)
        if cold and data.get('rows'):
            ref = {(y['vin'],y['stress'],y['current_A']):y for y in data['rows']}
            for y in read(d/(k+'.json')).get('rows',[]):
                other = ref[y['vin'],y['stress'],y['current_A']]
                for axis in (*DEFAULT,'copper_W','efficiency','output_V'):
                    corner_errors[axis] = max(corner_errors[axis],abs(y[axis]-other[axis]))
                matched += 1
        if not cold and k not in expected:
            continue
        if not data.get('rows') or data.get('flags') or data.get('error'):
            continue
        v = raw(data['rows'])
        controls[k] = v
        x.update(dict(zip(DEFAULT,(*v[:3],-v[3]))),min_efficiency=min(t['efficiency'] for t in data['rows']),
                 copper_W=max(t['copper_W'] for t in data['rows']),
                 loop_nJ=max(.5*e['loop_H']*e['start'][0]**2 for t in data['rows'] for e in t['events'])*1e9)
        if k in expected:
            for axis,a,b in zip(DEFAULT,v,expected[k]):
                errors[axis] = max(errors[axis],abs(a-b))
    front = set(brute(controls,4))
    require(front==set(last['front']) and set(expected)<=controls.keys(),'cutoff control mismatch')
    pairs = Counter()
    children = Counter()
    for a,b in combinations(expected,2):
        child = (items[a]['layout']==ledger[items[b]['layout']]['parent'] or
                 items[b]['layout']==ledger[items[a]['layout']]['parent'])
        for u,v,m,n in zip(expected[a],expected[b],controls[a],controls[b]):
            tag = 'same' if (u-v)*(m-n)>0 else 'tie' if u==v and m==n else 'changed'
            pairs[tag] += 1
            if child:
                children[tag] += 1
    valid = [x for x in rows if x['id'] in front]
    for x in rows:
        if x['id'] not in controls:
            continue
        b = load(d/x['board'])
        r = read(d/(x['layout']+'.route'))
        geom = describe(tracks_of(b),b.vias,r['intent']['loads'])
        geom.pop('nets')
        x.update(geom,display=NAMES[arm]+' '+x['layout'])
    winner = min(valid,key=lambda x:x['loss_W'])
    work = Counter()
    for name,x in ledger.items():
        if inside(name):
            work.update((x.get('mutation') or {}).get('work',{}))
    report = dict(timing,completed=count,last_s=last['seconds'],assigned=len(items),valid=len(controls),
                  cases=sum(x['cases'] for x in rows),pairs=pairs,children=children,errors=errors,matched=matched,corner_errors=corner_errors,
                  verified=len(expected),winner=winner['id'],front=len(front),work=work,
                  failures=Counter(x['status'] for k,x in ledger.items() if inside(k) and x['status']!='extracted'))
    return report,rows,valid


def run(root,arms,cold,revision='M16f.2'):
    summary,records,choices = {},[],[]
    direction,expanded = {},[]
    for rail in ('boost','crossing'):
        union = {}
        origin = {}
        meta = None
        for arm in arms:
            d = root/(arm+'-'+rail)
            h = read(d/'input.json')
            current = [h['spec'],h['options'],h['seed']]
            if meta:
                require(meta==current,'different problem')
            meta = current
            report,rows,valid = study(d,cold)
            summary[d.name] = report
            records.extend(rows)
            for row in rows:
                if 'loss_W' not in row:
                    continue
                k = row['key']
                v = vector(row,DEFAULT)
                require(k not in union or union[k]==v,'inconsistent physical identity')
                union[k] = v
            for row in valid:
                origin[row['key']] = row
            winner = next(x for x in valid if x['id']==report['winner'])
            print(d.name,report['completed'],report['assigned'],report['valid'],report['front'],
                  winner['id'],[round(winner[x],6) for x in (*DEFAULT,'copper_W','loop_nJ')],flush=True)
        pooled = set(brute(union,4))
        choices.extend(origin[k] for k in sorted(pooled))
        unique = {x['key']:x for x in records if x['rail']==rail and 'loss_W' in x}
        six = {k:union[k]+(x['copper_W'],x['loop_nJ']) for k,x in unique.items()}
        expanded.extend(unique[k] for k in sorted(brute(six,6)))
        for axis in ('copper_W','loss_W','max_C','loop_nJ'):
            counts = Counter()
            for x,y in combinations(unique.values(),2):
                if (x['model'],x['stack'])!=(y['model'],y['stack']):
                    continue
                delta = (x['length_mm']-y['length_mm'])*(x[axis]-y[axis])
                counts['agrees' if delta>0 else 'reversed' if delta<0 else 'tied'] += 1
            direction[rail+'-'+axis] = counts
        for arm in arms:
            summary[arm+'-'+rail].update(pool=len(pooled),contributed=len({x['key'] for x in records
                if x['rail']==rail and x['arm']==arm and x['key'] in pooled}))
    label = 'verified' if cold else 'pilot'
    save(root/(label+'.json'),dict(summary=summary,choices=choices,expanded=expanded,length_order=direction,unique=len({x['key'] for x in records})))
    def render(pair,title,slug):
        panel([(root/(x['arm']+'-'+x['rail']),x) for x in pair],title,root/(slug+'.png'),revision=revision)
    for arm in arms:
        pair = [next(x for x in records if x['arm']==arm and x['rail']==rail and
                     x['id']==summary[arm+'-'+rail]['winner']) for rail in ('boost','crossing')]
        render(pair,NAMES[arm]+' loss leaders',arm)
    if cold:
        for axis in DEFAULT:
            pair = [min((x for x in choices if x['rail']==rail),key=lambda x:vector(x,[axis])) for rail in ('boost','crossing')]
            render(pair,dict(loss_W='Lowest loss',ripple_V='Lowest ripple',max_C='Coolest',headroom_A='Most headroom')[axis],axis)
        with (root/'all.csv').open('w',newline='') as file:
            w = csv.DictWriter(file,fieldnames=list(dict.fromkeys(k for x in records for k in x)))
            w.writeheader()
            w.writerows(records)
        with ZipFile(root/'boards.zip','w',ZIP_DEFLATED) as z:
            for name in ('verified.json','all.csv'):
                z.write(root/name,name)
            for x in {(r['arm'],r['id'],r['rail']):r for r in choices+expanded}.values():
                d = root/(x['arm']+'-'+x['rail'])
                for name in [x['layout']+'.route',x['board'],x['id']+'.cold',x['id']+'.json']:
                    arc = d.name+'/'+name
                    if arc not in z.namelist():
                        z.write(d/name,arc)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[3:],sys.argv[2]=='cold')
