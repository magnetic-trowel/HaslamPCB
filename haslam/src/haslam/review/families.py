# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply identical copper opportunities and compare physical descendants."""
from contextlib import redirect_stdout
from io import StringIO
import json
from hashlib import sha256
from pathlib import Path

from .alternatives_brief import _columns, _indices
from .summary import digest


def stage(manifest, spec, destination, shared, run):
    """Use the normal single-board entry point, with isolated outputs per parent."""
    if not isinstance(spec, dict) or len(spec)<2 or not all(
            isinstance(k,str) and k.strip() and isinstance(v,str) and v for k,v in spec.items()):
        raise ValueError("supply at least two family IDs mapped to routed parent filenames")
    paths={k:(manifest.parent/v).resolve(strict=True) for k,v in spec.items()}
    hashes={k:sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}
    if len(set(hashes.values()))!=len(paths):
        raise ValueError("collapse identical board files before comparing families")
    destination.mkdir(parents=True,exist_ok=True)
    if any(destination.iterdir()):
        raise ValueError("use an empty staging directory")
    records={}
    for i,(key,path) in enumerate(paths.items()):
        folder=destination/str(i)
        output=StringIO()
        row=records[key]=dict(parent_sha256=hashes[key],folder=str(i),status="held")
        try:
            with redirect_stdout(output):
                code=run([str(path),"--assist","--stage",str(folder),*shared])
            data=json.loads(output.getvalue())
            if not isinstance(data,dict) or data.get("parent_sha256")!=hashes[key]:
                raise ValueError("no matching parent report")
            row.update(status="held" if code or data.get("holds") else data["status"],
                       trials=[t["role"] for t in data["trials"]],batch_sha256=digest(data),
                       holds=data.get("holds",{}))
        except (OSError,ValueError,KeyError,TypeError,SystemExit) as exc:
            row["failure"]=str(exc)
    if any(sha256(p.read_bytes()).hexdigest()!=hashes[k] for k,p in paths.items()):
        raise ValueError("parent changed during staging")
    result=dict(schema="haslam.review.families/1",parents=records,
                step="Preserve all parents. Refill and independently check every copy before comparison.")
    with (destination/"families.json").open("x",encoding="utf8") as f:
        json.dump(result,f,allow_nan=False,indent=2)
    return result


def _block(holds):
    """Localize only known magnetic failures. Unknown evidence fails closed."""
    if set(holds)-{"paired","missing"}:
        return True
    for errors in holds.get("paired",{}).values():
        if not errors or any(not e.startswith("coupling polarity reversed on ") for e in errors):
            return True
    return any(not k.startswith("copper_partial_nH/") for k in holds.get("missing",[]))


