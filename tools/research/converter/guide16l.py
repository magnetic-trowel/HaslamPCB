# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Local signed pickup sensitivities and resistance-based search hints."""
from math import dist
import numpy as np
import shapely as sh
from noise16i import VICTIMS


def sensitivities(m,rows,field,probe,samples):
    # Perturb physical mutual capacitances (including both diagonal
    # terms). Keep the complex sum with ground and induction intact.
    from interference16j import score
    names,C,rl = field
    k = max(range(len(rows)),key=lambda i:samples[i]['noise_V'])
    ref = samples[k]['noise_V']
    weights = {}
    for victim in VICTIMS:
        if victim not in names:
            continue
        for source in ('SW','LX'):
            if source not in names:
                continue
            i,j = names.index(victim),names.index(source)
            p = C.copy()
            delta = -C[i,j]*.01
            if delta<=0:
                continue
            p[i,j] -= delta
            p[j,i] -= delta
            p[i,i] += delta
            p[j,j] += delta
            q,_ = score(m,[rows[k]],(names,p,rl),probe,64)
            weights[victim+'/'+source] = (q['noise_V']-ref)*100
    return weights


def exposure(ts,pads):
    # Geometric proxy for fractional changes in Maxwell mutual terms.
    # Use pad and track area, along-track quadrature, and layer separation.
    by_net = {}
    for t in ts:
        if t.net in (*VICTIMS,'SW','LX'):
            l = dist(t.a,t.b)
            n = max(1,int(np.ceil(l)))
            a = np.array(t.a)
            xy = a+((np.arange(n)+.5)/n)[:,None]*(np.array(t.b)-a)
            by_net.setdefault(t.net,[]).extend((x,y,float(t.layer),l*t.width/n) for x,y in xy)
    for lands in pads.values():
        for net,g,pt in lands:
            by_net.setdefault(net,[]).append((*pt,0.,g.area))
    result = {}
    for v in VICTIMS:
        for src in ('SW','LX'):
            if src not in by_net or v not in by_net:
                continue
            x,y = np.array(by_net[v]),np.array(by_net[src])
            delta = x[:,None,:3]-y[None,:,:3]
            result[v+'/'+src] = float(x[:,3] @ (1/(.25+np.sum(delta*delta,axis=2))) @ y[:,3])
    return result


def predictor(p,pos,angles,ts,demand):
    from compact16f import pins
    before = exposure(ts,pins(p,pos,angles))
    amps = demand.get('section_A',[])
    fixed = dict(zip(ts,amps))
    by_net = {}
    for t,i in fixed.items():
        if i is not None:
            by_net.setdefault((t.net,t.layer),[]).append((t.line(),i*i))
    trees = {k:(sh.STRtree([g for g,i in row]),[i for g,i in row]) for k,row in by_net.items()}
    def power(t):
        if fixed.get(t) is not None:
            return fixed[t]**2
        if (t.net,t.layer) in trees:
            tree,current = trees[t.net,t.layer]
            return current[tree.nearest(t.line().centroid)]
        return demand['loads'].get(t.net,0.)
    def loss(edges):
        return sum(dist(t.a,t.b)/t.width*power(t) for t in edges)
    initial = loss(ts)
    def predict(new,xy,rot):
        after = exposure(new,pins(p,xy,rot))
        pickup = sum(w*(after[k]/before[k]-1) for k,w in demand.get('sensitivity',{}).items()
                     if k in after and before.get(k))
        return dict(noise_V=pickup,weighted_squares=loss(new)-initial)
    return predict


def launch_targets(bus,protected,before,after,pads,fixed,vias):
    """Keep a return branch anchored where its displaced leaf entered a via."""
    if not bus or bus.net in protected:
        return []
    def landings(edges,lands):
        shapes = [g for row in lands.values() for n,g,pt in row if n==bus.net]
        return sh.STRtree(shapes+[t.line().buffer(t.width/2) for t in edges
                                   if not t.layer and t.net==bus.net])
    old,new = landings(before,pads),landings(after,fixed)
    def detached(v):
        point = sh.Point(v[:2])
        return (len(old.query(point,predicate='dwithin',distance=.3)) and
                not len(new.query(point,predicate='dwithin',distance=.3)))
    return [tuple(v[:2]) for v in vias if v[2]==bus.net and detached(v)]


