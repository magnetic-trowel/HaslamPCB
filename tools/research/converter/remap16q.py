# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Re-rank the eligible archive on every physical host, including isolated losers."""
import sys
from pathlib import Path
from itertools import combinations
from time import perf_counter
import numpy as np
from scipy.stats import qmc
from joint16 import read,save,require,vector
from audit14b import brute
from benchmark16o import collect,curve
from study16d import timed
from study16q import manifest,holdout
from host16p import envelope
from boundary16q import fit,load_system,replay
from noise16i import AXES
from pareto10 import prune

FIELDS = (*AXES,'victim_V')


def objective(v,x):
    # Conservative sum of maxima, since auxiliary loss is an envelope.
    loss,ripple,_,headroom,noise,phase = v
    return [loss+max(x['added_W']),ripple,max(x['peak_C']),headroom,noise,phase,x['victim_V']]


def control_fit(env,site,h):
    """Independent exhaustive angle check for the symmetric test interfaces."""
    import shapely as sh
    from shapely.affinity import affine_transform
    src = np.array([env['ports'][p].coords[0] for p in sorted(env['ports'])])
    dst = np.array([[x+dx,y] for x,y in (site['anchors'][p] for p in ('J1','J2'))
                    for dx in (-1.7,1.7)])
    # Opposite pad pairs have equal and opposite residuals around the mean.
    # Hence this translation exactly minimizes the largest of their lengths.
    require(np.allclose(src+src[::-1],src.mean(0)*2),'asymmetric fixture')
    a = np.arange(16)*np.pi/8
    c,s = np.cos(a),np.sin(a)
    A = np.array([[c,-s],[s,c]]).transpose(2,0,1)
    offsets = dst[None,:,:]-np.einsum('ijk,lk->ilj',A,src)
    centers = offsets.mean(1)
    radii = np.linalg.norm(offsets-centers[:,None,:],axis=2).max(1)
    for i in np.where(radii<=h['tolerance_mm']+1e-9)[0]:
        g = affine_transform(env['occupied'],[*A[i].ravel(),*centers[i]])
        poly = sh.Polygon(h['free_mm'])
        if (poly.covers(g) and g.distance(poly.boundary)>=h['clearance_mm']
                and g.distance(sh.LineString(h['sensitive_mm']))>=h['clearance_mm']):
            return True
    return False


def remap(d,job):
    run = collect(d,job)
    j = read(d/'joint.json')
    ledger = read(d/'ledger.json')
    poses = {}
    reduced_s = direct_s = setup_s = guard_s = 0.
    results = []
    error = np.zeros(5)
    count = 0
    for x in sorted(run['rows'],key=lambda x:x['t']):
        if not x['eligible']:
            continue
        key,layout = x['key'],x['layout']
        rec = j['records'][key]
        start = perf_counter()
        if layout not in poses:
            route = read(d/(layout+'.route'))
            require(route['copper']==ledger[layout]['copper'],'invalid route')
            env = envelope(d/(key+'.kicad_pcb'),route,rec['model'])
            placements = []
            for idx,host in enumerate(job['hosts']):
                choice = fit(env,job['sites'][host['site']],host)
                check = perf_counter()
                require(bool(choice)==control_fit(env,job['sites'][host['site']],host),'fit disagreement')
                guard_s += perf_counter()-check
                if choice:
                    placements.append((idx,host,choice))
            poses[layout] = placements
        placements = poses[layout]
        if not placements:
            setup_s += perf_counter()-start
            continue
        ref = read(d/(key+'.reference'))
        rows = read(d/(key+'.cold'))['rows']
        system = load_system(d,layout,key,ref)
        setup_s += perf_counter()-start
        pair = {}
        for direct in [bool(count%2),not bool(count%2)]:
            start = perf_counter()
            pair[direct] = replay(system,rows,placements,direct=direct)
            elapsed = perf_counter()-start
            if direct:
                direct_s += elapsed
            else:
                reduced_s += elapsed
        count += 1
        for idx,_,(_,_,pose) in placements:
            a,b = pair[False][idx],pair[True][idx]
            delta = [np.max(np.abs(np.array(a[k])-b[k])) for k in
                     ['peak_C','added_W','mutual_ohm','victim_V','nine_V']]
            error = np.maximum(error,delta)
            require(max(delta)<1.e-6,'boundary mismatch')
            results.append(dict(key=key,host=idx,angle=pose['angle_deg'],offset=pose['offset_mm'],
                t=x['t'],elapsed=setup_s+reduced_s-guard_s,
                control=objective(x['v'],b),reduced=objective(x['v'],a),
                online=objective(vector(rec['metrics'],AXES),a) if x['online'] else None,
                published=x['published']))
    run.update(geometry_checks=len(poses)*len(job['hosts']),setup_s=setup_s-guard_s,reduced_s=reduced_s,direct_s=direct_s,
               placements=results,error=error.tolist())
    return run


