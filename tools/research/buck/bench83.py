# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b.3 paired board study. Signal quantities are RMS in SI, area in mm^2."""
from time import perf_counter
from pathlib import Path
import json
import numpy as np
from layout83 import family,inspect,load_mesh,PORTS
from geometry7 import digest,POP
from coupon6 import LIBRARY,example
from update83 import Anchor,direct,BAND


def objectives(z):
    """Two separate 1 A disturbances. Return copper loss, inductance and host pickup."""
    caps = [LIBRARY[c] for c in POP]+list(example()[1].parts)
    values = []
    for f,m in zip(BAND,z,strict=True):
        s = 2j*np.pi*f
        a = m.copy()
        a[1,1] += 50
        for i,c in enumerate(caps,2):
            a[i,i] += c.R+s*c.L+1/(s*c.C)
            a[i,i] += sum(r*s*t/(1+s*t) for t,r in c.rl)
            a[i,i] += sum(r/(1+s*t) for t,r in c.rc)
        # Input modes leave J1 together. The output mode enters J2.
        for ids,signs,load in [([0,2,3,4,5],[1]*5,.045+s*2e-9),
                                ([6,7,8],[1,1,-1],3.32**2/5)]:
            a[np.ix_(ids,ids)] += load*np.outer(signs,signs)
        I = np.zeros((len(m),2),complex)
        I[[0,8],[0,1]] = 1
        I[1:8] = np.linalg.solve(a[1:8,1:8],-a[1:8][:,[0,8]])
        copper = np.sum(I.conj()*(m @ I),axis=0)
        values.append([sum(copper.real),max(copper.imag)/s.imag,max(abs(50*I[1]))])
    obj = np.max(values,axis=0)
    if min(obj)<=0 or not np.isfinite(obj).all():
        raise ArithmeticError('invalid objectives')
    return obj


def evaluate(root,seed,span=1.4):
    from release7 import reopen
    boards = family(seed)
    rows = []
    for j,b in enumerate(boards):
        key = f'b{seed:04d}-{j}'
        path = root/(key+'.kicad_pcb')
        path.write_text(b.render())
        inspect(path)
        t = perf_counter()
        m = load_mesh(path,span)
        prep = perf_counter()-t
        if not j:
            t = perf_counter()
            anchor = Anchor(m,PORTS)
            startup = perf_counter()-t
        # Alternate solve order within each family.
        def cold():
            t = perf_counter()
            Z = direct(m,PORTS)
            return Z,perf_counter()-t
        if j%2:
            old,seconds = cold()
        z,stats = anchor.trial(m)
        if not j%2:
            old,seconds = cold()
        np.testing.assert_allclose(z,old,rtol=1e-7,atol=1e-10)
        if j==0:
            np.testing.assert_allclose(z,anchor.ports,rtol=1e-7,atol=1e-10)
        alt = objectives(z)
        obj = objectives(old)
        rows.append(dict(id=key,seed=seed,index=j,sha256=digest(path),
                         sites=b.sites,widths=b.widths,area=b.area(),
                         cold=obj.tolist(),trial=alt.tolist(),cold_s=seconds,mesh_s=prep,
                         build_s=startup if not j else 0.,max_error=float(abs(z-old).max()),
                         **stats))
    for row in rows:
        record = reopen(root/(row['id']+'.kicad_pcb'),row['sha256'])
        row['drc'] = record
    return rows


def study(root,count=56):
    root.mkdir(exist_ok=True,parents=True)
    rejected = {}
    # Equal quotas across inductor directions, return corridors and input orientations.
    for group in range(8):
        accepted = 0
        for seed in range(group,4000,8):
            path = root/f'{seed}.json'
            if not path.exists():
                try:
                    rows = evaluate(root,seed)
                except ValueError as exc:
                    reason = str(exc)[:65]
                    print('skip',seed,reason,flush=True)
                    rejected[seed] = reason
                    continue
                path.write_text(json.dumps(rows,allow_nan=False))
            accepted += 1
            print('ok',seed,accepted,flush=True)
            if accepted==count//8:
                break
        if accepted<count//8:
            raise RuntimeError('placement stratum incomplete')
    (root/'rejected.txt').write_text(json.dumps(rejected))


