# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, pooled scoring of the four M16d arms from persisted control runs."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import csv
import sys
from math import isfinite
from statistics import median

from kit13 import read,save,digest
from joint16 import DEFAULT,require,vector
from audit14b import brute
from board15 import load,file_hash
from evolve16d import check_angles

ARMS = ('base','deep','local','combo')


def timing(out):
    # A repeat is usable only if every attempt reproduced its assigned copper,
    # circuit, eligibility and metrics. Elapsed times exclude the cold audit.
    repeat = out.parent/'isolated'/out.name
    if (repeat/'timing.json').exists():
        def evidence(d):
            j = read(d/'joint.json')
            return ([(k,x.get('copper'),x['stack'],x['model']) for k,x in sorted(read(d/'ledger.json').items())],
                    {k:(x['status'],x.get('metrics')) for k,x in j['records'].items()})
        require(evidence(repeat)==evidence(out),'timing repeat differs')
        return repeat
    return out


def raw(rows):
    return tuple(max((-1 if k=='headroom_A' else 1)*x[k] for x in rows) for k in DEFAULT)


def score(out,arm,rail,budget):
    result = read(out/'joint.json')
    ledger = read(out/'ledger.json')
    timed = timing(out)
    t = timed/'timing.json'
    profile = read(t)
    profile['source'] = out.parent.name+'/'+out.name
    start = t.stat().st_mtime-profile['wall_s']
    revisit = read(timed/'retry-time.json') if (timed/'retry-time.json').exists() else {}
    start = revisit.get('start',start)
    audit = read(out/'audit.json')
    require(not any(audit[k] for k in ('missed','extra','bad_witnesses','unaccounted_valid','unexpected_invalid')),
            'independent audit disagreement')
    truth,observed,early,rows = {},{},{},[]
    angles,methods = Counter(),Counter()
    depth = {}
    checked = 0
    errors = Counter()
    designs,placements = set(),set()
    for name,x in sorted(ledger.items()):
        if 'copper' not in x:
            continue
        r = read(out/(name+'.route'))
        depth[name] = 1+depth[r['parent']] if r['parent'] else 0
        angles.update(a for a in r.get('angles',{}).values() if a)
        methods[r.get('mutation',{}).get('method','none')] += 1
        placements.add(digest([r['pos'],{k:a for k,a in r.get('angles',{}).items() if a}]))
    for k,r in result['records'].items():
        name = r['layout']
        geom = read(out/(name+'.route'))
        key = digest([geom['copper'],geom['stack'],{k:v for k,v in geom.get('angles',{}).items() if v},r['model']])
        designs.add(key)
        data = read(out/(k+'.cold'))
        path = out/(k+'.kicad_pcb')
        require(file_hash(path)==data['sha'],'changed cold board')
        b = load(path)
        check_angles(b,geom.get('angles',{}))
        flag = data.get('error') or ', '.join(data.get('flags',[]))
        seconds = (timed/(k+'.json')).stat().st_mtime-start
        if name in revisit.get('changed',[]):
            seconds = profile['wall_s']
        changes = Counter()
        widths = {}
        for tr in b.tracks:
            for pt in [tr.start,tr.end]:
                node = (tr.net,tr.layer,pt)
                widths.setdefault(node,[]).append(tr)
        for (net,layer,pt),edges in widths.items():
            if len(edges)==2 and edges[0].width!=edges[1].width:
                def direction(tr):
                    return tr.start[0]-tr.end[0],tr.start[1]-tr.end[1]
                (a,c),(u,v) = map(direction,edges)
                if abs(a*v-u*c)<1e-9:
                    changes[net] += 1
        record = dict(rail=rail,arm=arm,id=k,layout=name,key=key,board=path.name,sha=data['sha'],controller=r['model']['card']['mpn'],
                      stack=geom['stack'],width=geom['width'],pour=geom['pour'],depth=depth[name],
                      method=geom.get('mutation',{}).get('method','none'),rotations=len([a for a in geom.get('angles',{}).values() if a]),
                      tracks=len(b.tracks),vias=len(b.vias),steps=sum(changes.values()),status=r['status'],
                      exclusion=flag,seconds=seconds,front=k in result['front'],cases=len(data.get('rows',[])))
        rows.append(record)
        if not flag:
            y = raw(data['rows'])
            require(all(isfinite(t) for t in y),'invalid cold values')
            truth[k] = y
            record.update(dict(zip(DEFAULT,(*y[:3],-y[3]),strict=True)))
            record['min_efficiency'] = min(x['efficiency'] for x in data['rows'])
        if r['status']=='verified':
            observed[k] = vector(r['metrics'],DEFAULT)
            if seconds<=budget:
                early[k] = observed[k]
        if 'rows' in data:
            cold = {(x['vin'],x['stress'],x['current_A']):x for x in data['rows']}
            for x in read(out/(k+'.json')).get('rows',[]):
                ref = cold[x['vin'],x['stress'],x['current_A']]
                for a in (*DEFAULT,'copper_W','efficiency','output_V'):
                    errors[a] = max(errors[a],abs(x[a]-ref[a]))
                checked += 1
    require(set(brute(truth,4))==set(result['front']),'published front')
    def directions(indices):
        counts = Counter()
        for a,b in indices:
            for x,y,u,v in zip(observed[a],observed[b],truth[a],truth[b],strict=True):
                counts['same' if (x-y)*(u-v)>0 else 'tie' if x==y and u==v else 'changed'] += 1
        return counts
    by_layout = {result['records'][k]['layout']:k for k in observed}
    descendants = [(k,by_layout[x['parent']]) for name,x in ledger.items()
                   if (k:=by_layout.get(name)) and x.get('parent') in by_layout]
    direct = {row['key']:truth[row['id']] for row in rows if row['id'] in truth}
    equal_time = {row['key']:early[row['id']] for row in rows if row['id'] in early}
    report = dict(profile,attempts=len(ledger),routed=len(depth),assignments=len(rows),valid=len(truth),
                  field_failures=Counter(r['reason'] for r in ledger.values() if r['status']=='unresolved_field'),
                  exclusions=Counter(r['exclusion'] for r in rows if r['exclusion']),
                  controls=audit['cases'],matched=checked,errors=errors,front=len(result['front']),
                  directions=directions(combinations(observed,2)),children=directions(descendants),
                  best=list(min(truth.values())),angles=angles,methods=methods,max_depth=max(depth.values()),
                  steps=median(r['steps'] for r in rows),tracks=median(r['tracks'] for r in rows),
                  time_cut_s=budget,early=len(early),early_best=min(early.values(),default=None))
    return report,direct,equal_time,rows,designs,placements