def feedback(report,spec):
    """Keep routed parents, measure edits against their own parent and the shared draft."""
    from .selection import order_axes
    if not isinstance(spec,dict) or set(spec)-{"draft","groups","roles"} or not {"draft","groups"}<=set(spec):
        raise ValueError("identify the shared draft and groups explicitly")
    groups=spec["groups"]
    base=spec["draft"]
    names=report["order"]
    if not isinstance(groups,dict) or not groups or not all(
            isinstance(children,list) and all(isinstance(n,str) for n in children)
            for children in groups.values()):
        raise ValueError("map each routed parent ID to its list of edits")
    flat=[n for p,children in groups.items() for n in [p,*children]]
    if sorted(flat)!=sorted(names) or base not in groups:
        raise ValueError("name each layout exactly once and include the draft as a parent")
    roles=spec.get("roles",{})
    children=set(names)-set(groups)
    if (not isinstance(roles,dict) or set(roles)-children or
            any(not isinstance(v,str) or not v.strip() for v in roles.values()) or
            any(len(seq)!=len(set(seq)) for seq in
                ([roles[c] for c in copies if c in roles] for copies in groups.values()))):
        raise ValueError("each named edit role must be unique within its parent")
    result=dict(draft=base,retain=list(names),parents=groups,diagnostic_only=bool(report["holds"]),
                scope="Routed feedback for the next trial. Keep all families. A held report cannot select a board.")
    audit=report.get("verification")
    fine=report.get("refined_subset")
    if not audit or not fine or set(names)!=set(fine["order"]):
        return dict(result,blocked="verify all layouts on common grids")
    if (digest(fine)!=audit["refinement_sha256"] or fine["board_sha256"]!=report["board_sha256"]
            or audit["boards"]!=report["board_sha256"]):
        raise ValueError("unmatched refinement evidence")
    if set(report["holds"])-{"verification"} or _block(fine["holds"]):
        return dict(result,blocked="resolve input or field holds")
    if bool(fine["holds"] or audit["conflicts"])!=bool(report["holds"]):
        raise ValueError("inconsistent refinement status")
    ordinary=_columns(report["measurements"],_indices(names,report["board_sha256"]))
    charge=report["charge"]
    index=_indices(charge["order"],names)
    electric={s:_columns(v["axes"],index) for s,v in charge["sources"].items()}
    excluded=set(audit["conflicts"]) if not fine["holds"] else set()
    if fine["holds"]:
        excluded.update(k for k in ordinary if k.startswith(("drive_copper_","copper_partial_")))
    if any(k.startswith(("drive_copper_","copper_partial_")) for k in excluded):
        excluded.update(k for k in ordinary if k.startswith(("drive_copper_","copper_partial_")))
    for axes in electric.values():
        for k in excluded:
            axes.pop(k,None)
    for k in excluded:
        ordinary.pop(k,None)
    bands={}
    plan=order_axes(dict(report,baseline=base),ordinary,electric,[report,fine],set(names),bands)
    result.update(withheld=sorted(excluded),unmeasured=plan["unmeasured"])
    if not bands:
        return dict(result,blocked="no complete routed axes")
    def compare(a,b):
        return dict(lower=[k for k,t in bands.items() if t[b][1]<t[a][0]],
                    higher=[k for k,t in bands.items() if t[b][0]>t[a][1]])
    result["vs_draft"]={p:compare(base,p) for p in groups if p!=base}
    result["vs_parent"]={c:compare(p,c) for p,children in groups.items() for c in children}
    # A placement that looks worse before copper may win after the same
    # operation. Require disjoint matched bands in both comparisons.
    anchors={roles[c]:c for c in groups[base] if c in roles}
    reversals={}
    for p,copies in groups.items():
        if p==base:
            continue
        before=result["vs_draft"][p]
        for c in copies:
            if c not in roles or roles[c] not in anchors:
                continue
            anchor=anchors[roles[c]]
            after=compare(anchor,c)
            flipped=sorted(set(before["lower"])&set(after["higher"]) |
                           set(before["higher"])&set(after["lower"]))
            if flipped:
                reversals[c]=dict(against=anchor,axes=flipped)
    result["placement_reversals"]=reversals
    result["choices"]=choices(bands,base,bool(report["holds"] or excluded or plan["unmeasured"]))
    result["check_first"]=result["choices"]["inspect"]["layout"]
    result["specialists"]=plan["alternatives"]
    return result


def dc_recheck(path,report,manifest,groups=None):
    """Separate common-pitch DC probes on saved and precision-sensitive fills."""
    from .dc import Snapshot
    from .charge import issues
    from math import isfinite
    from shapely.errors import GEOSException
    # Electrical identity, native status and all earlier holds remain unchanged.
    p=manifest.get("pitch_mm")
    if type(p) not in (int,float) or not isfinite(p) or p<=0 or not manifest.get("loads"):
        return dict(blocked="provide explicit common pitch and loads")
    holds=report["holds"]
    if set(holds)-{"paired","charge","verification","copper","fill_precision","missing"}:
        return dict(blocked="check original geometry")
    if _block({k:v for k,v in holds.items() if k in ("paired","missing")}):
        return dict(blocked="resolve paired evidence first")
    rows={}
    for name,file in manifest["boards"].items():
        snap=Snapshot(path.parent/Path(file))
        if snap.saved.board_sha256!=report["board_sha256"][name]:
            raise ValueError("board changed before DC comparison")
        if name in manifest.get("refill_records",{}):
            snap=snap.with_refill(manifest["refill_records"][name])
        if (set(issues(snap))-{"fill_precision"} or
                any("error" in x for x in snap.connectivity.get("fill_precision",[]))):
            return dict(blocked="check saved copper",layout=name)
        try:
            rows[name]=dc_bands(snap,manifest["loads"],(p,p/2),preview=groups is not None)
        except (ArithmeticError,ValueError,GEOSException) as exc:
            return dict(blocked=str(exc),layout=name)
    if len(rows)<2:
        return dict(blocked="need distinct alternatives")
    candidates=[name for name,r in rows.items() if all(r["loss_W"][1]<q["loss_W"][0]
                for k,q in rows.items() if k!=name)]
    extra={}
    if groups is not None:
        extra["dc_choices"]=choices({k:{n:r[k] for n,r in rows.items()}
            for k in ("loss_W","drop_V","j_eff_A_mm2")},groups["draft"],True)
    return dict(**extra,pitch_mm=[p,p/2],by_layout=rows,isolated_minimum=candidates[0] if candidates else None,
                scope="DC follow-up only. Includes overlay sensitivity. No global decision, "
                      "native pass, AC, thermal or coupling approval.")


