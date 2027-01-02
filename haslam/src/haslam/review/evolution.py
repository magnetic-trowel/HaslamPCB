# SPDX-License-Identifier: GPL-3.0-or-later
"""Local placement experiments from a routed parent's per-net loss budget."""
import math
import re
from collections import defaultdict


def feedback(report):
    loss = {net:r["loss_W"] for net,r in report["results"].items()
            if isinstance(r,dict) and _positive(r.get("loss_W"))}
    if loss:
        density={n:report["results"][n]["j_eff_A_mm2"] for n in loss
                 if _positive(report["results"][n].get("j_eff_A_mm2"))}
        return dict(parent_sha256=report["board_sha256"],loss_W=loss,rounds=3,j_eff_A_mm2=density)


def _positive(x):
    return type(x) in (int,float) and 0<x<math.inf


def validate(opts,loads,limit):
    if (not isinstance(opts,dict) or set(opts)-{"j_eff_A_mm2"}!={"rounds","parent_sha256","loss_W"}
            or not isinstance(opts["parent_sha256"],str)
            or not re.fullmatch("[0-9a-f]{64}",opts["parent_sha256"])
            or type(opts["rounds"])!=int or not 1<=opts["rounds"]<=12
            or not isinstance(opts["loss_W"],dict) or not opts["loss_W"]
            or any(k not in loads or not _positive(v) for k,v in opts["loss_W"].items())
            or not isinstance(opts.get("j_eff_A_mm2",{}),dict)
            or any(k not in opts["loss_W"] or not _positive(v) for k,v in opts.get("j_eff_A_mm2",{}).items())
            or limit<2):
        raise ValueError("evolve requires a parent_sha256, positive loaded loss_W, 1..12 rounds and limit >=2")


def explore(search,parent,opts,rows,add,limit,objectives=None,intent=None):
    """Reprice pad spans relative to the parent, counting each net loss once.

    One coordinate step per generation. Evaluate the two best distinct
    endpoint moves with temporary routes, field previews and exact geometry.
    Retain the parent throughout. Never treat the projection as routed watts.
    """
    import numpy as np
    m = search.m
    losses = opts["loss_W"]
    legs = [(i,j,w) for i,j,w in m.legs if w and m.net[i] in losses]
    def centres(b):
        return (b[...,:2]+b[...,2:])/2
    base = centres(m.boxes(parent))
    totals = defaultdict(float)
    for i,j,w in legs:
        totals[m.net[i]] += w*math.dist(base[i],base[j])
    terms = [(i,j,w*(losses[m.net[i]]/max(losses.values()))/totals[m.net[i]])
             for i,j,w in legs if totals[m.net[i]]]
    def estimate(b):
        p = centres(b)
        return sum(w*np.linalg.norm(p[...,i,:]-p[...,j,:],axis=-1) for i,j,w in terms)
    audit = dict(parent_sha256=opts["parent_sha256"],control=rows[0]["id"],generations=[],
                 unpriced=sorted(set(losses)-{m.net[i] for i,_,_ in terms}),
                 scope="Caller-reported net loss weights normalized pin spans. Verify parent hash, "
                       "load case and poses. Reroute and compare saved copper before deciding.")
    if not terms:
        return audit
    key = "relative_feed_cost"
    rows[0]["estimates"][key] = float(estimate(m.boxes(parent)))
    anchor = rows[0]["estimates"]
    def rank(row):
        e = row["estimates"]
        return (max(0,e["unrouted_branches"]-anchor["unrouted_branches"]),
                max(0,e["unescaped_pads"]-anchor["unescaped_pads"]),e[key],
                e["unrouted_branches"],e["unescaped_pads"],e["exit_conflict_mm"],
                e["max_displacement_mm"],row["id"])
    joint = None
    if "j_eff_A_mm2" in opts:
        from .joint_search import Joint,diversify,rank as order
        joint=Joint(search,objectives,opts,intent)
        joint.measure(parent,rows[0])
        audit.update(pressure_nets=sorted(joint.j),field_owners=sorted(joint.owners),
                     growth="Temporary tree paths only. Missing, plane and changed-count rails get neutral "
                            "growth. Pad access, return redistribution and fills require a saved comparison.")
    state = parent
    for gen in range(opts["rounds"]):
        boxes = m.boxes(state)
        point = centres(boxes)
        priority = defaultdict(float)
        for i,j,w in terms:
            if m.owner[i]!=m.owner[j]:
                for n in (m.owner[i],m.owner[j]):
                    if n is not None:
                        priority[n] += w*math.dist(point[i],point[j])
        additional={}
        if joint:
            blockers=joint.bottlenecks(boxes)
            for n in joint.owners|blockers:
                priority.setdefault(n,0.)
        proposals = []
        for n in sorted(priority,key=lambda n:(-priority[n],n)):
            part = boxes[m.parts[n]]
            radius = max(m.scene.width,float(np.max(part[:,2:].max(0)-part[:,:2].min(0))))
            poses = [p for p in search._poses(n,state,set(state)-{n})
                     if p!=state[n] and math.dist(p[:2],state[n][:2])<=radius]
            if not poses:
                continue
            costs = m.rank(n,state,poses)
            if joint:
                for axis,item in diversify(search,objectives,boxes,n,poses,costs,joint.blocked).items():
                    additional[axis]=min(item,additional.get(axis,item))
            best = None
            chunk = max(1,32768//len(boxes))
            for start in range(0,len(poses),chunk):
                group = poses[start:start+chunk]
                b = np.broadcast_to(boxes,(len(group),*boxes.shape)).copy()
                for k,(x,y,a) in enumerate(group):
                    b[k,m.parts[n]] = m.local(n,a)+(x,y,x,y)
                item = min((float(v),costs[start+k],n,group[k]) for k,v in enumerate(estimate(b)))
                best = item if best is None else min(best,item)
            if best[0]<math.nextafter(float(estimate(boxes)),0.):
                proposals.append(best)
        before = len(rows)
        plan=[(n,p,"feed") for _,_,n,p in sorted(proposals)]
        if joint:
            plan=plan[:2]+joint.offers(additional,gen)+plan[2:]
        reasons={}
        for name,pose,axis in plan:
            count = len(rows)
            trial={**state,name:pose}
            add("local",trial)
            if len(rows)>count:
                rows[-1]["estimates"][key] = float(estimate(m.boxes(trial)))
                if joint:
                    joint.measure(trial,rows[-1])
                    reasons[rows[-1]["id"]]=axis
            if len(rows)>=before+(5 if joint else 2):
                break
        new = rows[before:]
        audit["generations"].append(dict(round=gen+1,offers=[r["id"] for r in new]))
        if not new:
            break
        if joint:
            audit["generations"][-1].update(drivers=reasons,blockers=sorted(blockers))
        chosen = order([rows[0],*new])[0] if joint else min(new,key=rank)
        state = {**m.scene.origin,**{n:tuple(p) for n,p in chosen["place"].items()}}
    rows[1:] = (order(rows) if joint else sorted(rows[1:],key=rank))[:limit-1]
    return audit
