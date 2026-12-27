# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Exercise the common engine with fresh placement or existing routed seeds."""
from pathlib import Path
import json
import os
import sys
import numpy as np
from haslam.optimization import evolve
from portfolio19n import assess, search
from trial19f import copy_host, drc, load
from results19l import clear


def starts(src, dest, seed, rounds):
    """Solar adapter only. Keep base, free-angle alternatives and repeated group edits."""
    from trial19m import solve, prepare, write, DRIVE
    from haslam.stage.redistribute import descend
    from haslam.stage.boundary import Store
    from haslam.stage.orient import place
    raw = (src/'blank.pcb').read_text()
    b = load(src/'sun.kicad_pcb')
    key = int(np.random.default_rng(seed+[1871,5113,8689][seed%3]).integers(2**30))
    blank, initial = prepare(b,raw,key,5)
    dest.mkdir(parents=True,exist_ok=True)
    cache = dict(disk=Store(dest/'fields.db'))
    observations = []
    for oblique in (False,True):
        parent = None
        poses = initial
        for turn in range(rounds+1):
            name = f'seed-{seed}-{int(oblique)}-{turn}'
            folder = dest/name
            p = copy_host(src,folder)
            row = dict(key=name, oblique=oblique)
            observations.append(row)
            target = None
            if turn:
                if parent is None:
                    row['rejected'] = 'no routed seed'
                    continue
                poses,target = descend(parent['board'],parent['poses'],DRIVE,parent['detail'],
                                       turn-1,moves=None,scale=1./turn)
                row.update(moved=sum(poses[k]!=parent['poses'][k] for k in poses),target=target)
            layout = place(raw,poses) if turn else blank
            p.write_text(layout)
            try:
                trial = solve(load(p),layout,key+turn,6,cache,
                              parent['paths'] if parent else None,target,oblique=oblique)
            except (ValueError,StopIteration,ArithmeticError) as exc:
                row['rejected'] = str(exc)[:125] or type(exc).__name__
                continue
            row['rotated'] = sum(bool(a) for x,y,a in poses.values())
            row['metrics'] = trial['metrics']
            write(p,trial)
            check = drc(p)
            if any(check.values()) or not clear(p):
                row['rejected'] = check or 'antenna'
                continue
            trial['poses'] = poses
            parent = trial
            yield name,folder
    (dest/'placement.json').write_text(json.dumps(observations,indent=2))


def campaign(seeds, dest, family, generations, pitch=.65):
    """Evaluate all legal starting points. Retain all distinct frontier branches."""
    initial = []
    for key,path in seeds:
        pcb = next(path.glob('*.kicad_pcb'))
        if any(drc(pcb).values()) or (family=='solar' and not clear(pcb)):
            raise ValueError('Unqualified seed '+key)
        _,base = assess(pcb,family,pitch)
        initial.append((key,path,[base]))
    def expand(name,folder,donors):
        target = dest/name
        report = search(folder,target,family,pitch)
        for k,v in report['trace']['operators'].items():
            result = v.get('evidence',{}).get('result',{})
            if 'objectives' in result:
                yield name+'-'+k,target/k,[result['objectives']]
    if not initial:
        raise ValueError('All seed routes failed')
    result = evolve(initial,expand,generations=generations,axes=list(initial[0][2][0]))
    (dest/'campaign.json').write_text(json.dumps(result,indent=2))
    return result


if __name__=='__main__':
    root = Path(os.environ['N'])
    seed = int(sys.argv[1])
    dest = root/('fresh-'+str(seed))
    rows = list(starts(root.parent/'m19m'/('base'+str(seed)),dest,seed,int(sys.argv[2])))
    print([name for name,path in rows],flush=True)
    if len(sys.argv)>3:
        print(campaign(rows,dest,'solar',int(sys.argv[3]))['front'])