def dc_bands(snap,loads,levels,*,preview=False):
    from .fill_precision import measure
    from math import isfinite
    totals=[]
    peaks={"drop_V":[0.,0.],"j_eff_A_mm2":[0.,0.]} if preview else {}
    for pitch in levels:
        lo=hi=0.
        for net,amps in loads.items():
            data=[snap.solve(net,amps,pitch=pitch)]
            if net in snap.grid_variants:
                data.append(measure(snap,net,amps,pitch,None))
            values=[row.get("loss_W") for row in data]
            if any(row.get("error") for row in data) or any(
                    type(x) not in (int,float) or not isfinite(x) or x<0 for x in values):
                raise ValueError("unresolved DC or overlay on "+net)
            for key,interval in peaks.items():
                metric=[r.get(key) for r in data]
                if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in metric):
                    raise ValueError("unresolved "+key+" on "+net)
                interval[0]=max(interval[0],min(metric))
                interval[1]=max(interval[1],max(metric))
            lo+=min(values)
            hi+=max(values)
        totals.extend([lo,hi])
    return dict(**peaks,loss_W=[min(totals),max(totals)],overlay=sorted(set(loads)&set(snap.grid_variants)))


def choices(bands, draft, held=False):
    """Conservative partial order. Overlapping bands never imply equality."""
    if not bands:
        raise ValueError("need at least one matched objective")
    axes=sorted(bands)
    names=sorted(bands[axes[0]])
    if draft not in names or any(set(row)!=set(names) for row in bands.values()):
        raise ValueError("incomplete objectives")
    def better(a,b):
        return [key for key in axes if bands[key][a][1]<bands[key][b][0]]
    def dominates(a,b):
        return bool(better(a,b)) and all(bands[k][a][1]<=bands[k][b][0] for k in axes)
    front=[b for b in names if not any(dominates(a,b) for a in names)]
    # End-point ranks penalize only resolved differences. Repeated loads
    # on one physical axis should not outvote all the other families.
    def rank(n):
        worst={}
        for key,t in bands.items():
            family="electric" if key.startswith("(") else key.partition("/")[0]
            worse=sum(t[m][1]<t[n][0] for m in front)
            worst[family]=max(worst.get(family,0),worse)
        return max(worst.values()),sum(worst.values())
    score=min(map(rank,front))
    tied=[n for n in front if rank(n)==score]
    first=draft if draft in tied else tied[0]
    def explain(n,base):
        gains=better(n,base)
        costs=better(base,n)
        return dict(layout=n,against=base,lower=gains,higher=costs,
                    uncertain=[k for k in axes if k not in gains+costs])
    # Offer a compact cover of the distinct, supported improvements.
    # Keep the entire set addressable, including every unresolved tie.
    best={n:{k for k in better(n,first) if all(
        bands[k][m][1]>=bands[k][n][0] for m in front)} for n in front}
    left=set().union(*best.values())
    alternatives=[]
    while left:
        n=min(front,key=lambda m:(-len(best[m]&left),rank(m),m))
        alternatives.append(explain(n,first))
        left-=best[n]
    return dict(inspect=explain(first,draft),tied=tied,alternatives=alternatives,
                frontier=front,diagnostic_only=held,
                scope="Minimize reported risks only. Worst separated family rank then total. "
                      "Ties prefer draft then ID. Retain all drawings. No fabrication approval.")


