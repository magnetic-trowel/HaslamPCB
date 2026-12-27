# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M7 control on the union of every trial, independent of search order."""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import numpy as np
from geometry7 import POP,PORT_KEY,digest
from control7 import solve
from rules6 import Limits,aggregate,corner
from adaptive65 import decide
from optimize6 import frontier
from search7 import METHODS,score
from sweep6 import LINES


def read(root,key,suffix):
    return json.loads((root/(key+'.'+suffix)).read_text())


def additional(task):
    root,key,kind = task
    e = read(root,key,'record')['evidence']
    mode = 'monolithic' if kind=='fine' else kind
    a = solve(root/(key+'.kicad_pcb'),e,mode.removeprefix('refined-'),True,
              span=.65 if kind=='fine' or kind.startswith('refined-') else .9)
    (root/(key+'.'+kind)).write_text(json.dumps(a,allow_nan=False))
    return key,kind,a['seconds']


def check_binding(root,key,e,a,mode,span,full):
    if (digest(root/(key+'.kicad_pcb'))!=e['digest'] or a['digest']!=e['digest']
            or a['mode']!=mode or a['span']!=span or a['full']!=full or
            tuple(tuple(tuple(p) for p in g) for g in e['ports'])!=PORT_KEY
            or [r['vin'] for r in a['rows']]!=list(LINES)):
        raise ValueError("incorrect geometry, mode or port binding")
    if full and any(x['modes']<=y['modes'] for x,y in zip(a['rows'],a['estimates'],strict=True)):
        raise ValueError("missing full control")


def independent(row,vias):
    """Rebuild the feasible-case control from period measurements."""
    values = []
    for r in row['rows']:
        m = r['metrics']
        v = r['vin']
        t = max(r['temperature_C'].values())
        margins = [124.9-t,17.98-m[3],.01495-m[4],2.395-m[6]]
        for i,c in enumerate(r['capacitors']):
            output = i>=4
            rms = m[7+i]
            margins.append((.5 if output else (.8 if i==0 else 1.2))-.005-rms)
            R = np.abs(r['R_ohm'][2+i])
            dc = (R[0]+(0 if output else .045))*(5+m[0])/v+R[-1]*5/3.32
            margins.append((10-3.32 if output else 25-v)-.02-dc-2e-6*(rms+.005)/c['C'])
        if (min(margins)<0 or not np.isfinite(margins).all() or abs(r['balance_W'])>=1e-4
                or abs(r['thermal_W'])>=1e-8 or r['residual_K']>=.002):
            raise ArithmeticError("outside feasible qualification domain")
        values.append([m[2]+sum(m[-8:]),t,m[1]/.05])
    result = [*np.max(values,axis=0),17+vias]
    np.testing.assert_allclose(row['objectives'],result,rtol=1e-12)
    if row['status']!='feasible':
        raise ArithmeticError("status mismatch")
    return result


def oracle(values):
    a = np.array(list(values.values()))
    gap = a[:,None,:]-a[None,:,:]
    lost = np.any(np.all(gap>=0,axis=2)&np.any(gap>0,axis=2),axis=1)
    return sorted(k for k,drop in zip(values,lost) if not drop)


def errors(a,b):
    return (max(max(abs(np.array(x['metrics'])/y['metrics']-1)) for x,y in zip(a,b,strict=True)),
            max(abs(x['temperature_C'][k]-v) for x,y in zip(a,b) for k,v in y['temperature_C'].items()))


def equivalent(deltas):
    # Independent closures may differ by the sum of their 0.002 K
    # tolerances. Keep the relative electrical check dimensionless.
    relative,kelvin = np.max(deltas,axis=0)
    return relative<=1e-5 and kelvin<=.004


