# SPDX-License-Identifier: GPL-3.0-or-later
"""Compete reversible drawings without scoring length as power or deleting a concept."""
import math

from .summary import digest


GROUPS = {
    "loss": ("trace_tree_A2_squares", "distribution_squares", "tree_peak_A_per_mm"),
    "routing": ("trapped_plane_pins", "projected_crossings", "direct_obstruction_mm", "net_span_mm"),
    "loop": ("fan_mm2", "drive_mm", "compact_span_mm", "service_worst_mm", "service_total_mm"),
    "sensing": ("reference_A/", "sensitive_exposure_mm", "sensitive_span_mm"),
    "pickup": ("pickup_nH/", "sensitive_exposure_mm", "compact_span_mm"),
    "thermal": ("neighbour_W_per_mm", "tree_peak_A_per_mm"),
    "fabrication": ("projected_crossings", "net_span_mm"),
}


def priorities(value):
    if (not isinstance(value,list) or not value or
            not all(isinstance(k,str) and k in GROUPS for k in value) or len(set(value))!=len(value)):
        raise ValueError("priorities must be an ordered list of distinct groups from "+", ".join(GROUPS))
    return value


def _axes(rows):
    keys = set().union(*(r["estimates"] for r in rows))
    return {g:[a for prefix in goal for a in sorted(keys)
               if (a.startswith(prefix) if prefix.endswith("/") else a==prefix)]
            for g,goal in GROUPS.items()}


def _contenders(rows, spec):
    """Only compare complete geometry estimates. Missing physics cannot prove dominance."""
    goals = priorities(spec.get("priorities",["loss","routing"]))
    axes = _axes(rows)
    all_axes = sorted(set().union(*axes.values()))
    complete = [r for r in rows if all(r["estimates"].get(k) is not None for k in all_axes)]

    def dominates(a,b):
        x,y = a["estimates"], b["estimates"]
        return (all(x[k]<=y[k] for k in all_axes) and any(x[k]<y[k] for k in all_axes))

    front = [b for b in rows if not (b in complete and any(dominates(a,b) for a in complete))]
    tried = spec.get("tried",[])
    if not isinstance(tried,list) or any(not isinstance(k,str) or len(k)!=16 or
            set(k)-set("0123456789abcdef") for k in tried):
        raise ValueError("tried must list staged placement IDs")
    remaining = [r for r in front if r["id"] not in tried]
    pool = remaining or [r for r in rows if r["id"] not in tried]
    groups = list(dict.fromkeys([*goals,"routing","loss","pickup","sensing","thermal","loop","fabrication"]))
    order = list(dict.fromkeys(k for group in groups for k in axes[group]))

    def rank(r):
        return tuple(math.inf if r["estimates"].get(k) is None else r["estimates"][k]
                     for k in order) + (r["id"],)

    shortlist = []
    def offer(r, why):
        if not any(c["id"]==r["id"] for c in shortlist):
            shortlist.append(dict(id=r["id"], reason=why, concepts=r["concepts"],
                                  kind=r["kind"], estimates={a:r["estimates"].get(a)
                                                            for a in order if a in r["estimates"]}))
    if pool:
        offer(min(pool,key=rank),"first available priority")
        # Preserve a different topology before spending both alternatives
        # on the same family of local movements.
        for axis in order:
            best = min((r for r in pool if r["estimates"].get(axis) is not None),
                       key=lambda r:(r["estimates"][axis],rank(r)),default=None)
            if best and best["estimates"][axis]!=shortlist[0]["estimates"].get(axis):
                offer(best,axis)
            if len(shortlist)==2:
                break
        if len(shortlist)<3:
            other = [r for r in pool if not any(r["id"]==s["id"] for s in shortlist)]
            if other:
                offer(max(other,key=lambda r:(min(_distance(r,s,rows) for s in shortlist),r["id"])),
                      "different arrangement")
    return front, dict(shortlist=shortlist,frontier_axes=all_axes,priorities=goals,
                       unavailable=[k for k in goals if not axes[k]],tried=tried)


def _distance(row, other, rows):
    """Fraction of differing package relations. Common translation is not a new idea."""
    right = next(r for r in rows if r["id"]==other["id"])
    a,b = row["place"],right["place"]
    both = sorted(a.keys() & b.keys())
    # Order and orientation, not reference names or absolute distance.
    score = sum(a[n][2]!=b[n][2] for n in both)
    for i,n in enumerate(both):
        for p in both[:i]:
            for d in (0,1):
                score += (a[n][d]<a[p][d])!=(b[n][d]<b[p][d])
    return (score+len(a.keys()^b.keys()))/max(1,len(a.keys()|b.keys())**2)