def preview(path,manifest,spec):
    """Screen every saved branch before spending on joined field refinement."""
    from .portfolio import evaluate
    from .charge import issues
    from .dc import Snapshot
    from shapely.errors import GEOSException
    if not isinstance(manifest,dict):
        raise ValueError("expected portfolio object")
    inputs=dict(manifest)
    inputs.pop("verify_axes",None)
    ctx=evaluate(inputs,manifest=path,preflight=True)
    names=list(ctx["board_sha256"])
    mapping=feedback(dict(order=names,holds=ctx["holds"]),spec)
    groups=mapping["parents"]
    result=dict(schema="haslam.review.copper-preview/1",board_sha256=ctx["board_sha256"],
                case_sha256=digest(dict(portfolio=manifest,groups=spec)),holds=ctx["holds"],
                retain=names,by_layout={},untried=[p for p,v in groups.items() if not v],
                scope="Single common pitch including fill overlays. Schedule only. "
                      "Check saved copper, native DRC, cooling, coupling and magnetic fields separately.")
    if result["holds"]:
        return result
    pitch=inputs.get("pitch_mm",.125)
    for name,file in inputs["boards"].items():
        snap=Snapshot(path.parent/file)
        if snap.saved.board_sha256!=ctx["board_sha256"][name]:
            raise ValueError("board changed after context check")
        if name in inputs.get("refill_records",{}):
            snap=snap.with_refill(inputs["refill_records"][name])
        problems=issues(snap)
        if (set(problems)-{"fill_precision"} or
                any("error" in x for x in snap.connectivity.get("fill_precision",[]))):
            result["holds"][name]=problems
            continue
        try:
            result["by_layout"][name]=dc_bands(snap,inputs["loads"],[pitch],preview=True)
        except (ArithmeticError,ValueError,GEOSException) as exc:
            result["holds"][name]=str(exc)
    if result["holds"]:
        return result
    rows=result["by_layout"]
    bands={k:{n:rows[n][k] for n in names} for k in ("loss_W","drop_V","j_eff_A_mm2")}
    result["pitch_mm"]=pitch
    result["queue"]=choices(bands,spec["draft"],True)
    result["family_first"]={p:choices({k:{n:v[n] for n in [p,*children]}
                             for k,v in bands.items()},p,True)["inspect"]["layout"]
                             for p,children in groups.items()}
    # A DC screen cannot value electric isolation. Carry the guarded edit
    # from each parent forward even if strictly dominated on DC alone.
    guarded=[n for n,role in spec.get("roles",{}).items() if role=="guarded"]
    result["compare_next"]=list(dict.fromkeys([spec["draft"],*result["family_first"].values(),*guarded,
                                              *result["queue"]["frontier"]]))
    return result


def isolate(report,spec,manifest,sources,rerun):
    """One fresh subexperiment after a layout-specific hold. No global promotion."""
    from .alternatives_brief import brief
    if digest(dict(portfolio=manifest,sources=sources))!=report["case_sha256"]:
        raise ValueError("changed portfolio or electric scenario")
    original=feedback(report,spec)
    hold=report["holds"]
    result=dict(original=original)
    if not hold:
        return result
    # Only explicit layout-local causes qualify. A group-wide disagreement
    # cannot be repaired by eliminating an inconvenient layout.
    blocked=set(hold.get("copper",{}))|set(hold.get("paired",{}))
    if not blocked:
        return result
    names=set(report["order"])
    if not blocked<=names:
        raise ValueError("unknown held layout")
    groups={p:[n for n in copies if n not in blocked]
            for p,copies in spec["groups"].items() if p not in blocked}
    clean={n for p,copies in groups.items() for n in [p,*copies]}
    if spec["draft"] not in groups or len(clean)<2:
        return result
    sub=dict(manifest)
    for field in ("boards","routes","proposals","refill_records"):
        if field in sub:
            sub[field]={n:v for n,v in sub[field].items() if n in clean}
            if not sub[field]:
                del sub[field]
    if set(sub.get("boards",{}))!=clean:
        raise ValueError("unmatched subexperiment boards")
    narrower=dict(groups=groups,draft=spec["draft"],roles={
        k:v for k,v in spec.get("roles",{}).items() if k in clean})
    extra=rerun(sub)
    if (extra["board_sha256"]!={n:report["board_sha256"][n] for n in clean}
            or digest(dict(portfolio=sub,sources=sources))!=extra["case_sha256"]):
        raise ValueError("changed family or operating point on rerun")
    brief(extra)
    result.update(recheck=extra,subgroups=narrower,recheck_digest=digest(extra),feedback=feedback(extra,narrower),excluded=sorted(names-clean),
                  scope="Separate comparison of unaffected copies only. Keep original holds and all designs.")
    return result
