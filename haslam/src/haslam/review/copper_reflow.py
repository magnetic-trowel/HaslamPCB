# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen reflow entry balance on projected copper. Preserve a second choice.

Both the original and proposed attachments go through the same land model.
The optional alternative trims a proposed rail pour at the heavier land.
It never rewrites tracks, terminals, existing planes or switching copper.
"""
from collections import defaultdict
from copy import deepcopy
import math

import shapely as sh

from . import distribute as D


def _coverage(label,row):
    if not row or not row.get("complete") or not row.get("rows"):
        pending = row.get("incomplete",[]) if row else []
        reason = pending[0].get("why") if pending else "No covered two-land SMD assessment"
        return dict(available=False,scope=label,reason=reason,unresolved=len(pending))


def _properties(report):
    values = [r["entry_reflow"] for r in report["rows"]]
    nominal = max(abs(v["dt"]) for v in values)
    worst = max(v["worst_abs_dt"] for v in values)
    if not math.isfinite(nominal+worst):
        raise ValueError("unresolved reflow temperature spread")
    return dict(nominal_K=nominal,worst_K=worst,flags=len(report["warnings"]))


def _identity(row):
    return [(r["ref"],r["uuid"],r["offsets_mm"]) for r in row["rows"]]


def summary(before,after):
    """Never turn missing or unmatched evidence into a zero temperature change."""
    missing = _coverage("input",before) or _coverage("preview",after)
    if missing:
        return missing
    if (_identity(before)!=_identity(after) or before["ramp_k_s"]!=after["ramp_k_s"] or
            before["thickness_source"]!=after["thickness_source"]):
        return dict(available=False,reason="Land coverage or process assumptions changed")
    old = {r["ref"] for r in before["warnings"]}
    new = {r["ref"] for r in after["warnings"]}
    return dict(available=True,checked=after["checked"],ramp_K_per_s=after["ramp_k_s"],
                ramp_source=after["ramp_source"],before=_properties(before),after=_properties(after),
                new_flags=sorted(new-old),cleared_flags=sorted(old-new),
                scope="Maximum two-land imbalance during reflow, nominal and across material variants. "
                      "Preview only. Recheck actual fill, mask, paste and oven profile.")


def predict(view,report):
    """Return a small public change record and private details for this view."""
    from .assist import lands
    before = report.get("lands")
    if missing:=_coverage("input",before):
        return missing,None
    try:
        after = lands(view)
        result = summary(before,after)
    except (ArithmeticError,ValueError,sh.errors.GEOSException) as exc:
        return dict(available=False,reason=str(exc)),None
    return result,after if result["available"] else None


def projected(view, exposed, before):
    """Show one changed two-land attachment on the proposed copper."""
    result, after = predict(view, {"lands":before})
    if after is None:
        return result
    result["displaced_nets"] = sorted(exposed)
    # A geometric advisory may change in the opposite direction from
    # the thermal estimate. Show both, with one affected part as a witness.
    changed=[]
    for x,y in zip(before["rows"],after["rows"]):
        if x["pads"]==y["pads"]:
            continue
        old,new=(r["entry_reflow"]["worst_abs_dt"] for r in (x,y))
        changed.append((bool(y["why"]) and not x["why"],abs(new-old),x["ref"],x,y))
    result["changed_parts"]=len(changed)
    if changed:
        *_,x,y=max(changed,key=lambda r:r[:3])
        changes=[]
        for i,offset in enumerate(x["offsets_mm"]):
            w,v=([p["exits_mm"][i] for p in row["pads"]] for row in (x,y))
            if w!=v:
                changes.append(dict(offset_mm=offset,before_mm=w,after_mm=v))
        result["example"]=dict(ref=x["ref"],changed_contours=changes,pads=[p["number"] for p in x["pads"]],
            layers=[p["layer"] for p in x["pads"]],offset_mm=x["offsets_mm"][0],
            first_exits_mm=[[p["exits_mm"][0] for p in r["pads"]] for r in (x,y)],
            worst_abs_delta_K=[r["entry_reflow"]["worst_abs_dt"] for r in (x,y)],
            advisory=[x["why"],y["why"]])
    return result


def _masks(view,geometry,assessment,rails):
    pads = {(n,k,l):g for n,rows in view.pads.items() for k,g,layers in rows for l in layers}
    masks = defaultdict(list)
    for row in assessment["warnings"]:
        a,b = row["pads"]
        heavy = a if a["exits_mm"][0]>b["exits_mm"][0] else b
        n,l = heavy["net"],heavy["layer"]
        token = row["ref"]+"."+heavy["number"]
        if n not in rails or (n,token,l) not in pads:
            continue
        # Clear the measured contours. Preserve a printable access margin
        # around every proposed annulus. Do not alter the other face.
        gap = max(view.board.rules.track_min,
                  row["offsets_mm"][-1]+view.board.rules.max_error)
        mask = D._halo(pads[n,token,l],gap)
        if any(v["net"]==n and sh.Point(v["at"]).distance(mask)<=v["size"]/2+D._ZONE_WEB/2
               for v in geometry["vias"]):
            continue
        masks[n,l].append((row["ref"],mask))
    return masks


def _fed(view,key,region):
    """Keep a positive-area link to the existing route after a setback."""
    n,layer = key
    return any(net==n and id(g) not in view._proposed and g.intersects(region)
               and g.intersection(region).area>0 for net,g,_ in view._shapes[layer])


def _unfed(view,key):
    n,layer = key
    proposed = [g for net,g,_ in view._shapes[layer] if net==n and id(g) in view._proposed]
    return [g for g in D._areas(sh.union_all(proposed)) if not _fed(view,key,g)]


def _detached(view,after,masks,used):
    """Clipping and printable-width opening can split a single requested ring.

    Undo the closest setback if an island loses all route contacts, then
    check once more. Existing slivers still need the real zone refill.
    """
    bad = set()
    for key,rows in masks.items():
        targets = {ref for ref,_ in rows if ref in used}
        if targets and (islands:=_unfed(after,key)):
            existing = sh.union_all(_unfed(view,key))
            for g in islands:
                if not existing.covers(g):
                    _,ref = min((g.distance(mask),ref) for ref,mask in rows if ref in targets)
                    bad.add(ref)
    return bad


def _trim(view,request,masks,active):
    trial = deepcopy(request)
    geometry = trial["geometry"]
    used = set()
    pours = []
    for pour in geometry["pours"]:
        key = pour["net"],pour["layer"]
        body = sh.Polygon(pour["ring"])
        clips = [(ref,m) for ref,m in masks.get(key,()) if ref in active and m.intersects(body)]
        if clips:
            cut = body.difference(sh.union_all([m for _,m in clips]))
            # Never delete a region or split a bridge in two. The writer
            # may need several positive rings around an interior aperture.
            if cut.geom_type=="Polygon" and not cut.is_empty and _fed(view,key,cut):
                parts,kept = D._zone_parts(cut)
                # Identical cached regions can be different Python objects.
                if parts and kept==cut:
                    used.update(ref for ref,_ in clips)
                    pours.extend(dict(pour,ring=[list(x) for x in g.exterior.coords[:-1]]) for g in parts)
                    continue
        pours.append(pour)
    geometry["pours"] = pours
    return trial,used


def relief(snapshot,view,item,report,assessment,editable,rails):
    """Reprice a different assembly trade, without editing the first option."""
    from . import copper_overlay
    masks = _masks(view,item["request"]["geometry"],assessment,rails)
    old = {r["ref"]:r["entry_reflow"]["worst_abs_dt"] for r in assessment["warnings"]}
    request,used = _trim(view,item["request"],masks,old)
    if not used:
        return
    after,exposed = copper_overlay.build(snapshot,request,editable)
    forecast,rows = predict(after,report)
    if not rows:
        return
    # Remove cuts at lands whose attachments stayed unchanged or got
    # worse in the joint trial, then check the resulting set once more.
    better = {r["ref"] for r in rows["rows"] if r["ref"] in used and
              (not r["why"] or r["entry_reflow"]["worst_abs_dt"]<old[r["ref"]])}
    better -= _detached(view,after,masks,used)
    if not better:
        return
    if better!=used:
        request,used = _trim(view,item["request"],masks,better)
        if not used:
            return
        after,exposed = copper_overlay.build(snapshot,request,editable)
        if _detached(view,after,masks,used):
            return
        forecast,rows = predict(after,report)
        if not rows:
            return
    previous = item["estimated_reflow"]["after"]
    next_row = forecast["after"]
    if (any(r["ref"] not in old for r in rows["warnings"]) or
            next_row["worst_K"]>previous["worst_K"] or
            (next_row["worst_K"]==previous["worst_K"] and next_row["flags"]>=previous["flags"])):
        return
    return request,sorted(used),forecast,after,exposed
