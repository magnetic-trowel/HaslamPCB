# SPDX-License-Identifier: GPL-3.0-or-later
"""Use local trial failures and electrical intent to generate distinct pose families."""
from math import fsum

import numpy as np

from .layout_cost import _proximity
from .trial_paths import route


def inspect(model, state, loads, intent, row):
    metrics, trial, wires, pins = route(model.scene,state,loads,model.sensitive,
                                       model.planes,intent,getattr(model,"inner",None))
    row["routing"]["route_trials"] = trial
    row["estimates"].update(metrics)
    # Preserve an inspectable witness. Never stage these centerlines
    # or count a local exit as a connected net.
    row["trial_paths"] = [dict(net=p.net,face=p.face,width_mm=p.width,
                               pins=[pins[i][1] for i in p.request],
                               xy_mm=[list(q) for q in p.points]) for p in wires]


class Objectives:
    """Separate loop, feed and exposure directions on actual transformed lands.

    Use the area of a fan of triangles about the loop mean. Absolute
    triangles do not assume that two cancelling lobes will stay balanced.
    Evaluate current-weighted pin length separately from the loop.
    """
    def __init__(self, model, checks):
        self.m = model
        self.drive = [(i,j) for i,j,w in model.legs if w is None]
        self.feed = [(i,j,w) for i,j,w in model.legs if w is not None]
        victims = set(model.sensitive)
        for loop in checks.get("loops",{}).values():
            # A shared return carries currents from both circuits. Never
            # treat all its pads as independent capacitive victims.
            shared = {leg[0] for leg in loop.get("drive",())}
            victims.update(k for k,_,_ in loop.get("receiver",()) if k not in shared)
        self.victims = np.array([i for i,n in enumerate(model.net)
                                 if n in victims and model.pin[i]],int)
        self.hot = list(dict.fromkeys([*model.hot,*self.drive]))
        from .placement_fields import Receivers
        self.fields = Receivers(model, checks)
        from .placement_sheet import Preview
        self.preview = Preview(model,checks)
        self.keys = ["chord_pickup_nH","uncancelled_nH"] if self.fields.ports else []
        if self.preview.heaters and not self.preview.missing:
            self.keys.append("heat_interaction")
        if self.drive:
            self.keys.append("drive_fan_mm2" if model.loops else "drive_span_mm")
        if self.feed:
            self.keys.append("feed_moment_mm")
        if self.hot and len(self.victims):
            self.keys.append("victim_exposure_mm")

    def values(self, boxes):
        pos = (boxes[:,:,:2]+boxes[:,:,2:])/2
        values = {}
        if "heat_interaction" in self.keys:
            values["heat_interaction"]=self.preview.interaction(boxes)
        if self.drive:
            if self.m.loops:
                area = np.zeros(len(boxes))
                for group in self.m.loops:
                    p = pos[:,group]
                    p -= p.mean(axis=1,keepdims=True)
                    x,y = p[:,:,0],p[:,:,1]
                    area += abs(x*np.roll(y,1,axis=1)-y*np.roll(x,1,axis=1)).sum(axis=1)/2
                values["drive_fan_mm2"] = area
            else:
                values["drive_span_mm"] = sum(np.linalg.norm(pos[:,i]-pos[:,j],axis=1)
                                              for i,j in self.drive)
        if self.feed:
            values["feed_moment_mm"] = sum(w*np.linalg.norm(pos[:,i]-pos[:,j],axis=1)
                                           for i,j,w in self.feed) / fsum(w for _,_,w in self.feed)
        if self.hot and len(self.victims):
            v = self.victims
            sizes = (boxes[:,v,2:]-boxes[:,v,:2]).max(axis=2)
            field = np.zeros(len(boxes))
            for i,j in self.hot:
                distinct = [idx for idx,p in enumerate(v) if self.m.net[p]!=self.m.net[i]]
                if distinct:
                    field += _proximity(pos[:,i],pos[:,j],pos[:,v[distinct]],
                                        sizes[:,distinct]).max(axis=1)
            values["victim_exposure_mm"] = field
        return values

    def sweep(self, search, parent, key):
        """Coordinate search, staying inside the existing placement cost.

        A separate pass is run for each physical direction. The local move
        must not increase the existing broad placement cost for this part.
        Geometry and actual access are revalidated after the sweep.
        """
        state = dict(parent)
        m = self.m
        magnetic = key in ("chord_pickup_nH","uncancelled_nH")
        if magnetic:
            pins = self.fields.active
        elif key=="heat_interaction":
            pins=[i for ids,_ in self.preview.heaters.values() for i in ids]
        elif key=="victim_exposure_mm":
            pins = [*self.victims,*(p for leg in self.hot for p in leg)]
        elif key=="feed_moment_mm":
            pins = [p for i,j,w in sorted(self.feed,key=lambda e:-e[2]) for p in (i,j)]
        else:
            pins = [p for leg in self.drive for p in leg]
        active = list(dict.fromkeys(m.owner[p] for p in pins if m.owner[p] is not None))
        for n in active:
            poses = [state[n],*search._poses(n,state,set(state)-{n})]
            costs = m.rank(n,state,poses)
            ids = np.flatnonzero(costs<=costs[0])
            if len(ids)<2:
                continue
            # Select over a batch, respecting the bounded working set
            # in Geometry.rank even on a crowded board.
            count = max(1,32768//max(1,len(m.base)))
            boxes = m.boxes(state)
            best = None
            for start in range(0,len(ids),count):
                group = ids[start:start+count]
                b = np.broadcast_to(boxes,(len(group),*boxes.shape)).copy()
                for k,i in enumerate(group):
                    x,y,a = poses[i]
                    b[k,m.parts[n]] = m.local(n,a)+(x,y,x,y)
                trial = (self.fields.evaluate(b)[0] if magnetic else self.values(b))[key]
                candidate = min((v,costs[i],int(i)) for v,i in zip(trial,group))
                best = candidate if best is None else min(candidate,best)
            state[n] = poses[best[2]]
        return state


def _reopen(search, posed, examples):
    """Try moving an obstructing package as well as the affected endpoints."""
    m = search.m
    owners = {pin:n for pin,n in zip(m.pin,m.owner) if pin and n is not None}
    active = dict.fromkeys(owners[p] for e in examples
                           for p in [e["obstacle"],*e["pins"]] if p in owners)
    state = dict(posed)
    for n in active:
        choices = [state[n],*search._poses(n,state,set(state)-{n})]
        if len(choices)>1:
            state[n] = choices[int(np.argmin(m.rank(n,state,choices)))]
    return state


def proposals(search, parent, row, objectives):
    blockers = row["routing"]["route_trials"]["blockers"]
    if blockers:
        yield "clearance",_reopen(search,parent,blockers)
    for key in objectives.keys:
        yield key.removesuffix("_mm2").removesuffix("_mm"),objectives.sweep(search,parent,key)


def select(rows, limit):
    """Never give a newly generated placement the author's only slot."""
    if len(rows)<=limit:
        return rows
    first = rows[0]
    by_kind = {r["kind"]:r for r in rows}
    keep = {}
    for key in (first["kind"],"heat_interaction","chord_pickup_nH","drive_fan","uncancelled_nH","legend","automatic","clearance","drive_fan","drive_span",
                "victim_exposure","feed_moment",*by_kind):
        if key in by_kind:
            r = first if key==first["kind"] else by_kind[key]
            keep.setdefault(r["id"],r)
    for r in rows:
        keep.setdefault(r["id"],r)
    return list(keep.values())[:limit]


def compare_levels(before,after):
    def span(values):
        lo,hi = sorted(map(abs,values))
        return (0. if min(values)<=0<=max(values) else lo,hi)
    a,b = span(before),span(after)
    direction = "lower" if b[1]<a[0] else "higher" if a[1]<b[0] else "unresolved"
    return dict(chord_only=direction,alternative_nH=after,
                polarity_consistent=min(before+after)*max(before+after)>0)


def order(plan, rows, tried):
    """Rank experiments only. Keep the original and every opposing option."""
    selected = [r for r in rows if r["id"] not in tried]
    def cost(r):
        m = r["estimates"]
        t = r["routing"]["route_trials"]
        # Multiplying the original projected demand by the fraction
        # of additional unsatisfied exits avoids declaring single-ray
        # failures fatal or trading millimetres against a user metric.
        return (m["exit_conflict_mm"]*(1.+t["unescaped"]/max(1,t["pads"])),
                m["unrouted_branches"],m["unrouted_span_mm"])
    ranked = sorted(selected,key=cost)
    control = rows[0]
    exact = control["kind"]=="exact"
    reserve = [control] if exact and control["id"] not in tried else []
    route_order = list(dict.fromkeys(r["id"] for r in reserve+ranked))
    # Preserve the first route. Spend the next experiment on a field
    # alternative, preferring feasible local exits and lower exposure.
    if len(route_order)>1:
        index = {r["id"]:r for r in selected}
        ref = index[route_order[0]]
        axes = ("chord_pickup_nH","uncancelled_nH")
        if all(k in ref["estimates"] for k in axes):
            choices = [index[i] for i in route_order[1:]
                       if any(index[i]["estimates"][k]<ref["estimates"][k] for k in axes)]
            if choices:
                best = min(choices,key=lambda r:(
                    r["estimates"]["unrouted_branches"],r["estimates"]["unescaped_pads"],
                    r["estimates"]["chord_pickup_nH"],r["estimates"]["uncancelled_nH"],cost(r)))
                route_order.remove(best["id"])
                route_order.insert(1,best["id"])
    if len(route_order)>1:
        # Preserve the author's first shot. Explore an opposing Pareto
        # extreme with measured provisional return or cooling evidence.
        pool=[index[k] for k in route_order[1:]]
        axes=[k for k in ("preview_pickup_nH","preview_rise_K","drive_fan_mm2",
                          "feed_moment_mm","unrouted_branches","unescaped_pads")
              if k in ref["estimates"] and all(k in r["estimates"] for r in pool)]
        def dominates(x,y):
            return all(x["estimates"][k]<=y["estimates"][k] for k in axes) and any(
                x["estimates"][k]<y["estimates"][k] for k in axes)
        front=[r for r in pool if not any(dominates(s,r) for s in pool+[ref])]
        distinct=[r for r in front if any(r["estimates"][k]<ref["estimates"][k]
                                          for k in axes if k.startswith("preview_"))]
        if distinct:
            # A scheduling decision only. Never discard conflicting drawings.
            best=min(distinct,key=lambda r:(r["estimates"]["unrouted_branches"],
                     r["estimates"]["unescaped_pads"],*(r["estimates"][k] for k in axes),cost(r)))
            route_order.remove(best["id"])
            route_order.insert(1,best["id"])
    plan.update(route_order=route_order,trial_choice=ranked[0]["id"] if ranked else None,
                author=control["id"] if exact else None)
    plan["scope"] += (" Trial paths are temporary round traces with board and pad clearances. "
                      "One-pitch exits do not prove connectivity. Zone access, custom rules, "
                      "alternate via paths and actual field performance remain unverified.")
    if len(route_order)>1:
        chosen,other = [next(r for r in selected if r["id"]==k) for k in route_order[:2]]
        changes = {n:v for n,v in other["place"].items() if chosen["place"].get(n)!=v}
        axes = ("unescaped_pads","unrouted_branches","drive_fan_mm2","feed_moment_mm",
                "victim_exposure_mm","exit_conflict_mm","chord_pickup_nH","uncancelled_nH")
        deltas = {k:round(other["estimates"][k]-chosen["estimates"][k],5)
                  for k in axes if k in other["estimates"] and k in chosen["estimates"]}
        plan["advice"] = dict(relative_to=chosen["id"],alternative=other["id"],kind=other["kind"],
                              estimate_changes=deltas,example_poses=dict(list(sorted(changes.items()))[:3]),
                              note="Inspect the whole alternative before adopting any individual pose.")
    if route_order:
        lead = next(r for r in selected if r["id"]==route_order[0])
        if lead["routing"].get("receiver_paths"):
            plan["receiver_paths"] = lead["routing"]["receiver_paths"]
            if "advice" in plan:
                alternative = other["routing"]["receiver_paths"]
                plan["advice"]["receiver_paths"] = plan["receiver_paths"]
                plan["advice"]["receiver_change"] = {
                    name: compare_levels(info["signed_nH"],alternative[name]["signed_nH"])
                    for name,info in plan["receiver_paths"].items()}
                plan["advice"]["note"] = (
                    "Compare the indicated drive and sensing legs. Try changing their relative "
                    "orientation or the return path. Keep the control and verify routed pickup, "
                    "shared drop, loss and receiver capacitance before choosing.")
            plan["scope"] += (" Signed terminal-chord estimates use two quadratures. "
                              "Check actual returns, capacitive transfer and pickup after routing.")
    if route_order and lead["routing"].get("preview"):
        plan["verify_pair"]=route_order[:2]
        if "advice" in plan:
            plan["advice"]["provisional"]={
                k:{axis:r["estimates"].get(axis) for axis in ("preview_pickup_nH","preview_rise_K",
                   "drive_fan_mm2","feed_moment_mm")}
                for k,r in (("original",lead),("alternative",other))}
            def ranges(r):
                info=r["routing"]["preview"]
                return dict(rise_K=info.get("rise_K",[]),
                            signed_nH={key:[q["nH"] for q in samples]
                                       for key,samples in info["ports"].items()},
                            holds=info["holds"])
            plan["advice"]["grid_samples"]=[ranges(lead),ranges(other)]
            plan["advice"]["verification"]=(
                "Compare signed grid samples in original then alternative order. Hold missing, overlapping "
                "or polarity-unstable estimates. Route both. Compare actual returns and heat spreading. "
                "Use matched field extraction for pickup. Missing estimates are unknown.")
    return plan
