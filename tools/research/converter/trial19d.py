# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""One proposal under a common host contract. c = frozen strategy, d = adaptive."""
from pathlib import Path
import json
import sys
from copy import deepcopy
from haslam.stage.bargain import RouteExchange
from haslam.stage.negotiate import compromise
from offer19c import problem,materialize
from field19d import LOADS


def request(src):
    return problem(src,[{'J2':LOADS[0]+.01},{'J3':LOADS[1],'J4':LOADS[2]}])


def refine(ex,agreement,row):
    """Return costly terminal demands and conflict exclusions to the next round."""
    if row.get('solves'):
        offer = ex.reopen(agreement,row).offer
    else:
        offer = deepcopy(ex.offer)
        for k,s in offer['cells'].items():
            s['failed']=[agreement['chosen']['cells'][k]]
    for k,s in offer['cells'].items():
        # Approximate the best feed origin by the squared-current centroid.
        # Project the proposed box back into the host. Reprice the remainder.
        if s.get('hard_box'):
            continue
        a,b,c,d=s['box']
        corners=ex.free.bounds
        weights = [l['A']**2*s.get('route_factor',{}).get(l['role'],1) for l in s['links']]
        move=[]
        for i,(lo,hi) in enumerate(((a,c),(b,d))):
            target=sum(l['xy'][i]*w for l,w in zip(s['links'],weights))/sum(weights)
            move.append(max(corners[i]-lo,min(corners[i+2]-hi,(target-(lo+hi)/2)/2)))
        s['box']=[x+y for x,y in zip(s['box'],move*2)]
        for link in s['links']:
            if 'access' in link and 'max_offset_mm' not in link:
                link['access']=[[x+move[0],y+move[1]] for x,y in link['access']]
    return RouteExchange(ex.path,ex.board,offer,ex.menu,evolve=False)


def propose(src,dest,arm):
    init=request(src)
    adaptive=arm.startswith('d')
    ex=RouteExchange(src,init.board,init.offer,init.menu) if adaptive else init
    mode='full'
    if arm not in ('c','c2','c3','d','d2','d3'):
        raise ValueError(arm)
    if len(arm)>1:
        prev=dest.parent/(src.stem+'-'+arm[0])
        ag=json.loads((prev/'agreement/agreement.json').read_text())
        r=json.loads((prev/'score.json').read_text())
        reuse=False
        if adaptive:
            last=dest.parent/(src.stem+'-d2')/'score.json'
            second=json.loads(last.read_text()) if last.exists() else {}
            reuse=arm=='d3' and (not r.get('solves') or second.get('solves'))
            if not reuse:
                ex=refine(ex,ag,r)
        elif r.get('solves'):
            ex=ex.reopen(ag,r)
        else:
            mode='ports'
    best=ex.search(mode)
    if arm=='d3':
        # Give the router a protected corridor. When the earlier attempt
        # displaced a cell, negotiate that space at the original pose.
        if reuse:
            if second.get('solves'):
                # Explore a dedicated return after a second verified pose.
                pool=[p for p in ex.archive if p['resource']=='ground']
                if pool:
                    best=compromise(pool)
        # Keep the original negotiation revision immutable. Rebuild the
        # winning menu with routing reservations before committing it.
        menu=deepcopy(ex.menu)
        for group in menu.values():
            for module in group:
                module['reserve_routes']=True
        protected=RouteExchange(src,ex.board,ex.offer,menu,evolve=False)
        bids=[protected.bid(b.cell,ex.menu[b.cell].index(b.module),b.pose) for b in best['bids']]
        best=protected.price(protected.compose(bids,best['resource']))
        protected.archive=[best]
        protected.rounds=ex.rounds
        ex=protected
    if arm=='c3' and not r.get('solves'):
        ex=init
        ex.archive=[]
        best=ex.search('rigid')
    if arm=='c3' and r.get('solves'):
        # M19c's alternate blanket plane bid.
        best=min((r for r in ex.archive if r['resource']=='both'),
                 key=lambda r:r['vector'][0],default=best)
    materialize(src,dest,ex,best,mode)


if __name__=='__main__':
    propose(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
