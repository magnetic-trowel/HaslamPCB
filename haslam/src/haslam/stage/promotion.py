# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conservative Pareto promotion with targeted grid sensitivity checks."""
from itertools import combinations
import math


def box(samples):
    # Empirical discretization envelope, not a rigorous error bound.
    a,b=samples[-2:]
    if not a or any(r.keys()!=b.keys() for r in samples) or any(not math.isfinite(v) or (v<0 and not k.startswith("converter."))
                                            for row in samples for k,v in row.items()):
        raise ValueError("invalid or incomparable refinement")
    return {k:(max(-math.inf if k.startswith("converter.") else 0,b[k]-abs(a[k]-b[k])),b[k]+abs(a[k]-b[k])) for k in b}


def dominates(a,b):
    return (a.keys()==b.keys() and all(a[k][1]<=b[k][0] for k in a)
            and any(a[k][1]<b[k][0] for k in a))


def ambiguous(a,b):
    # A change of membership is possible only if one direction of
    # dominance is still plausible and neither direction is resolved.
    def possible(x,y):
        return all(x[k][0]<=y[k][1] for k in x) and any(x[k][0]<y[k][1] for k in x)
    return (a.keys()==b.keys() and not dominates(a,b) and not dominates(b,a)
            and (possible(a,b) or possible(b,a)))


def decide(samples,refine):
    bounds={k:box(v) for k,v in samples.items()}
    refined={}
    while True:
        pairs=[(a,b) for a,b in combinations(bounds,2) if ambiguous(bounds[a],bounds[b])]
        pending=sorted({k for pair in pairs for k in pair}-refined.keys())
        if not pending:
            break
        for k in pending:
            refined[k]=refine(k)
            bounds[k]=box([samples[k][-1],refined[k]])
    return dict(front=[k for k,b in bounds.items() if not any(dominates(a,b) for a in bounds.values())],
                bounds=bounds,refined=refined,unresolved=pairs)


PICKUP="pickup.peak"


def directions(rows):
    from .selection import directions as select
    return select(rows)


def trend(series):
    d=[abs(a-b) for a,b in zip(series,series[1:])]
    if not any(d):
        return "unchanged"
    if len(d)<2:
        return "insufficient"
    if any(b>=a for a,b in zip(d,d[1:])):
        return "noncontracting"
    return "contracting"


def contenders(bounds,axis):
    """A coarse low score is not a win when intervals still touch."""
    rows={k:r[axis] for k,r in bounds.items() if axis in r}
    if not rows:
        return set()
    limit=min(b for _,b in rows.values())
    return {k for k,(a,b) in rows.items() if a<=limit and a!=b}


def challenge(values):
    """Compare successive excursions and a genuinely held-out final sample."""
    diffs=[b-a for a,b in zip(values,values[1:])]
    reversal=any(a*b<0 for a,b in zip(diffs,diffs[1:]))
    previous=values[:-1]
    margin=max((abs(x) for x in diffs[:-1]),default=0.)
    held=len(previous)>=2 and min(previous)-margin<=values[-1]<=max(previous)+margin
    return dict(held_out=held,reversal=reversal,trend=trend(values))


def overshoot_pairs(ev):
    """Compare the same excitation on board and cell grids without changing ranking."""
    import math
    pairs=[]
    for cell in ev.get("cells",[]):
        source=cell.get("source")
        window=cell.get("window") or {}
        refined=(cell.get("overshoot_V") or {}).get("corners")
        if not source or cell.get("state")!="ok" or not window.get("refined") or not refined:
            continue
        matches=[o for o in ev["observations"] if o["id"]=="overshoot.peak"
                 and (o.get("scope") or {}).get("source")==source and not o.get("open")]
        if len(matches)!=1:
            continue
        coarse=matches[0]["values"]
        if len(coarse)!=len(refined) or not all(
                x is not None and math.isfinite(x) and x>=0 for v in (coarse,refined) for x in v):
            continue
        pairs.append(dict(source=source,board_V=coarse,cell_V=refined,
                          corrected=window.get("corrected",False),pitch_mm=window["pitch"]))
    return pairs


