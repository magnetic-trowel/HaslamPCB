# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare fresh populations, including independent saved-board DRC and withheld nominal builds."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
import sys

if __name__ in ('__main__','__mp_main__') and sys.argv[1:2]==['--complete']:
    sys.path.insert(0,str(Path(sys.argv[2]).resolve()))

from audit12c import fronts
from auditstress11 import reference,signs
from catalog9b import Choice,build
from design12 import METRICS,select
from fresh12 import options,scenarios,inspect
from run12 import read,write,check,same_geometry,version
from verify12 import verify


def holdout(task):
    folder,n = task
    data = read(folder/(n+'.json'))
    if 'direct' not in data:
        result = verify(task)[1]
        write(folder/(n+'.holdout'),dict(sha=data['sha'],result=result))


def complete(folder):
    m = read(folder/'manifest.json')
    if version()!=m['solver']:
        raise ValueError('different implementation')
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(holdout,[(folder,n) for n in read(folder/'run.json')['names']]))


def pair(task):
    old,new,n = task
    rows = []
    for folder in (old,new):
        manifest = read(folder/'manifest.json')
        for suffix in ('.json','.routes','.kicad_pcb'):
            check(folder,manifest,n+suffix)
        rows.append(read(folder/(n+'.json')))
    a,b = rows
    for field in ('seed','parent','edit','width','half','choice','stack','warnings','errors'):
        if a.get(field)!=b.get(field):
            raise ValueError((n,field))
    if read(old/(n+'.routes'))!=read(new/(n+'.routes')):
        raise ValueError('different routes '+n)
    path = new/(n+'.kicad_pcb')
    same_geometry(old/path.name,path)
    d = Choice(**b['choice'])
    if inspect(path,build(d),b['stack'])!=b['warnings']:
        raise ValueError('saved DRC mismatch '+n)
    for folder,row in zip((old,new),rows):
        if 'direct' not in row:
            withheld = read(folder/(n+'.holdout'))
            if withheld['sha']!=row['sha']:
                raise ValueError('wrong holdout')
            row['direct'] = withheld['result']
    return n,rows


def picks(group):
    eligible = {k:(None,r['metrics'],None) for k,r in group.items() if not r['reasons']}
    return {p or 'balanced':select(eligible,p)[0] for p in (None,'efficiency','ripple','temperature')}


def audit(old,new,out):
    control,trial = (read(p/'run.json') for p in (old,new))
    if any(control[k]!=trial[k] for k in ('names','seed','workers','scenarios')):
        raise ValueError('different experiment')
    names = trial['names']
    if not all(names) or len(set(names))!=len(names):
        raise ValueError('incomplete population')
    groups = [{},{}]
    errors = dict.fromkeys(METRICS,0.)
    changes = {a:[] for a in METRICS}
    moves = {a:[] for a in METRICS}
    cases = scenarios()
    conditions = {(i,c.label,v) for i,(_,cards) in enumerate(cases) for c in cards for v in (11,13,15)}
    with ProcessPoolExecutor(3) as executor:
        for n,rows in executor.map(pair,[(old,new,n) for n in names]):
            for d in options(Choice(**rows[0]['choice'])):
                key = n+'/'+d.key
                points = []
                for group,r in zip(groups,rows):
                    group[key],values = reference(r['direct']['rows'],d)
                    if values.keys()!=conditions or group[key]['metrics']!=r['direct']['results'][d.key]['metrics']:
                        raise ValueError('incorrect coverage or aggregation '+key)
                    points.append(values)
                if groups[0][key]['reasons']!=groups[1][key]['reasons']:
                    raise ValueError('eligibility changed '+key)
                for axis in METRICS:
                    for marker in conditions:
                        x,y = (v[marker].get(axis) for v in points)
                        if (x is None)!=(y is None):
                            raise ValueError('missing measurement')
                        if x is None:
                            continue
                        errors[axis] = max(errors[axis],abs(x-y))
                        i,_,vin = marker
                        ref = i,cases[i][1][0].label,vin
                        if marker!=ref and all(v[ref].get(axis) is not None for v in points):
                            changes[axis].append(tuple(v[marker][axis]-v[ref][axis] for v in points))
                    if 'parent' in rows[0]:
                        parent = rows[0]['parent']+'/'+d.key
                        if all(groups[0][k]['metrics'].get(axis) is not None for k in (key,parent)):
                            moves[axis].append(tuple(g[key]['metrics'][axis]-g[parent]['metrics'][axis] for g in groups))
    ordering = {}
    for axis in METRICS:
        ids = [k for k,r in groups[0].items() if r['metrics'].get(axis) is not None]
        ordering[axis] = signs([tuple(g[i]['metrics'][axis]-g[j]['metrics'][axis] for g in groups)
                                for i,j in combinations(ids,2)])
    expected,actual = map(fronts,groups)
    def diff(front,subset):
        return dict(size=len(front),missed=sorted(front-set(subset)),extra=sorted(set(subset)-front))
    # Distinct IDs can describe the same board after a pour edit.
    representatives = {}
    ids = {}
    for n in names:
        data = read(new/(n+'.json'))
        identity = (new/(n+'.routes')).read_bytes(),data['half'],data['stack']
        ids[n] = representatives.setdefault(identity,n)
    def physical(front):
        return {ids[k.split('/')[0]]+'/'+k.split('/')[1] for k in front}
    distinct = {}
    for axis in METRICS:
        keys = sorted(physical(k for k,r in groups[0].items() if r['metrics'].get(axis) is not None))
        distinct[axis] = signs([tuple(g[i]['metrics'][axis]-g[j]['metrics'][axis] for g in groups)
                               for i,j in combinations(keys,2)])
    def report(path,group):
        selected = set(read(path/'selection.json')['verified'])
        live = read(path/'audit.json')['fronts']
        return dict(profile=read(path/'profile.json'),verified=len(selected),
                    picks=picks({k:v for k,v in group.items() if k.split('/')[0] in selected}),
                    primary={k:diff(expected[k],v) for k,v in live.items()},
                    own={k:diff(fronts(group)[k],v) for k,v in live.items()},
                    physical={k:diff(physical(expected[k]),physical(v)) for k,v in live.items()})
    result = dict(baseline='cecc0944ac52396e86786b19295ae2cd115aaa30',
                  layouts=len(names),designs=len(groups[0]),conditions=len(groups[0])*len(conditions),
                  identical_routes_and_geometry=len(names),saved_drc=len(names),
                  max_error=errors,ordering=ordering,distinct_ordering=distinct,card_changes={k:signs(v) for k,v in changes.items()},
                  mutations={k:signs(v) for k,v in moves.items()},
                  aliases={n:v for n,v in ids.items() if n!=v},
                  physical={k:diff(physical(f),physical(actual[k])) for k,f in expected.items()},
                  exhaustive={k:diff(f,actual[k]) for k,f in expected.items()},
                  picks=picks(groups[0]),M12d=report(old,groups[0]),M12e=report(new,groups[1]))
    write(out,result)


if __name__=='__main__':
    if sys.argv[1]=='--complete':
        complete(Path(sys.argv[3]))
    else:
        audit(*map(Path,sys.argv[1:]))