def hypervolume(points,arms):
    pooled = np.array([x['control'] for group in arms.values() for x in group])
    if not len(pooled):
        return {a:None for a in arms}
    def convert(v):
        v = np.array(v,float)
        v[...,4] = np.log(v[...,4])
        return v
    vals = convert(pooled)
    span = np.ptp(vals,axis=0)
    targets = points*np.where(span,span,1.)+vals.min(axis=0)
    def covered(m):
        return int(np.isfinite(curve(m,np.zeros(len(m)),targets,1.)).sum())
    union = covered(vals)
    require(union,'empty coverage target')
    return {a:covered([convert(x['control']) for x in group])/union for a,group in arms.items()}


def score(group,host):
    exact = {x['key']:x['control'] for x in group}
    reduced = {x['key']:x['reduced'] for x in group}
    online = {x['key']:x['online'] for x in group if x['online'] is not None}
    front = set(brute(exact,len(FIELDS)))
    result = dict(host=host,n=len(group),front=sorted(front),
                  isolated_hits=len(front & {x['key'] for x in group if x['published']}))
    for key,values in [('online',online),('reduced',reduced)]:
        predicted = set(prune(values))
        correct = np.zeros(len(FIELDS),int)
        pairs = correct.copy()
        for a,b in combinations(values,2):
            d = np.subtract(exact[a],exact[b])
            v = np.subtract(values[a],values[b])
            # Identical geometries have exact ties on several axes.
            mask = np.abs(d)>1e-12*np.maximum(1.,np.maximum(np.abs(exact[a]),np.abs(exact[b])))
            correct += (d*v>0)&mask
            pairs += mask
        result[key] = dict(hits=len(predicted & front),size=len(predicted),
                           correct=correct.tolist(),pairs=pairs.tolist())
    return result


def compare(root):
    jobs = manifest()
    require(read(root/'manifest.json')==jobs,'manifest mismatch')
    for j in jobs.values():
        j['hosts'] = j['hosts']+holdout(j)
        require(len(j['hosts'])==80,'unexpected fixture count')
    save(root/'host-manifest.json',jobs)
    runs = {}
    for name,job in jobs.items():
        d = root/name
        file = d/'placements.json'
        run,profile = timed(lambda:remap(d,job))
        run['verification'] = profile
        save(file,run)
        runs[name] = run
        print(name,len(run['placements']),round(run['direct_s'],2),flush=True)
    points = 1.1*qmc.Sobol(len(FIELDS),seed=678195,scramble=True).random_base2(15)
    for tag in sorted({k.rsplit('-',1)[0] for k in jobs}):
        pair = {r['arm']:r for k,r in runs.items() if k.startswith(tag+'-')}
        for run in pair.values():
            run['hosts'] = []
        common = min(r['setup_s']+r['reduced_s'] for r in pair.values())
        for i in range(len(jobs[tag+'-modules']['hosts'])):
            block = {a:[x for x in r['placements'] if x['host']==i] for a,r in pair.items()}
            hv = hypervolume(points,block)
            for a,x in block.items():
                pooled = [v for m in block.values() for v in m]
                early = [v for v in x if v['elapsed']<=common]
                matched = hypervolume(points,{'pooled':pooled,'early':early})['early']
                pair[a]['hosts'].append(dict(score(x,i),coverage=hv[a],common_s=common,
                                            matched=matched,matched_count=len(early)))
    save(root/'matched.json',dict(fields=FIELDS,runs=runs))


if __name__=='__main__':
    compare(Path(sys.argv[1]))