def audit(root,manifest,fine=False):
    keys = manifest['ids']
    methods = manifest['methods']
    if (len(keys)!=len(set(keys)) or set(keys)!=set().union(*methods.values()) or
            len({len(methods[k]) for k in METHODS})!=1):
        raise ValueError("incomplete comparison")
    raw,control,checked,boxes = {},{},{},{}
    times,err,mesh,composition,estimates = [],[],[],[],{}
    for k in keys:
        rec = read(root,k,'record')
        e = rec['evidence']
        a = rec['screen']
        b = read(root,k,'full')
        check_binding(root,k,e,a,'composed',.9,False)
        check_binding(root,k,e,b,'monolithic',.9,True)
        raw[k] = a
        control[k] = b
        independent(b,e['vias'])
        err.append(errors(a['rows'],b['rows']))
        composition.append(errors(a['rows'],b['estimates']))
        paired = b
        endpoints = [a['objectives'],b['objectives']]
        if fine:
            c = read(root,k,'fine')
            check_binding(root,k,e,c,'monolithic',.65,True)
            mesh.append(errors(b['rows'],c['rows']))
            err.append(errors(c['estimates'],c['rows']))
            endpoints.append(independent(c,e['vias']))
            s = aggregate([corner(r,POP,Limits()) for r in c['estimates']],POP)
            s['objectives'][-1] += e['vias']
            endpoints.append(s['objectives'])
            estimates[k] = s
            paired = c
            checked[k] = c
        else:
            checked[k] = b
        times.extend((s['seconds'],f['seconds']) for s,f in zip(paired['estimates'],paired['rows']))
        boxes[k] = dict(status='feasible',lo=np.min(endpoints,axis=0).tolist(),
                        hi=np.max(endpoints,axis=0).tolist())
    exact = oracle({k:v['objectives'] for k,v in checked.items()})
    intervals = decide(boxes)
    print('screen',frontier(raw),'direct',frontier(control),'target',exact)
    print('review',intervals['review'],'interior',intervals['interior'])
    print('max tier relative and K',np.max(err,axis=0),'composition',np.max(composition,axis=0))
    if fine:
        print('mesh relative and K',np.max(mesh,axis=0))
        print('fine screen',frontier(estimates))
        from rank7 import rank
        result = rank(root)
        if (result['fronts']['fine']!=exact or result['review']!=intervals['review']
                or result['interior']!=intervals['interior']):
            raise ArithmeticError("ranking replay mismatch")
    print('median corner seconds',np.median(times,axis=0))
    for method,ids in methods.items():
        print(method,len(ids),'best',min((score(checked[k]),k) for k in ids))
    if (frontier(checked)!=exact or not set(intervals['interior'])<=set(exact)<=set(intervals['review'])
            or np.max(err,axis=0)[0]>=.01 or np.max(err,axis=0)[1]>=.02
            or not equivalent(composition)):
        raise ArithmeticError("qualification discrepancy")
    return sorted(set(exact)|set(frontier(control))|set(intervals['review']))


def hosts(root,keys,fine=False):
    delta,isolated,loaded = [],[],[]
    for k in keys:
        ref = read(root,k,'fine' if fine else 'full')
        e = read(root,k,'record')['evidence']
        for mode in ('composed','isolated'):
            row = read(root,k,('refined-' if fine else '')+mode)
            check_binding(root,k,e,row,mode,.65 if fine else .9,True)
            if mode=='composed':
                delta.append(errors(row['rows'],ref['rows']))
                loaded.append(max(r['metrics'][1] for r in row['rows']))
            else:
                isolated.append(max(r['metrics'][1] for r in row['rows']))
    print('full composition relative and K',np.max(delta,axis=0),
          'isolated max V',max(isolated),'loaded V',min(loaded),max(loaded))
    if max(isolated)>1e-9 or min(loaded)<=0 or not equivalent(delta):
        raise ArithmeticError("host mismatch")


def serial(root):
    """Warm kernels and repeat the seed, top-only and four-via controls."""
    times = []
    solve(root/'g000.kicad_pcb',read(root,'g000','record')['evidence'],lines=(13.,))
    for k in ('g000','g019','g021'):
        e = read(root,k,'record')['evidence']
        row = solve(root/(k+'.kicad_pcb'),e,'monolithic',True,span=.65)
        delta = errors(row['rows'],read(root,k,'fine')['rows'])
        if not equivalent([delta]):
            raise ArithmeticError("serial replay discrepancy")
        print(k,'setup',row['setup'],'repeat',delta,flush=True)
        times.extend((s['seconds'],f['seconds']) for s,f in zip(row['estimates'],row['rows']))
    print('paired medians',np.median(times,axis=0))


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--run',choices=['fine','host'])
    parser.add_argument('--fine',action='store_true')
    parser.add_argument('--hosts',action='store_true')
    parser.add_argument('--serial',action='store_true')
    args = parser.parse_args()
    root = args.root
    if args.serial:
        serial(root)
        raise SystemExit(0)
    manifest = json.loads((root/'search.json').read_text())
    if args.run:
        modes = ['fine'] if args.run=='fine' else ['composed','isolated']
        if args.fine and args.run=='host':
            modes = ['refined-'+m for m in modes]
        selected = manifest['ids'] if args.run=='fine' else audit(root,manifest,args.fine)
        start = perf_counter()
        with ProcessPoolExecutor(args.workers) as pool:
            for r in pool.map(additional,[(root,k,m) for k in selected for m in modes]):
                print(r,flush=True)
        print('wall',perf_counter()-start)
    selected = audit(root,manifest,args.fine or args.run=='fine')
    if args.hosts or args.run=='host':
        hosts(root,selected,args.fine)