def _exit_trial(meta, audit, rows):
    # Do not require a native open to have appeared in a projected Pareto
    # display. A real failed attempt supplies information the proxy lacked.
    candidates = {r["id"]:r for r in rows if r["id"] not in meta["tried"]}
    evidence = []
    for test in audit.values():
        trial = test.get("service",{})
        change = trial.get("exit_change",{})
        if (not trial.get("ready") or trial.get("parent") not in meta["tried"]
                or trial.get("id") not in candidates or not change.get("cleared")
                or change.get("crowded")):
            continue
        evidence.append((trial,change))
    if not evidence:
        return
    trial,delta = min(evidence,key=lambda v:(-len(v[1]["cleared"]),v[0]["id"]))
    row = candidates[trial["id"]]
    axes = meta["frontier_axes"]
    suggestion = dict(id=row["id"],reason="clears a blocked exit on a previously open net",
                      concepts=row["concepts"],kind=row["kind"],witness=delta,
                      estimates={a:row["estimates"][a] for a in axes if a in row["estimates"]})
    meta["shortlist"] = [suggestion,*[r for r in meta["shortlist"] if r["id"]!=row["id"]][:2]]


def compete(snapshot, spec, *, loads, checks, intent):
    from .layout_search import propose
    entries = spec.get("concepts",{})
    if (not isinstance(entries,dict) or set(entries)&{"original","automatic"} or
            any(not k or not isinstance(v,dict) or not v for k,v in entries.items())):
        raise ValueError("concepts must map distinct labels to nonempty pose maps")
    if "escape" in spec:
        raise ValueError("reserve a path separately after comparing the drawings")
    base = {k:v for k,v in spec.items() if k not in ("concepts","priorities","requested","tried","pickup","service")}
    if "service" in spec and not isinstance(spec["service"],dict):
        raise ValueError("service must be an object")
    given = spec.get("requested",{})
    if not isinstance(given,dict):
        raise ValueError("requested must be a pose map")
    # One independent seed competes with every model family. Use the
    # same seed to avoid accidental algorithm-level variation by label.
    jobs = ([("original",given)] if given else [])+sorted(entries.items())+[("automatic",{})]
    results, unique, audit = [], {}, {}
    for label,poses in jobs:
        plan = propose(snapshot,dict(base,requested=poses),loads=loads,checks=checks,
                       intent=intent, competition=True,service=spec.get('service'),
                       tried=spec.get("tried",[]))
        if intent is not None:
            from .intent import screen_placement
            screen_placement(snapshot,intent,plan)
        results.append(plan)
        audit[label] = dict(source_sha256=digest(poses),reason=plan.get("reason"),
                            conflicts=plan["conflicts"],ids=[r["id"] for r in plan["alternatives"]],
                            rejected=plan.get("intent_rejections",[]))
        trial = plan.get("service")
        if trial is not None:
            if trial.get("ready") and trial["id"] not in audit[label]["ids"]:
                trial.update(ready=False,reason="rejected in declared access recheck")
            audit[label]["service"] = trial
        for r in plan["alternatives"]:
            item = unique.setdefault(r["id"],r)
            if item["place"]!=r["place"]:
                raise ValueError("placement ID collision")
            item.setdefault("concepts",[]).append(label)
    result = results[0]
    result.pop("service",None)
    rows = result["alternatives"] = list(unique.values())
    result["concept_audit"] = audit
    if rows:
        result.pop("reason",None)
    from .layout_pickup import annotate
    loops = checks.get("loops",{})
    tests = sorted({k for k,r in loops.items() if r.get("receiver")} |
                   ({spec["pickup"]} if "pickup" in spec else set()))
    for k in tests:
        annotate(snapshot,result,k,checks,intent,local=True)
        for row in rows:
            hint = row["routing"]
            details = hint.pop("pickup")
            hint.setdefault("coupling",{})[k] = details
            row["estimates"]["pickup_nH/"+k] = (details["magnitude_span_nH"][-1]
                                                  if details["status"]=="projection" else None)
    front, meta = _contenders(rows,spec)
    if (spec.get("exit_capacity") or spec.get("route_trials")) and rows:
        from .exit_capacity import plan as exit_plan
        result["exit_plan"] = exit_plan(rows,spec.get("tried",[]))
    _exit_trial(meta,audit,rows)
    result.update(frontier=front,**meta)
    chosen = [s["id"] for s in meta["shortlist"]]
    rows.sort(key=lambda r:chosen.index(r["id"]) if r["id"] in chosen else len(chosen))
    result["estimates_only"] += (
        " Crossings use straight chords of independent trees. Sheet current is a rule-width "
        "trace estimate. Reference transfer uses an unbounded unit sheet. Source proximity "
        "is not temperature. Compare both routing orders and both pickup quadratures. "
        "An unresolved projection is not zero. No drawing is electrically verified.")
    return result
