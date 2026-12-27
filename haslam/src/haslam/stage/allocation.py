# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Choose a routed parent and screen objective without deleting the archive."""
import math
import numpy as np
from . import selection


def expected(mean,sigma):
    """Positive-part expectation for a normalized Gaussian improvement."""
    if sigma<=0:
        return max(0.,mean)
    z=mean/sigma
    return mean*.5*math.erfc(-z/math.sqrt(2))+sigma*math.exp(-.5*z*z)/math.sqrt(2*math.pi)


def choose(front,records,focuses):
    if not front or not focuses:
        return None
    groups=selection.parents(front)
    if not groups:
        return None
    # A failed child still consumes its turn. Resume deterministically from
    # receipts, keeping the complete archive for the next projection.
    turn=sum(bool(r.get("parent")) for r in records)
    group,(keys,active)=list(groups.items())[turn%len(groups)]
    if not active:
        raise ValueError("no parent with valid objective intervals")
    by_tag={r["tag"]:r for r in records}
    refs=selection.references({r["tag"]:r["axes"] for r in front},keys)
    def position(r):
        return [refs[k].distance(r["axes"][k]) for k in keys]
    pos=np.array([position(r) for r in active])
    distances=np.linalg.norm(pos[:,None,:]-pos[None,:,:],axis=2)
    distances[distances==0]=np.inf
    novelty=np.minimum(1.,distances.min(axis=1)/math.sqrt(len(keys)))
    leaders={min(active,key=lambda r:(r["axes"][k],r["tag"]))["tag"] for k in keys}
    leaders.add(min(active,key=lambda r:(max(position(r)),sum(position(r)),r["tag"]))["tag"])
    best=None
    for focus in focuses:
        gains=[]
        attempts=0
        for child in records:
            parent=by_tag.get(child.get("parent"))
            if not parent or not parent.get("axes"):
                continue
            if child.get("operator",child.get("focus"))!=focus:
                # A fallback used the turn, but its gains belong only to
                # the executed operator. Count the original miss as well.
                attempts+=int(child.get("requested_focus")==focus)
                continue
            attempts+=1
            if not child.get("axes"):
                continue
            if not all(k in child["axes"] and k in parent["axes"] for k in keys):
                continue
            if child.get("retained") and not child["opens"] and not child["errors"]:
                gains.append(np.subtract(position(parent),position(child)))
        # Unit-range prior for an unobserved operator. Keep a finite exploration
        # variance even when the only observed proposal returned identical copper.
        mu=np.mean(gains,axis=0) if gains else np.zeros(len(keys))
        var=np.var(gains,axis=0) if gains else np.zeros(len(keys))
        std=np.sqrt(var+1/(1+attempts))
        for i,parent in enumerate(active):
            uncertainty=parent.get("uncertainty",{})
            def spread(k):
                v=parent["axes"][k]
                u=uncertainty.get(k,0)
                return (refs[k].distance(v+u)-refs[k].distance(v-u))/2
            gain=np.mean([expected(m-d,math.hypot(s,spread(k))) for m,s,d,k in zip(mu,std,pos[i],keys)])
            repeats=sum(r.get("parent")==parent["tag"] and r.get("operator",r.get("focus"))==focus for r in records)
            score=gain*(1+novelty[i])*(1+len(gains))/(1+attempts)/(1+repeats)
            if parent["tag"] in leaders:
                score*=1+1/math.sqrt(1+repeats)
            rank=(-float(score),parent["tag"],focus)
            if best is None or rank<best[0]:
                receipt=dict(projection=group,axes=list(keys),turn=turn,
                             active=len(active),retained=len(front),parent=parent["tag"])
                best=(rank,dict(parent,acquisition=float(score),selection=receipt),focus)
    return best[1:]
