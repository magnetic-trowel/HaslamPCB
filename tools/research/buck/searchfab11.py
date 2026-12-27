# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Manufacturing-aware parent selection and lazy worst-build evaluation."""
from pathlib import Path
from dataclasses import asdict
import sys
from time import perf_counter
from adaptive11 import dominated,fronts
from breed11 import parents,child,job,source
from catalog9b import records,build,Choice
from coupled11 import compare
from fab11 import Fabricated
from optimize11 import (VIEWS,BUILDS,CARDS,points,envelope,options,digest,jobs,read,write)


def evaluate_board(j,process,cards,method='fast',*,ambient=25.,h=40.,pitch=1.5):
    path,sha,stack,d = j
    if digest(path)!=sha:
        raise ValueError('board changed')
    start = perf_counter()
    domain = Fabricated(path,d,process)
    model = domain.thermal(pitch=pitch,h=h)
    setup = perf_counter()-start
    result = compare(domain,model,d,process,method,cards,ambient=ambient)
    if digest(path)!=sha:
        raise ValueError('board changed during evaluation')
    return dict(result,board=path.stem,sha=sha,setup=setup)


def search(boards,views,*,builds=BUILDS,cards=CARDS,order=None,method='fast',provider=None,
           initial=None,ambient=25.,h=40.,pitch=1.5):
    """An incumbent must already have passed every requested build and component case.

    Inject a provider to replay archived evidence. Supplied build ordering changes
    work, never the definition of the objective. Recompute for changed views.
    """
    order = list(range(len(builds))) if order is None else list(order)
    if (not order or sorted(order)!=list(range(len(builds))) or not views or
            method not in ('fast','direct') or not cards):
        raise ValueError('invalid search domain')
    archive = dict(initial or {})
    proofs,visited,hashes = {},{},{}
    seconds = 0.
    for j in boards:
        path,sha,_,d = j
        name = path.stem
        if name in visited or any(k.startswith(name+'/') for k in archive) or digest(path)!=sha:
            raise ValueError('duplicate or changed board')
        incumbents = fronts(archive,views)
        visited[name],hashes[name] = [],sha
        samples = []
        choices = options(d)
        prices = {q.key:records(build(q))['partial_USD'] for q in choices}
        for i in order:
            if provider is None:
                data = evaluate_board(j,builds[i],cards,method,ambient=ambient,h=h,pitch=pitch)
            else:
                data = provider(j,i)
                if data['index']!=i or data['sha']!=sha or data['board']!=name:
                    raise ValueError('changed evidence')
            seconds += data['setup']+data['common']+data[method]['seconds']
            visited[name].append(i)
            samples.extend((i,r) for r in points(data,d,method,cards))
            variants = []
            for q in choices:
                r = envelope(samples,q)
                variants.append(dict(key=q.key,choice=r['choice'],reasons=r['reasons'],
                                     robust=dict(metrics=r['metrics'],drivers=r['drivers']),
                                     partial_USD=prices[q.key],sha=sha))
            if i!=order[-1]:
                proof = dominated(variants,incumbents,views)
                if proof is not None:
                    proofs[name] = proof
                    break
        else:
            archive.update({name+'/'+r['key']:r for r in variants})
    return dict(fronts={k:sorted(v) for k,v in fronts(archive,views).items()},archive=archive,
                proof=proofs,visited=visited,seconds=seconds,hashes=hashes,views=views,method=method,
                builds=[asdict(p) for p in builds],cards=[asdict(c) for c in cards],release=False)


def evolve(out,discrete,integrated,views,*,generations=1,counts=None,builds=BUILDS,cards=CARDS,
           order=None,method='fast',ambient=25.,h=40.,pitch=1.5):
    """Rebuild selected offspring after each parent choice. No control files needed."""
    if generations<0:
        raise ValueError('invalid generation count')
    out.mkdir(exist_ok=True)
    if any(out.iterdir()):
        raise ValueError('use a fresh output directory')
    pool = list(jobs(discrete,integrated))
    archive = {}
    selected = []
    for g in range(generations+1):
        stage = search(pool,views,builds=builds,cards=cards,order=order,method=method,
                       initial=archive,ambient=ambient,h=h,pitch=pitch)
        archive = stage['archive']
        stage.update(ambient_C=ambient,h=h,pitch_mm=pitch,parents=selected)
        write(out/f'stage{g}.json',stage)
        if g==generations:
            return stage
        selected = parents(archive,views,counts or dict(discrete=4,integrated=2),g)
        pool = []
        for i,k in enumerate(selected):
            base = source(out,discrete,integrated,k.split('/')[0])
            if base['sha']!=archive[k]['sha']:
                raise ValueError('parent changed')
            d = Choice(**archive[k]['choice'])
            c = child((out,f'g{g:02d}-{i}',k,base,d,950000+10000*g+100*i))
            if c.get('failed'):
                write(out/(c['id']+'.failed'),c)
            else:
                pool.append(job(out,c))
        if not pool:
            raise RuntimeError('no legal offspring')


def replay(out,boards,views,method):
    result = search(boards,views,order=(1,0,2),method=method,
                    provider=lambda j,i:read(out/f'{j[0].stem}.{i}.pair'))
    write(out/f'lazy.{method}',result)
    return result


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    if '--replay' in sys.argv:
        for method in ('fast','direct'):
            r = replay(out,jobs(discrete,integrated),VIEWS,method)
            print(method,len(r['proof']),sum(map(len,r['visited'].values())))
    else:
        evolve(out,discrete,integrated,VIEWS,order=(1,0,2))
