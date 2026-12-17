# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Learn common tolerance challenges from pilot boards, withhold the audit draws."""
from pathlib import Path
from dataclasses import asdict
import sys
import json
from sample11 import samples,PART,FAB,Draw,LANDS,latin,Process,Corner
from adaptfab11 import geometry,Coupled,local_mesh,run_points,jobs,write,digest
from replay11 import read
from optimize11 import DIRECTIONS
from explore11 import Explorer

PILOTS = ('p00-0','i00-001-1')
AXES = ('loss_W','ripple_V','max_C','headroom_A','phase_deg','gain_dB')


def parameters(c):
    return {k:getattr(c.corner,k) for k in PART if hasattr(c.corner,k)}|dict(
        clock=c.clock,switch=c.switch,esr=c.esr,R4=c.series,C10=c.shunt,**dict(zip(LANDS,c.caps)))


def device(r,label):
    x = dict(r)
    caps = tuple(x.pop(k) for k in LANDS)
    values = [x.pop(k) for k in ('clock','switch','esr','R4','C10')]
    return Draw(label,Corner(nominal_uH=5.6,**x),*values,caps)


def active(d,axis):
    keys = set(PART)-(set(LANDS)-set(d.bank))
    if d.integrated:
        keys -= {'qrr','iq','qg','rds'}
    else:
        keys.remove('switch')
    if d.integrated or axis not in ('gain_dB','phase_deg'):
        keys -= {'R4','C10'}
    return keys


def score(points):
    result = {}
    for axis in AXES:
        sign = 1 if DIRECTIONS[axis]=='min' else -1
        vals = []
        for r in points:
            if axis in r:
                vals.append(r[axis])
            else:
                vals.extend(net[axis] for net in r['loops'].values() if net[axis] is not None)
        if vals:
            result[axis] = max(sign*x for x in vals)
    return result


def observations(by_board):
    return {name+'/'+k:x for name,points in by_board.items() for k,x in score(points).items()}


class Stage:
    """One extraction per process. Mesh marking uses the shared seed cards only."""
    def __init__(self,j,p,seeds):
        domain,a = geometry(j,p)
        self.solver = Coupled(domain,domain.thermal(),j[-1],a)
        _,states,fields = run_points(self.solver,seeds)
        self.solver.thermal = local_mesh(self.solver.thermal,fields,.6,.9)
        self.initial = states

    def solve(self,c):
        rows,_,_ = run_points(self.solver,[c],self.initial)
        return rows['points']


def plan(archive,boards,*,seed=1143,stages=2,steps=6,holdout=2,pilots=PILOTS):
    # Use the same measured component set when comparing different builds.
    if stages<1 or steps<1 or holdout<0:
        raise ValueError('invalid search budget')
    if [boards[k][-1].stage for k in pilots]!=['discrete','integrated']:
        raise ValueError('select one pilot of each architecture')
    processes,base = samples()
    fab = Explorer(FAB,seed)
    for i,p in enumerate(processes):
        data = {}
        for name in pilots:
            row = read(archive/f'{name}.{i}.scan')
            if (row['sha']!=boards[name][1] or row['process']!=asdict(p) or row['index']!=i or
                    row['choice']!=asdict(boards[name][-1]) or row['pitch']!=.6 or row['fraction']!=.9 or
                    row['cards']!=json.loads(json.dumps([asdict(c) for c in base]))):
                raise ValueError('stale seed')
            data[name] = row['adaptive']['points']
        fab.observe(asdict(p),observations(data))
    result = []
    for stage in range(stages):
        axis = (pilots[1]+'/max_C',pilots[0]+'/ripple_V')[stage%2]
        r,why = fab.propose(axis,coverage=stage%4==3)
        p = Process(**r)
        print('process',stage,p,flush=True)
        models = {k:Stage(boards[k],p,base) for k in pilots}
        parts = Explorer(PART,seed+stage+1)
        cards,history = list(base),[]
        seed_data = {k:[] for k in pilots}
        for c in base:
            raw = {k:m.solve(c) for k,m in models.items()}
            parts.observe(parameters(c),observations(raw))
            for k,v in raw.items():
                seed_data[k].extend(v)
        fab.observe(r,observations(seed_data))
        for step in range(steps):
            key = AXES[step%len(AXES)]
            pilot = pilots[0] if key in ('phase_deg','gain_dB','headroom_A') else pilots[(stage+step)%2]
            v,record = parts.propose(pilot+'/'+key,coverage=(step+1)%7==0,
                                     active=active(boards[pilot][-1],key))
            c = device(v,f'adapt{step}')
            values = observations({k:m.solve(c) for k,m in models.items()})
            parts.observe(v,values)
            cards.append(c)
            history.append(dict(record,observed=values[record['axis']]))
        # Never use these results to tune the proposals.
        if holdout:
            cards.extend(device(v,f'blind{i}') for i,v in enumerate(latin(PART,holdout,seed+1000+stage)))
        result.append(dict(process=r,reason=why,history=history,devices=[dict(label=c.label,x=parameters(c)) for c in cards]))
    return dict(seed=seed,pilots={k:boards[k][1] for k in pilots},stages=result,release=False)


def decode(stage):
    return Process(**stage['process']),[device(v['x'],v['label']) for v in stage['devices']]


if __name__=='__main__':
    out,archive,discrete,integrated = map(Path,sys.argv[1:5])
    out.mkdir(exist_ok=True)
    boards = {j[0].stem:j for j in jobs(discrete,integrated)}
    write(out/'plan.json',plan(archive,boards))
