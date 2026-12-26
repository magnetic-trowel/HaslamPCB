# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Additional robust directions without deleting any legacy trade-off."""
import math
from . import susceptibility as su

KEYS=("loss.copper","loop_nH","pickup.peak","fundamental_V")


def upper(levels):
    """Worst scenario plus largest adjacent mesh change for that scenario."""
    if len(levels)<2 or not levels[0]:
        raise ValueError("missing native refinement")
    def vector(level):
        return {(key,row["hz"],row["cap"],row["thickness"]):row["risk_V"]
                for key,rows in level.items() for row in rows}
    data=list(map(vector,levels))
    if any(r.keys()!=data[0].keys() or not all(math.isfinite(x) and x>=0 for x in r.values())
           or len(r)!=sum(map(len,level.values())) for r,level in zip(data,levels)):
        raise ValueError("inconsistent native cases")
    return max(max(a[k],b[k])+abs(b[k]-a[k]) for a,b in zip(data,data[1:]) for k in a)


def assessment(levels):
    """Retain reversals and the signed terms, even for close winners."""
    values=[max(row["risk_V"] for rows in level.values() for row in rows) for level in levels]
    differences=[b-a for a,b in zip(values,values[1:])]
    if len(differences)<2:
        trend="insufficient"
    elif any(a*b<0 for a,b in zip(differences,differences[1:])):
        trend="reversal"
    elif all(abs(b)<abs(a) for a,b in zip(differences,differences[1:])):
        trend="contracting"
    elif not any(differences):
        trend="unchanged"
    else:
        trend="noncontracting"
    return dict(series_V=values,trend=trend,span_V=max(values)-min(values))


def rank(bounds,samples,phases=None):
    if samples.keys()!=bounds.keys():
        raise ValueError("missing sensitive layout")
    scores={}
    for k,row in bounds.items():
        q={x:row[x][1] for x in KEYS[:-1]}
        q["fundamental_V"]=upper(samples[k])
        readings=(phases or {}).get(k,[])
        if readings:
            if len(readings)!=4 or not all(math.isfinite(a) and a>=0 for a in readings):
                raise ValueError("incomplete phase sweep")
            q["pickup.peak"]=max(q["pickup.peak"],max(readings)+max(readings)-min(readings))
        scores[k]=q
    fronts=[k for k,a in scores.items() if not any(
        all(b[x]<=a[x] for x in KEYS) and any(b[x]<a[x] for x in KEYS) for b in scores.values())]
    lo={x:min(a[x] for a in scores.values()) for x in KEYS}
    def regret(k):
        # Symmetric fractional regret avoids changing the winner when
        # a very poor dominated alternative expands an objective range.
        costs=[(v-lo[x])/(v+lo[x]) if v+lo[x] else 0 for x,v in scores[k].items()]
        return max(costs,default=0),sum(costs),k
    return dict(scores=scores,front=fronts,
                convergence={k:assessment(v) for k,v in samples.items()},balanced=min(fronts,key=regret),
                quiet=min(fronts,key=lambda k:(scores[k]["fundamental_V"],regret(k))))


def refine_edges(bounds,phases,solve):
    """Challenge ambiguous edge order at a finer pitch, including a shifted holdout.

    Keep both envelopes. Grid-origin excursions can veto an apparent win
    but cannot delete a tradeoff on the strength of a lucky cancellation.
    """
    from .field_search import edge_intervals
    boxes=edge_intervals(bounds,phases)
    pending={k for k,(lo,hi) in boxes.items()
             if any(k!=j and lo<=b and a<=hi for j,(a,b) in boxes.items())}
    report={}
    for k in sorted(pending):
        values=[solve(k,.18,phase)["pickup.peak"] for phase in ((0,0),(.5,0),(0,.5),(.5,.5))]
        low,high=boxes[k]
        a,b=edge_intervals(bounds,{k:values})[k]
        boxes[k]=[min(low,a),max(high,b)]
        report[k]=dict(values=values,inside_previous=all(low<=v<=high for v in values),
                       spread_V=max(values)-min(values),coarse_spread_V=max(phases[k])-min(phases[k]))
    return boxes,report


def certify(root,result,refills,solve):
    from haslam.excite.beliefs import board_facts
    from . import dispatch,evidence
    bounds={k:result["bounds"][k] for k in result["front"]}
    if not bounds or not all("pickup.peak" in r for r in bounds.values()):
        return dict(status="no common pickup observation")
    def native(k,pitch):
        p=root/k/"out.kicad_pcb"
        return su.extract(dispatch.load(p),refills[k],pitch,intent=board_facts(None,p),
                          components=evidence.inputs(root,p))
    samples={k:[native(k,h) for h in (.56,.4)] for k in bounds}
    phases={}
    while True:
        selected=rank(bounds,samples,phases)
        nominee=result.get("field_nominee")
        if nominee is not None:
            selected["field_nominee"]=nominee
        selected["edge"]=min(bounds,key=lambda k:selected["scores"][k]["pickup.peak"])
        pending=({selected["balanced"],selected["quiet"],selected["edge"],result["representative"],
                  min(bounds,key=lambda k:selected["scores"][k]["loss.copper"]),nominee}-{None})-phases.keys()
        if not pending:
            from . import convergence
            coupled=convergence.verify(root,selected,refills,result["representative"])
            from .field_search import joint_front
            selected["edge_intervals"],selected["edge_refinement"]=refine_edges(bounds,phases,solve)
            selected["noise"]=joint_front(coupled,selected["edge_intervals"],selected["edge_refinement"])
            screen=selected.pop("quiet")
            return dict(status="evaluated",samples=samples,phases=phases,
                        screen_quiet=screen,quiet=coupled["preferred"],coupled=coupled,**selected)
        for k in sorted(pending):
            samples[k].append(native(k,.3))
            phases[k]=[result["samples"][k][1]["pickup.peak"]]+[
                solve(k,.24,phase)["pickup.peak"] for phase in ((.5,0),(0,.5),(.5,.5))]