def tighten(p,pos,angles,ts,vs,bus,demand,protected,ctx,predict,mode):
    from compact16f import pins,repair,groups,describe
    loads = demand['loads']
    pads = pins(p,pos,angles)
    candidates = list(groups(p,pads,loads,protected))
    # A two-land part can also belong to a support chain (COMP-CZ,
    # PGOOD-VCC). Keep other terminals fixed and detach its tails only.
    partial = set()
    for key,lands in pads.items():
        if len(lands)!=2 or p[key]['package']=='wire' or any(n in protected for n,_,_ in lands):
            continue
        for n,_,pt in lands:
            if n in loads or any(n==a and key in keys for a,b,keys in candidates):
                continue
            hub = [q for k,row in pads.items() if 'exits' in p[k] for net,_,q in row if net==n]
            if len(hub)==1:
                if sum(net==n for row in pads.values() for net,_,_ in row)>2:
                    partial.add((n,key))
                candidates.append((n,hub[0],[key]))
    def span(group,sites):
        n,anchor,keys = group
        return sum(dist(pt,anchor) for k in keys for net,_,pt in sites[k] if n==net)
    def priority(g):
        sensitivity = sum(abs(w) for k,w in demand.get('sensitivity',{}).items() if k.split('/')[0]==g[0])
        length = span(g,pads)
        return (sensitivity*length if mode==0 else length/len(g[2]),length)
    choices = []
    ctx['steer'] = demand.get('sensitivity',{}) if mode==0 else {}
    if mode==0 or ctx.get('level',0)>=9:
        ctx['predict'] = predict
    ctx['radius'] = max(6.,ctx['radius'])
    for group in sorted(candidates,key=priority,reverse=True)[:3]:
        ctx['calls']['evaluated_groups'] += 1
        keep_tree = (group[0],group[2][0]) in partial
        if keep_tree and bus and any(n==bus.net for n,_,_ in pads[group[2][0]]):
            continue
        trial = repair(p,pos,angles,ts,vs,bus,loads,protected,group,rail=keep_tree,ctx=ctx)
        if not trial:
            continue
        xy,rot,new,holes = trial
        data = predict(new,xy,rot)
        delta = span(group,pins(p,xy,rot))-span(group,pads)
        costs = (data['noise_V'],delta,data['weighted_squares'])
        choices.append((costs[mode:]+costs[:mode],trial,group[2],delta))
        if len(choices)==2:
            break
    if not choices:
        return pos,angles,ts,vs,[]
    cost,trial,keys,delta = min(choices,key=lambda x:x[0])
    if mode==0 and ctx.get('corridor') and cost[0]>0:
        # A pickup-focused proposal can leave the lands where they were
        # and spend this trial on conductor geometry instead.
        ctx['calls']['kept_pose'] += 1
        return pos,angles,ts,vs,[]
    ctx['calls']['anchor_delta_mm'] = delta
    ctx['calls']['routed_groups'] = len(choices)
    return (*trial,keys)


def straight(net,start,goals,obs,width):
    # Batched visibility test first. The original visibility graph and
    # maze still handle obstructions and layer changes.
    from evolve16d import Track
    nearest = sorted(set(goals),key=lambda pt:dist(start,pt))[:5]
    if not nearest:
        return None
    if start in nearest:
        return [],[]
    lines = sh.linestrings([[start,q] for q in nearest])
    barriers = [(g,r) for g,z,n,r in obs if z!=1 and n!=net]
    if barriers:
        shapes,r = zip(*barriers)
        clear = (sh.distance(lines[:,None],shapes)>=np.array(r)+.2+width/2).all(axis=1)
        if not clear.any():
            return None
        goal = nearest[clear.argmax()]
    else:
        goal = nearest[0]
    return [Track(start,goal,0,net,width)],[]