def refine(root,wait=False,count=56):
    """Fresh mesh and fresh complex solves. No inherited currents or panels."""
    from time import sleep
    start = perf_counter()
    seen = set()
    while True:
        for path in sorted(root.glob('[0-9]*.json')):
            if path in seen:
                continue
            out = path.with_suffix('.fine')
            if not out.exists():
                try:
                    records = json.loads(path.read_text())
                except json.JSONDecodeError:
                    continue
                checks = []
                for row in records:
                    board = root/(row['id']+'.kicad_pcb')
                    if digest(board)!=row['sha256']:
                        raise ValueError('board changed')
                    t = perf_counter()
                    m = load_mesh(board,.9)
                    z = direct(m,PORTS)
                    checks.append(dict(id=row['id'],sha256=row['sha256'],fine=objectives(z).tolist(),
                                       fine_s=perf_counter()-t))
                out.write_text(json.dumps(checks))
                print(path.name,flush=True)
            seen.add(path)
        if not wait or len(seen)>=count:
            return
        if perf_counter()-start>3600:
            raise TimeoutError('missing designs')
        sleep(5)


def records(root,count=56):
    rows = []
    for path in sorted(root.glob('[0-9]*.json'),key=lambda p:int(p.stem)):
        run = json.loads(path.read_text())
        checks = json.loads(path.with_suffix('.fine').read_text())
        if len(run)!=7 or len(checks)!=7:
            raise ValueError('incomplete family')
        for j,(row,check) in enumerate(zip(run,checks)):
            board = root/(row['id']+'.kicad_pcb')
            if (row['seed']!=int(path.stem) or row['index']!=j or row['id']!=check['id']
                    or digest(board)!=row['sha256'] or row['sha256']!=check['sha256']
                    or row['sha256']!=row['drc']['sha256'] or row['drc']['violations']
                    or row['drc']['unconnected']):
                raise ValueError('stale or invalid board')
            rows.append(row|check)
    if (len(rows)!=7*count or len({r['sha256'] for r in rows})!=len(rows)
            or len({json.dumps(r['sites'],sort_keys=True) for r in rows})!=count):
        raise ValueError('incomplete or duplicate placements')
    return rows


def frontier(values):
    """Strict dominance, all objectives minimized. Preserve ties."""
    x = np.array(values)
    if x.ndim!=2 or not len(x) or not np.isfinite(x).all():
        raise ValueError('invalid objective matrix')
    return {i for i,y in enumerate(x) if not np.any(np.all(x<=y,axis=1)&np.any(x<y,axis=1))}


def oracle(values):
    # Independently insert each point in an evolving nondominated set.
    def dominates(a,b):
        return all(x<=y for x,y in zip(a,b)) and any(x<y for x,y in zip(a,b))
    keep = []
    for i,x in enumerate(values):
        if not any(dominates(values[j],x) for j in keep):
            keep = [j for j in keep if not dominates(x,values[j])]+[i]
    return set(keep)


def direction(values,reference):
    a,b = [x.reshape(-1,7,4) for x in (values,reference)]
    da,db = [x[:,1:]/x[:,:1]-1 for x in (a,b)]
    signal = abs(db)>1e-8
    agree = da*db>0
    def summary(mask):
        return dict(correct=(mask&agree).sum(axis=(0,1)).tolist(),total=mask.sum(axis=(0,1)).tolist())
    return dict(all=summary(signal),material=summary(abs(db)>.01),
                screened=summary(abs(da)>.04),ties=int((~signal).sum()))


def candidates(est,bound):
    """Only discard a candidate when another is better even at the interval endpoints."""
    if np.any(bound<0) or not np.isfinite(bound).all() or not np.isfinite(est).all():
        raise ValueError('invalid screening bounds')
    low,high = est*(1-bound),est*(1+bound)
    return {i for i,y in enumerate(low)
            if not np.any(np.all(high<=y,axis=1)&np.any(high<y,axis=1))}


