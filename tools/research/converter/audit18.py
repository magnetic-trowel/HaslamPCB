# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Re-import each routed layout, solve individual terminal drives and direct heat.
Compare the same-design cohort with independent SPICE and a finer spatial subset.
"""
import sys
from time import perf_counter,sleep
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import numpy as np
from study18 import CASES,timed
from provider18 import footprint_area,digest,read,save,require,AXES
from island18 import field,barrier
from score18 import Project,evaluate
from layout14 import file_hash
from spice18 import verify
from report17 import ranking,stats


def replay(task):
    path,b,j,choices,probe,refine = task
    layout = b['layout']
    start = perf_counter()
    require(file_hash(path)==layout['sha'],'copper changed')
    distance = barrier(path,j['request']['corridor_mm'],j['request'].get('host'))
    require(abs(distance-layout['barrier_mm'])<1e-8,'changed isolation projection')
    m = j['model']
    f = field(path,m,direct=True)
    build = perf_counter()-start
    area = footprint_area(layout)
    proj = Project(f,True)
    screen = Project(f,False)
    errors = Counter()
    records = {}
    direct_s = reduced_s = 0.
    for key,d in choices.items():
        start = perf_counter()
        a,_ = evaluate(j,d,screen,area)
        reduced_s += perf_counter()-start
        start = perf_counter()
        z,rows = evaluate(j,d,proj,area,steps=40)
        direct_s += perf_counter()-start
        records[key] = z
        for k in z:
            errors[k] = max(errors[k],abs(a[k]-z[k]))
        if key==probe:
            points = rows
    # Low input rated, high input idle. No tuning on outcomes.
    obs = []
    r = j['request']
    tests = [(min(r['vin_V']),r['rated_W']),(max(r['vin_V']),min(q['power_W'] for q in r['profile']))]
    if len(r['profile'])>2:
        tests.extend((sum(r['vin_V'])/2,q['power_W']) for q in r['profile']
                     if tests[1][1]<q['power_W']<tests[0][1])
    for v,p in tests:
        row = next(q for q in points if q['vin_V']==v and q['power_W']==p)
        result = verify(m,choices[probe],row,j['request']['vout_V'],512,f['R'])
        if refine:
            result['fine'] = verify(m,choices[probe],row,j['request']['vout_V'],2048,f['R'])['observed']
        obs.append(dict(result,mode=row['mode'],vin_V=row['vin_V']))
    record = dict(records=records,sha=layout['sha'],probe=probe,
                  build_s=build,direct_s=direct_s,reduced_s=reduced_s,errors=errors,spice=obs)
    if refine:
        refined = Project(field(path,m,direct=True,span=.95),True)
        metrics,_ = evaluate(j,choices[probe],refined,area,steps=40)
        record['mesh'] = {k:abs(x-records[probe][k]) for k,x in metrics.items()}
    return path.stem,record


def run(root,workers,cases=CASES):
    report = {}
    for name,*_ in cases:
        d = root/name/'out'
        while not (d/'clock.json').exists():
            sleep(10)
        ledger = read(d/'ledger.json')
        archive = read(d/'joint.json')
        j = read(d/'flyback.json')
        axes = archive['axes']
        require(digest(j)==archive['packet_sha256'],'changed input')
        by = {}
        for key,x in archive['records'].items():
            by.setdefault(x['layout'],{})[key] = archive['designs'][x['design']]
        folder = root/name/'controls'
        folder.mkdir(exist_ok=True)
        tasks = []
        for i,tag in enumerate(sorted(by,key=lambda k:digest([k,name]))):
            b = ledger[tag]
            probe = min(by[tag],key=lambda k:digest([k,name]))
            if not (folder/(tag+'.json')).exists():
                tasks.append((d/b['board'],b,j,by[tag],probe,i<3))
        def work():
            with ProcessPoolExecutor(workers) as pool:
                for k,z in pool.map(replay,tasks):
                    save(folder/(k+'.json'),z)
                    print(name,k,flush=True)
        _,clock = timed(work)
        cold = {tag:read(folder/(tag+'.json')) for tag in by}
        results = list(cold.values())
        fast,full = {},{}
        for tag,item in cold.items():
            require(item['sha']==ledger[tag]['layout']['sha'] and item['records'].keys()==by[tag].keys(),
                    'different control population')
            for k,z in item['records'].items():
                fast[k] = [archive['records'][k]['metrics'][a] for a in axes]
                full[k] = [z[a] for a in axes]
        # Check all assignments against brute dominance in small blocks.
        def brute(data):
            keys = list(data)
            y = np.asarray(list(data.values()))
            answer = set()
            for offset in range(0,len(keys),32):
                x = y[offset:offset+32,None,:]
                dom = ((y<=x).all(2)&(y<x).any(2)).any(1)
                answer.update(k for k,v in zip(keys[offset:],dom) if not v)
            return answer
        left,right = brute(fast),brute(full)
        require(set(archive['front'])==left,'incorrect published frontier')
        chosen = [x['probe'] for x in results]
        comparison = ranking({k:fast[k] for k in chosen},{k:full[k] for k in chosen})
        obs = [z for x in results for z in x['spice']]
        report[name] = dict(clock=dict(clock,cached=len(by)-len(tasks)),retries=sum(bool(x.get('relaxed')) for x in obs),search=read(d/'clock.json'),layouts=len(cold),assignments=len(full),
            distinct=len({ledger[k]['layout']['copper'] for k in cold}),winner=read(d/'winner.json')['choices'][0],
            reasons=Counter(x['reason'] for x in ledger.values() if 'reason' in x),cases=len(obs),
            modes=Counter(x['mode'] for x in obs),full_front=len(right),screen_front=len(left),hits=len(left&right),direction=comparison,
            direct_s=sum(x['direct_s'] for x in results),reduced_s=sum(x['reduced_s'] for x in results),
            extraction_s=sum(x['build_s'] for x in results),
            errors={k:max(abs(x[i]-fast[key][i]) for key,x in full.items()) for i,k in enumerate(axes)},
            mesh={k:max(x['mesh'][k] for x in results if 'mesh' in x) for k in axes},
            spice={k:stats(x['relative'][k] for x in obs) for k in obs[0]['relative']},
            convergence={k:stats(abs(x['fine'][k]/x['observed'][k]-1) for x in obs if 'fine' in x)
                         for k in obs[0]['relative']})
        save(root/'audit.json',report)
        print(name,len(cold),len(full),len(left),len(right),len(left&right),flush=True)


if __name__=='__main__':
    if sys.argv[3:4]==['--bank']:
        from study18b import CASES as banks
        subset = [case for case in banks if not sys.argv[4:] or case[0] in sys.argv[4:]]
        require(subset,'unknown campaign')
        run(Path(sys.argv[1]),int(sys.argv[2]),subset)
    else:
        run(Path(sys.argv[1]),int(sys.argv[2]))