def reliable(samples,refine,confirm,shift=None,*,phase_probe=None):
    """Retain all observed pickup excursions, even after apparent contraction."""
    present=set().union(*(rows[0].keys() for rows in samples.values()))
    # Every axis used to discard a board must survive the same challenge.
    # Geometry-only axes cost no additional solve and should stay invariant.
    monitored=sorted(present)
    def envelope(rows):
        b=box(rows)
        for axis in monitored:
            if axis not in b:
                continue
            pairs=[box([x,y])[axis] for x,y in zip(rows,rows[1:])]
            b[axis]=(min(x for x,y in pairs),max(y for x,y in pairs))
        return b
    bounds={k:envelope(v) for k,v in samples.items()}
    def upper():
        return {k:{x:v[1] for x,v in b.items()} for k,b in bounds.items()}
    refined={}
    confirmed={}
    def series(k):
        return samples[k]+[d[k] for d in (refined,confirmed) if k in d]
    while True:
        pairs=[(a,b) for a,b in combinations(bounds,2) if ambiguous(bounds[a],bounds[b])]
        pending={k for pair in pairs for k in pair}
        # A separated coarse pair can also reverse. Before any elimination,
        # challenge both the apparent winner and the candidate it could evict.
        pruning={k for a,b in combinations(bounds,2)
                 if dominates(bounds[a],bounds[b]) or dominates(bounds[b],bounds[a])
                 for k in (a,b)}
        pending.update(pruning)
        contested=contenders(bounds,"loop_nH")|contenders(bounds,"loss.copper")
        for axis in monitored:
            if axis.startswith("converter."):
                contested.update(contenders(bounds,axis))
        pending.update(contested)
        # Refine the endpoints of the pickup contest regardless of dominance
        # in unrelated axes. Also catch intervals that include a spurious null.
        noisy=[k for k,b in bounds.items() if PICKUP in b]
        if noisy:
            leader=min(noisy,key=lambda k:(bounds[k][PICKUP][1],k))
            compromise=directions(upper()).get("loss.copper+pickup.peak+loop_nH",leader)
            pending.update((leader,compromise))
            pending.update(k for k in noisy if bounds[k][PICKUP][0]==0)
        todo=sorted(pending-refined.keys())
        if todo:
            for k in todo:
                refined[k]=refine(k)
                bounds[k]=envelope(series(k))
            continue
        more=[k for k in noisy if k in refined and k not in confirmed and
              (k in (leader,compromise) or bounds[k][PICKUP][0]==0 or
               (bounds[k][PICKUP][0]<=bounds[leader][PICKUP][1] and
                trend([s[PICKUP] for s in series(k)])=="noncontracting"))]
        more=set(more)|{k for k in contested|pruning if k not in confirmed}
        if not more:
            break
        for k in sorted(more):
            confirmed[k]=confirm(k)
            bounds[k]=envelope(series(k))
    checks={k:{a:challenge([v[a] for v in series(k)])
               for a in monitored if a in bounds[k]} for k in confirmed}
    # An escaped holdout invalidates the dominance certificate for both
    # directions. A failed design can neither evict another nor be evicted.
    unstable={k for k,cases in checks.items() if any(not r["held_out"] for r in cases.values())}
    # Challenge only unresolved leaders whose last refinements oscillate
    # or fail to contract. A shifted sample may widen, never narrow a bound.
    shifted={}
    if shift is not None:
        for k,cases in checks.items():
            axes=[axis for axis,c in cases.items() if (c["reversal"] or c["trend"]=="noncontracting")
                  and any(j!=k and b[axis][0]<=bounds[k][axis][1] and
                          bounds[k][axis][0]<=b[axis][1] for j,b in bounds.items())]
            if not axes:
                continue
            probe=shift(k)
            extra=box([confirmed[k],probe])
            shifted[k]=dict(axes=axes,values=probe)
            for axis,(a,b) in extra.items():
                lo,hi=bounds[k][axis]
                if not lo<=probe[axis]<=hi:
                    unstable.add(k)
                bounds[k][axis]=min(lo,a),max(hi,b)
        pairs=[(a,b) for a,b in combinations(bounds,2) if ambiguous(bounds[a],bounds[b])]
    # A diagonal grid translation can preserve an accidental cancellation
    # on a diagonal trace. Challenge that symmetry one coordinate at a time.
    phases={}
    if phase_probe is not None:
        for k,cases in checks.items():
            case=cases.get(PICKUP)
            if not case:
                continue
            lo,hi=bounds[k][PICKUP]
            if lo>0 and case["held_out"] and not case["reversal"] and case["trend"]=="contracting":
                continue
            points=[confirmed[k]]
            for phase in ((.5,0),(0,.5),(.5,.5)):
                point=phase_probe(k,phase)
                if point.keys()!=confirmed[k].keys():
                    raise ValueError("inconsistent phase coverage")
                box([confirmed[k],point])
                points.append(point)
            escaped=[]
            for axis in points[0]:
                values=[p[axis] for p in points]
                span=max(values)-min(values)
                lower,ceiling=bounds[k][axis]
                if min(values)<lower or max(values)>ceiling:
                    escaped.append(axis)
                    unstable.add(k)
                floor=-math.inf if axis.startswith("converter.") else 0.
                bounds[k][axis]=(max(floor,min(lower,min(values)-span)),max(ceiling,max(values)+span))
            readings=[p[PICKUP] for p in points]
            phases[k]=dict(peak_V=readings,spread_V=max(readings)-min(readings),
                           held_out=PICKUP not in escaped,escaped=sorted(escaped),samples=points[1:])
        pairs=[(a,b) for a,b in combinations(bounds,2) if ambiguous(bounds[a],bounds[b])]
    witnesses={k:[j for j,a in bounds.items() if j in confirmed and j not in unstable
                  and dominates(a,b)] for k,b in bounds.items() if k in confirmed and k not in unstable}
    front=[k for k in bounds if not witnesses.get(k)]
    scores=upper()
    return dict(front=front,bounds=bounds,refined=refined,confirmed=confirmed,unresolved=pairs,
                directions=directions({k:scores[k] for k in front}),
                grid_policy="all-axes/2",mesh_checks=checks,monitored_axes=monitored,
                unstable=sorted(unstable),shifted=shifted,phase_checks=phases,
                eliminated_by={k:v for k,v in witnesses.items() if v},
                pickup_trend={k:trend([s[PICKUP] for s in series(k)]) for k in noisy})


