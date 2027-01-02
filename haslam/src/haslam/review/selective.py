# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-run comparable finalist portfolios without editing or implying certification."""
from .summary import digest


def shortlist(view,axes):
    from .alternatives_brief import _span
    if not isinstance(axes,list) or not axes or any(type(k)!=str or not k for k in axes):
        raise ValueError("verify_axes needs one or more named measurements")
    order=view["order"]
    selected={view["baseline"]}
    decisions={}
    for k in axes:
        table=view["measurements"]
        labels=order
        if k not in table:
            choices=[(src,r) for src,r in view["charge"]["sources"].items()
                     if k in r["axes"]]
            if len(choices)!=1:
                raise ValueError("missing or ambiguous verification axis: "+k)
            table=choices[0][1]["axes"]
            labels=view["charge"]["order"]
        spans={name:_span(v) for name,v in zip(labels,table[k],strict=True) if v is not None}
        if set(spans)!=set(order):
            selected.update(order)
            decisions[k]=list(order)
            continue
        # All possible minima and, for an isolated winner, every possible
        # runner-up. Resolve signed magnetic transfer on every layout:
        # even a large separation can reverse with return redistribution.
        bounds=sorted(hi for lo,hi in spans.values())
        limit=bounds[-1] if k.startswith(("mutual_","magnetic_","drive_copper_","copper_partial_")) else bounds[1]
        decisions[k]=[name for name in order if spans[name][0]<=limit]
        selected.update(decisions[k])
    return [v for v in order if v in selected],decisions


def verify(view,manifest,axes,measure):
    if not isinstance(axes,list) or not axes or any(type(k)!=str or not k for k in axes):
        raise ValueError("verify_axes needs one or more named measurements")
    if view["holds"]:
        view["verification"]={"state":"blocked","pending":view["order"]}
        return
    keys,why=shortlist(view,axes)
    spec=dict(manifest)
    for name in ("boards","routes","refill_records","proposals"):
        if name in spec:
            spec[name]={k:v for k,v in spec[name].items() if k in keys}
            if not spec[name]:
                del spec[name]
    fine=measure(spec)
    hashes={k:view["board_sha256"][k] for k in keys}
    if fine["board_sha256"]!=hashes:
        raise ValueError("drawings changed during verification")
    # Keep both screens, including contrary claims. No splicing of grids.
    def direction(doc,k):
        if doc["holds"]:
            return None
        if k in doc["measurements"]:
            return doc["only_separated_minimum"].get(k)
        matches=[r for r in doc["charge"]["sources"].values() if k in r["axes"]]
        if len(matches)!=1:
            return None
        from .alternatives_brief import _span
        order=doc["charge"]["order"]
        vals=matches[0]["axes"][k]
        if any(v is None for v in vals):
            return None
        spans=dict(zip(order,map(_span,vals),strict=True))
        return next((i for i,p in spans.items() if all(p[1]<q[0] for j,q in spans.items() if j!=i)),None)
    coarse={k:direction(view,k) for k in axes}
    refined={k:direction(fine,k) for k in axes}
    # Invalid fine evidence withdraws every leader. It does not show
    # that each previously separated quantity changed direction.
    changed=[] if fine["holds"] else [k for k in axes if coarse[k]!=refined[k]]
    audit=dict(state="held" if fine["holds"] or changed else "screen_only",
               boards=hashes,reasons=why,original=coarse,refined=refined,
               conflicts=changed,refinement_sha256=digest(fine),
               scope="Additional local grids only. Check signed pickup and heat on matched independent fields.")
    if fine["holds"]:
        audit.update(refinement_holds=fine["holds"],
                     withdrawn=[k for k,v in coarse.items() if v is not None])
    view.update(verification=audit,refined_subset=fine)
    if audit["state"]=="held":
        view.update(status="held",pending_review=view["order"],only_separated_minimum={})
        view["holds"]["verification"]=changed or ["refinement held"]
        view["charge"].update(diagnostic_only=True,only_separated_minimum={})