def protected(x,truth):
    """First two interleaved families per stratum calibrate. Audit the remaining 40."""
    train = np.arange(len(x))<112
    bound = 1.25*np.max(abs(truth[train]/x[train]-1),axis=0)
    est = x[~train]
    keep = candidates(est,bound)
    actual = truth[~train]
    expected = oracle(actual)
    result = {sorted(keep)[j] for j in frontier(actual[sorted(keep)])}
    active = list(range(112))+[112+i for i in sorted(keep)]
    combined = {active[j] for j in frontier(truth[active])}
    return dict(margins=bound.tolist(),holdout=len(est),kept=len(keep),
                outside=np.sum(abs(actual/est-1)>bound,axis=0).tolist(),
                combined_difference=len(combined^oracle(truth)),
                front=len(expected),missed=len(expected-result),extra=len(result-expected))


def report(root):
    import csv
    rows = records(root)
    replay = {entry['id']:entry for path in root.glob('*.replay')
              for entry in json.loads(path.read_text())}
    # Interleave strata by accepted family number for the calibration split.
    strata = [[r for r in rows if r['seed']%8==i] for i in range(8)]
    if any(len(s)!=49 for s in strata):
        raise ValueError('placement quota')
    rows = [r for j in range(7) for s in strata for r in s[j*7:j*7+7]]
    x,cold,fine = [np.array([r[key]+[r['area']] for r in rows])
                   for key in ('trial','cold','fine')]
    fronts = [frontier(x),oracle(cold),oracle(fine)]
    replay_values = np.array([replay[r['id']]['obj']+[r['area']] for r in rows])
    replay_front = frontier(replay_values)
    if replay_front!=fronts[2]:
        raise ArithmeticError('fine incremental rank mismatch')
    if fronts[0]!=fronts[1]:
        raise ArithmeticError('frontier mismatch')
    edits = [r for r in rows if r['index']]
    def times(key):
        a = np.array([r[key] for r in edits])
        return [float(a.sum()),float(np.median(a)),float(np.quantile(a,.95))]
    summary = dict(boards=len(rows),versions=list(set(r['drc']['kicad'] for r in rows)),
        fine_check=fine_report(root),
        port_error=max(r['max_error'] for r in rows),
        max_error=np.max(abs(x/cold-1),axis=0).tolist(),
        vs_fine=np.quantile(abs(x/fine-1),[.5,.95,1],axis=0).tolist(),
        direct=direction(x,cold),refined=direction(x,fine),
        fronts=list(map(len,fronts)),overlap=len(fronts[0]&fronts[2]),
        protected=protected(x,fine),
        timings={k:times(k) for k in ('mesh_s','seconds','cold_s','fine_s')},
        anchor_s=sum(r['build_s'] for r in rows),
        retained=float(np.median([r['retained']/r['faces'] for r in edits])),
        reused=float(np.median([r['reused']/(r['reused']+r['inserted']) for r in edits])))
    keys = ['id','sha256','seed','index','area','widths','sites','mesh_s','seconds','cold_s',
            'fine_s','build_s','faces','retained','reused','removed','inserted','max_error']
    selected = candidates(x[112:],np.array(summary['protected']['margins']))
    with (root/'buck-m8b3.csv').open('w',newline='') as out:
        for i,row in enumerate(rows):
            record = {k:row[k] for k in keys}
            q = replay[row['id']]
            record['fine_update_s'] = q['seconds']
            record['fine_build_s'] = q['startup']
            record['fine_update_error'] = max(abs(np.array(q['obj'])/row['fine']-1))
            record['set'] = 'calibration' if i<112 else 'holdout'
            record['promote'] = int(i<112 or i-112 in selected)
            for field in ('sites','widths'):
                record[field] = json.dumps(record[field],separators=(',',':'))
            for j,key in enumerate(('trial','cold','fine')):
                record.update({key+'_'+k:v for k,v in zip(('R_ohm','L_H','pickup_V'),row[key])})
                record[key+'_front'] = int(i in fronts[j])
            record['fine_update_front'] = int(i in replay_front)
            if not i:
                writer = csv.DictWriter(out,list(record),lineterminator='\n')
                writer.writeheader()
            writer.writerow(record)
    (root/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    return summary


def verify_fine(root):
    """Rebuild each fine anchor. Replay edits in reverse order against independent LU."""
    import json
    rows = records(root)
    for start in range(0,len(rows),7):
        group = rows[start:start+7]
        path = root/str(group[0]['seed'])
        out = path.with_suffix('.replay')
        if out.exists():
            continue
        entries = []
        for row in [group[0],*group[:0:-1]]:
            m = load_mesh(root/(row['id']+'.kicad_pcb'),.9)
            if not row['index']:
                t = perf_counter()
                a = Anchor(m,PORTS)
                build = perf_counter()-t
            z,stats = a.trial(m)
            obj = objectives(z)
            np.testing.assert_allclose(obj,row['fine'],rtol=1e-8,atol=1e-12)
            entries.append(dict(id=row['id'],sha256=row['sha256'],obj=obj.tolist(),
                                startup=build if not row['index'] else 0.,**stats))
        out.write_text(json.dumps(entries))
        print(path.name,flush=True)


def fine_report(root):
    rows = records(root)
    data = {entry['id']:entry for path in root.glob('*.replay')
            for entry in json.loads(path.read_text())}
    results = []
    for r in rows:
        q = data[r['id']]
        if r['sha256']!=q['sha256']:
            raise ValueError('invalid fine replay')
        results.append(q)
    x = np.array([q['obj']+[r['area']] for q,r in zip(results,rows)])
    truth = np.array([r['fine']+[r['area']] for r in rows])
    if frontier(x)!=oracle(truth):
        raise ArithmeticError('fine frontier changed')
    times = np.array([q['seconds'] for q,r in zip(results,rows) if r['index']])
    return dict(front=len(frontier(x)),max_error=abs(x/truth-1).max(axis=0).tolist(),
                direction=direction(x,truth),median=float(np.median(times)),total=float(sum(times)),
                setup=sum(q['startup'] for q in results))


def serial(root):
    """Time a disjoint family per stratum, holding each parsed mesh fixed across solvers."""
    rows = records(root)
    chosen = [next(r for r in reversed(rows) if r['seed']%8==s and not r['index']) for s in range(8)]
    jobs = []
    for row in chosen:
        group = [r for r in rows if r['seed']==row['seed']]
        for j,r in enumerate(group):
            t = perf_counter()
            m = load_mesh(root/(r['id']+'.kicad_pcb'))
            prep = perf_counter()-t
            if not j:
                t = perf_counter()
                a = Anchor(m,PORTS)
                setup = perf_counter()-t
                continue
            trials = []
            for rep in range(3):
                if (rep+j)%2:
                    z,stats = a.trial(m)
                t = perf_counter()
                reference = direct(m,PORTS)
                fresh = perf_counter()-t
                if not (rep+j)%2:
                    z,stats = a.trial(m)
                np.testing.assert_allclose(z,reference,rtol=1e-7,atol=1e-10)
                trials.append([stats['seconds'],fresh])
            jobs.append(dict(id=r['id'],mesh=prep,setup=setup if j==1 else 0.,trials=trials))
        print('serial',row['seed'],flush=True)
    (root/'serial.txt').write_text(json.dumps(jobs))


def routes(root):
    """Replay the earlier seven one- and two-port fixtures, including plated returns."""
    from edge8 import route,variant,CASES,mesh_route,F
    from loss8 import resistance
    checks = {}
    for k in CASES:
        m,d = mesh_route(route(k),.7)
        edited,ports = mesh_route(variant(k),.7)
        if d!=ports:
            raise ValueError('port order changed')
        a = Anchor(m,d,F)
        z,stats = a.trial(edited)
        t = perf_counter()
        ref = direct(edited,d,F)
        stats['fresh'] = perf_counter()-t
        np.testing.assert_allclose(z,ref,rtol=1e-8,atol=1e-10)
        def loaded(x):
            v = x[:,0,0]
            if len(d)==2:
                i = x[:,1,0]/(50+x[:,1,1])
                v = np.stack([v-x[:,0,1]*i,50*i])
            return resistance(np.atleast_2d(v))
        for name,X in [('base',a.ports),('edit',z)]:
            expected = json.loads((root.parent/'.edge8'/k/(name+'.json')).read_text())[0]
            np.testing.assert_allclose(loaded(X),expected['R'],rtol=1e-8,atol=1e-12)
        stats['max_ohm'] = float(abs(z-ref).max())
        checks[k] = stats
    (root/'routes.json').write_text(json.dumps(checks,indent=2))


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    actions = {fn.__name__:fn for fn in (study,refine,verify_fine,report,serial,routes)}
    parser.add_argument('action',choices=actions)
    parser.add_argument('root',type=Path)
    args = parser.parse_args()
    actions[args.action](args.root)