def apply_limits(result,failures):
    """Disqualify only explicit interface violations and restore their challengers."""
    if not failures:
        return
    result["unconstrained_front"]=result["front"]
    result["interface_failures"]=failures
    witnesses={k:[j for j in rows if j not in failures]
               for k,rows in result["eliminated_by"].items() if k not in failures}
    result["eliminated_by"]={k:v for k,v in witnesses.items() if v}
    result["front"]=[k for k in result["bounds"] if k not in failures and not witnesses.get(k)]
    if not result["front"]:
        raise ValueError("no finalist satisfies declared host interface limits")
    result["directions"]=directions({k:{x:v[1] for x,v in result["bounds"][k].items()}
                                     for k in result["front"]})


def certify(root,records):
    from haslam.excite.evaluate import evaluate
    from haslam.route.critical_recheck import fills_of
    from haslam.physics.coverage import verified
    from .population import objectives,save
    from . import assurance,dispatch,host_models,routed_feedback as feedback
    live={r["tag"]:r for r in records if r.get("axes") and r["retained"] and
          r["mechanical"]["clear"] and not r["opens"] and not r["errors"]}
    if not live:
        result=dict(front=[],representative=None,clean=False,samples={},refined={},bounds={},unresolved=[])
        result["assurance"]=assurance.record(root,records,result)
        save(root/"promotion.json",result)
        return result
    facts=None
    receipts={}
    interface_failures={}
    refills={}
    transfers={}
    overshoots={}
    from functools import lru_cache
    @lru_cache(maxsize=None)
    def solve(tag,pitch,phase=(0,0)):
        nonlocal facts
        p=root/tag/"out.kicad_pcb"
        if dispatch.digest(p)!=live[tag]["output"]:
            raise ValueError("changed finalist")
        b=dispatch.load(p)
        power={n for c in dispatch.recognize(b) for n in c["nets"].values()}
        if tag not in refills:
            refills[tag]=fills_of(p)
        fills=refills[tag]
        from . import evidence
        components=evidence.inputs(root,p)
        from haslam.excite.evaluate import board_window
        window=tuple(v+pitch*d for v,d in zip(board_window(b),phase*2))
        ev=evaluate(str(p),signed=pitch<=.24,window=window,controller_evidence=components,pitch=pitch,cell_pitch=pitch/2,nsub=2,n_corners=2,
                    fills=fills,log=lambda *_:None)
        evidence.receipt(ev,components)
        if not verified(ev) or ev["open_cells"] or ev["dc_open_rails"] or not ev["total"]["complete"]:
            raise ValueError("incomplete finalist")
        stamp=sorted((o["subject"],o["name"],str(o["typ"]),str(o.get("lo")),str(o.get("hi")))
                     for o in ev["ledger"] if o["name"] in ("I_A","V_V","f_sw_Hz","t_i_s","C_sw_F","R_on_ohm","R_sync_ohm"))
        if facts is not None and facts!=stamp:
            raise ValueError("changed excitation")
        facts=stamp
        level=str(pitch) if phase==(0,0) else f"{pitch}:{phase}"
        receipts.setdefault(tag,{})[level]=ev["capabilities"]
        overshoots.setdefault(tag,{})[level]=overshoot_pairs(ev)
        if pitch<=.24:
            transfers.setdefault(tag,{})[level]=[dict(scope=o["scope"],transfer=o.get("transfer"))
                for o in ev["observations"] if o["id"]==PICKUP]
        axes=host_models.measure(root,p,fills,pitch=pitch)
        if axes and phase==(0,0):
            import json
            deck=json.loads((root/"power-model.json").read_text())
            if "interface" in deck:
                mesh=host_models.mesh_dependent(deck)
                file="coupled.json" if not mesh or pitch==.24 else f"coupled-{pitch}.json"
                record=host_models.read_receipt(root/tag/file,deck)
                if not record:
                    raise ValueError("missing interface evidence")
                if record["proof"]["interface"]["limits_ok"] is False:
                    interface_failures.setdefault(tag,[]).append(level)
        return dict(objectives(ev),**feedback.signals(b,power),**axes)
    samples={k:[solve(k,p) for p in assurance.BASE_PITCHES] for k in live}
    if len({frozenset(v[0]) for v in samples.values()})!=1:
        raise ValueError("inconsistent finalist coverage")
    result=reliable(samples,lambda k:solve(k,.18,(0,0)),lambda k:solve(k,.14),
                    lambda k:solve(k,.14,(.5,.5)),phase_probe=lambda k,p:solve(k,.14,p))
    result["samples"]=samples
    result["overshoot_pairs"]=overshoots
    result["coverage"]=receipts
    apply_limits(result,interface_failures)
    candidates=[dict(live[k],axes={x:v[1] for x,v in result["bounds"][k].items()}) for k in result["front"]]
    if len({frozenset(r["axes"]) for r in candidates})!=1:
        raise ValueError("inconsistent finalist coverage")
    from . import selection
    result["selection"]=selection.report(candidates)
    # The interval frontier has already been filtered by reliable(). A
    # second Pareto pass on upper bounds alone could drop overlapping
    # candidates and make the recommendation disagree with its receipt.
    result.update(representative=result["selection"]["balanced"],clean=True)
    from . import robust_return
    from .field_search import nominate
    result["field_nominee"]=nominate(result["front"],live)
    result["sensitive"]=robust_return.certify(root,result,refills,solve)
    result["signed_transfers"]=transfers
    result["assurance"]=assurance.record(root,records,result)
    save(root/"promotion.json",result)
    return result
