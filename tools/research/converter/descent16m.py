# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Projected group descent and stochastic search on a frozen routing graph."""
import numpy as np
from cluster16h import coordinated


def energy(x,edges,incidence,weights):
    # Each row of incidence transports both ends, including shared translations.
    d = edges + incidence @ x
    lengths = np.linalg.norm(d,axis=1)
    return float(weights @ lengths),incidence.T @ (d*(weights/np.maximum(lengths,1e-12))[:,None])


def optimize(p,pos,angles,tracks,vias,bus,ctx,limit,protected,predict,seed,
             mode='hybrid',iterations=64,block=5,target='loss_W'):
    """Try simultaneous translations, validating each pose from the same baseline."""
    if mode not in ('gradient','anneal','hybrid') or iterations<1 or block<1:
        raise ValueError('invalid group search')
    rng = np.random.default_rng(seed)
    calls = ctx['calls']
    def explore(attached,trial):
        keys = list(attached)
        if not keys:
            raise ValueError('no free endpoints')
        incidence = np.zeros((len(tracks),len(keys)))
        for k,points in attached.items():
            for i,j in points:
                incidence[i,keys.index(k)] += 1-2*j
        edges = np.array([t.a for t in tracks])-np.array([t.b for t in tracks])
        weights = np.array([(ctx['amps'].get(t) or 0.)**2/t.width for t in tracks])
        noise = target=='noise_V'
        if not weights.any() or noise:
            weights = np.ones(len(tracks))
        x = np.zeros((len(keys),2))
        model = ctx.get('network') if not noise else None
        widths = np.array([t.width for t in tracks])
        def objective(y):
            if model is None:
                return energy(y,edges,incidence,weights)
            from network16n import gradient
            calls['network_solves'] += 1
            return gradient(y,edges,incidence,widths,model)
        baseline,_ = objective(x)
        value = 0.
        best = None
        scale = None
        radius = .45
        def evaluate(y):
            calls['probes'] += 1
            steps = {k:a for k,a in zip(keys,y) if np.any(a)}
            if not steps:
                return
            state = trial(steps)
            if state is None:
                return
            calls['legal'] += 1
            score = (predict(state[1],state[0],angles)['noise_V'] if noise else
                     objective(y)[0]-baseline)
            return score,state
        for it in range(iterations):
            calls['iterations'] += 1
            _,grad = objective(x)
            priority = np.linalg.norm(grad,axis=1)
            size = rng.integers(1,min(block,len(keys))+1)
            prob = priority+max(priority.mean(),1e-12)
            subset = rng.choice(len(keys),size,replace=False,p=prob/prob.sum())
            shake = mode=='anneal' or mode=='hybrid' and it%4==0
            direction = np.zeros_like(x)
            if shake or noise:
                direction[subset] = rng.choice([-1.,1.],(size,2))
            else:
                direction[subset] = -grad[subset]
            norm = np.linalg.norm(direction,axis=1).max()
            if not norm:
                continue
            direction /= norm
            accepted = False
            for back in range(3):
                step = radius*(.35**back)
                # Symmetric perturbations estimate a directional derivative for
                # pickup, which is not differentiable at mesh boundaries.
                options = []
                for sign in ((1,-1) if noise and not shake else (1,)):
                    y = np.round(x+direction*(sign*step),6)
                    result = evaluate(y)
                    if result:
                        options.append((*result,y))
                if not options:
                    continue
                score,state,y = min(options,key=lambda v:v[0])
                delta = score-value
                if abs(delta)>0:
                    scale = abs(delta) if scale is None else .9*scale+.1*abs(delta)
                if best is None or score<best[0]:
                    best = score,state,it
                temp = (scale or 0.)*(1-it/iterations)
                if delta<0 or shake and delta<=-temp*np.log(max(1e-12,rng.random())):
                    calls['uphill'] += int(delta>0)
                    calls['accepted'] += 1
                    x,value = y,score
                    accepted = True
                    break
            radius = min(1.6,radius*1.15) if accepted else max(.012,radius*.75)
            if mode=='hybrid' and it%16==15:
                radius = max(radius,.35)
        if best is None:
            raise ValueError('no feasible perturbation')
        score,state,it = best
        if model is not None:
            calls['network_delta'] = score
        calls.update(best_iteration=it+1,moved_vias=sum(a!=b for a,b in zip(vias,state[2])))
        return state
    return coordinated(p,pos,angles,tracks,vias,bus,ctx,limit,protected,explore)