def compare(root):
    reports = {}
    rows = []
    for rail in ('boost','crossing'):
        dirs = {a:root/(a+'-'+rail) for a in ARMS}
        for a,d in dirs.items():
            rerun = root/'registered'/d.name
            if (rerun/'audit.json').exists():
                dirs[a] = rerun
        cut = min(read(timing(d)/'timing.json')['wall_s'] for d in dirs.values())
        results = {a:score(d,a,rail,cut) for a,d in dirs.items()}
        full = {k:v for _,truth,*_ in results.values() for k,v in truth.items()}
        pooled = set(brute(full,4))
        require(all(len(read(d/'joint.json')['records'])==len(r[3]) for d,r in zip(dirs.values(),results.values())),'coverage')
        summary = dict(vector_order=['loss_W','ripple_V','max_C','negative_headroom_A'],
                       unique_designs=len(set.union(*(r[4] for r in results.values()))),
                       unique_placements=len(set.union(*(r[5] for r in results.values()))),
                       pooled_front=len(pooled),arms={})
        for a,(report,truth,early,records,_,_) in results.items():
            report.update(pooled=len(pooled.intersection(truth)),early_pooled=len(pooled.intersection(early)))
            summary['arms'][a] = report
            for r in records:
                r['pooled'] = r['key'] in pooled
                rows.append(r)
        reports[rail] = summary
    save(root/'comparison.json',reports)
    archive = []
    for r in rows:
        if r['pooled']:
            source = reports[r['rail']]['arms'][r['arm']]['source']
            d = root/source.split('/',1)[1] if source.startswith(root.name+'/') else root/source
            board = d/r['board']
            require(r['front'] and file_hash(board)==r['sha'],'invalid pooled board')
            archive.append(dict(r,board=board.relative_to(root).as_posix()))
    save(root/'frontier.json',dict(release=False,axes=DEFAULT,choices=archive))
    with (root/'comparison.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    return reports


if __name__=='__main__':
    compare(Path(sys.argv[1]))
