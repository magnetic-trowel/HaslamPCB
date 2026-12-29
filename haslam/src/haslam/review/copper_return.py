# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in paired copper on ordinary outer faces.

The source and receiver must name a common conductor. Find an actual
filled sheet there, then try a second sheet on the opposite outer face.
The short and broad trials change both resistive and magnetic transfer.
Report them separately with the supplied loop orientation.
"""
from copy import deepcopy
import math

import shapely as sh

from . import (commutate, copper_hybrid, copper_layers, copper_overlay, copper_ports,
               copper_reflow, copper_taper, crowding, distribute, loops)
from .probe import _clearance
from .summary import digest

SOURCE = "contact-return"
_FACES = {"F.Cu","B.Cu"}
_ERRORS = (ArithmeticError, ValueError, sh.errors.GEOSException)


def validate(spec, named, compact):
    if (not isinstance(spec,dict) or spec.keys()-{"loops","compact_envelopes"}
            or not isinstance(named,dict)):
        raise ValueError("return_trials needs named loops and optional compact_envelopes")
    for key, allowed in (("loops",named), ("compact_envelopes",compact)):
        names = spec.get(key,[])
        if (not isinstance(names,list) or (key=="loops" and not names)
                or any(not isinstance(k,str) or not k or k not in allowed for k in names)
                or len(set(names))!=len(names)):
            raise ValueError("return_trials needs distinct, explicitly declared "+key)
    for name in spec["loops"]:
        row = named[name]
        if not isinstance(row,dict) or not row.get("drive") or not row.get("receiver"):
            raise ValueError("return_trials needs a drive and receiver on "+name)


def _parent(variants, editable):
    """Pair with a conventional automatic feed from the identical board."""
    def eligible(q):
        return (q["kind"] not in {"projected","compact-width"} and not q.get("designer_edit") and not q.get("branch")
                and not q.get("corridors_from_edit") and set(q.get("nets",()))<=editable
                and q.get("source") not in {"contact-taper","contact-layers","compact-width",SOURCE}
                and q.get("estimated_delta_W"))
    return min((q for q in variants if eligible(q)),
               key=lambda q:math.fsum(q["estimated_delta_W"].values()),default=None)


def _pairings(s, row, rails):
    """No net-name or symbol inference. Preserve the other outer face."""
    if row.get("error") or row.get("unverified_links") or "mutual_nH" not in row:
        raise ValueError("resolve drive, receiver and every intervening link")
    common = set(copper_ports._ports(row)) & rails
    if not common:
        raise ValueError("no common editable non-compact conductor")
    for net in sorted(common):
        filled = {q.layer for q in s.saved.layers if q.net==net and
                  q.status=="saved_unverified" and q.polygons and q.layer in _FACES}
        if len(filled)==1 and s.zones.get(net)=={"saved_unverified"}:
            yield net, next(iter(_FACES-filled))


def _route(row):
    spec = {role:[[d["net"],d["source"],d["sink"]] for d in row[role]["legs"]]
            for role in ("drive","receiver")}
    for key in ("contact_layers","external_links"):
        if row.get(key):
            spec[key] = row[key]
    return spec


def _corridor(s, route):
    """Terminal chords on both paths. One board thickness of lateral spread."""
    parts = []
    for net,a,b in route["drive"]+route["receiver"]:
        pads = [p for key,p,_ in s.pads[net] if key in (a,b)]
        if len(pads)!=2:
            raise ValueError("ambiguous or incomplete path on "+net)
        parts.append(sh.union_all(pads).convex_hull)
    height = s.board.stackup.thickness
    if not height or not math.isfinite(height) or height<=0:
        raise ValueError("missing stack height")
    return sh.union_all(parts).buffer(height,quad_segs=5)


def _replace(s, pours, n, layer, surface, relief, backing=None):
    """New zones are behind explicitly retained supply additions."""
    b = s.board
    margin = max(b.rules.max_error, 2*distribute._GRID)
    cuts = [k.outline.buffer(margin) for k in b.keepouts if k.copperpour and layer in k.layers]
    cuts.extend(p for _,p in relief.get(layer,()))
    # Only the verified common sheet can yield to a requested compact hull.
    for z in b.zones:
        if z.net not in {n,backing} and layer in z.layers:
            gap = max(z.clearance,_clearance(b,z.net),_clearance(b,n))
            cuts.append(distribute._halo(z.outline,gap+margin))
    if cuts:
        surface = surface.difference(sh.union_all(cuts))
    parts,_ = distribute._zone_parts(surface)
    if not parts:
        raise ValueError("no printable area on "+n+" "+layer)
    new = [dict(net=n,layer=layer,board_clearance=True,
                ring=[list(pt) for pt in face.exterior.coords[:-1]]) for face in parts]
    return new, [z for z in pours if z["net"]!=n or z["layer"]!=layer]


def _request(s, parent, net, layer, scope, envelope, compact, relief):
    req = deepcopy(parent["edit"]) if parent else {}
    geom = req.setdefault("geometry",{})
    retained = [p for p in geom.get("pours",[]) if p["net"] not in compact]
    # A local arm may be the only thing feeding an inherited through
    # contact. Keep its support even when the measured loop is short.
    backing = [sh.Polygon(q["ring"]) for q in retained if q["net"]==net and q["layer"]==layer]
    if backing and not all(scope.covers(p) for p in backing):
        scope = sh.union_all([scope,*backing])
    first,others = _replace(s,retained,net,layer,scope,relief)
    pours = first+others
    for n in sorted(envelope):
        for l in sorted(_FACES,reverse=True):
            if not s._strokes.get((n,l)):
                continue
            copper = [p for name,p,_ in s._shapes[l] if name==n]
            hull = sh.union_all(copper).convex_hull
            additional,existing = _replace(s,pours,n,l,hull,relief,net)
            pours = existing+additional
    geom["pours"] = pours
    return req


def _area(before, after, net, layer):
    def copper(s):
        return sh.union_all([g for n,g,_ in s._shapes[layer] if n==net])
    return copper(after).difference(copper(before)).area


def _displacement(s, view, exposed):
    """Report local plane loss even with an intact through-board graph."""
    changed = {}
    for n in sorted(exposed):
        for layer,parts in s.fills.get(n,{}).items():
            kept = view.fills[n].get(layer,())
            if not parts or {id(p) for p in parts}<={id(p) for p in kept}:
                continue
            old = sh.union_all(parts)
            visible = old.intersection(sh.union_all(kept))
            lost = old.difference(visible).area
            if lost:
                changed.setdefault(n,{})[layer] = dict(
                    removed_mm2=lost, original_regions=len(list(distribute._areas(old))),
                    retained_regions=len(list(distribute._areas(visible))))
    return changed


def _signals(before, view, pitch):
    after = loops._one(view,_route(before),pitch)
    if after.get("error") or after.get("unverified_links"):
        raise ValueError("unresolved signed transfer "+after.get("error","or closure"))
    data = dict(input_shared_ohm=before["shared_ohm"],trial_shared_ohm=after["shared_ohm"],
                input_mutual_nH=before["mutual_nH"],trial_mutual_nH=after["mutual_nH"],
                input_area_mm2=before["drive_area_mm2"],trial_area_mm2=after["drive_area_mm2"])
    for key,obs in (("input",before),("trial",after)):
        if obs.get("kernel_intervals"):
            data[key+"_kernel_intervals"] = obs["kernel_intervals"]
    return data


def _score(s, req, parent, ctx, name, net, layer, profile, envelopes):
    from .checks import offset

    report,editable,cases,switch,pitch,ports,anchors,studies,compact = ctx
    checks = report["checks"]
    view,exposed = copper_ports._clip_and_prune(s,req,editable)
    area = _area(s,view,net,layer)
    if not area>0:
        raise ValueError("no new shared copper after clipping")
    nets = sorted(copper_overlay.affected(view,req,exposed))
    if set(nets)&(compact-envelopes):
        raise ValueError("unauthorized compact copper")
    if not set(nets)<=editable:
        raise ValueError("would change a protected, locked or unpriced net")
    drills = view.board.vias[len(s.board.vias):]
    if len(drills)!=len(req.get("geometry",{}).get("vias",[])):
        raise ValueError("missing provisional through contacts")
    joined = copper_layers._support(view,nets,drills,require_inner=False)
    trial = dict(kind=SOURCE,source=SOURCE,request=req,nets=nets,exposed_planes=sorted(exposed),
                 model="Provisional clipped copper. Recheck both signed transfers after refill, "
                       "including field redistribution, thermal relief and assembly. "
                       "The broad and local proposals use the same drive and receiver.")
    if joined:
        trial["transition_array"] = {n:sum(v.values()) for n,v in joined.items()}
    if parent:
        trial["parent_edit_sha256"] = digest(parent["edit"])
    copper_hybrid._price(s,view,trial,report,cases,switch,pitch)
    rows = {n:view.solve(n,cases[n][0][0],pitch=pitch) if n in nets else r
            for n,r in report["results"].items()}
    retained = copper_taper._anchors(rows,ports)
    if any(digest(retained.get(k))!=digest(v) for k,v in anchors.items()):
        raise ValueError("changed ideal unloaded sense branch")
    added = {n:math.fsum(_area(s,view,n,l) for l in s.z) for n in sorted(envelopes)}
    if added:
        trial.setdefault("estimated_compact_added_mm2",{}).update(added)
    forecast = trial["return_forecast"] = dict(
        profile=profile,loop=name,common_net=net,layer=layer,pitch_mm=pitch,added_mm2=area,
        **_signals(checks["loops"][name], view, pitch),
        through_contacts=joined,plane_displacement=_displacement(s,view,exposed),
        j_eff_A_mm2=crowding._rms([crowding._sample(r) for r in rows.values()]),
        compact_envelopes=added,
        scope="One pitch. Closed unit current paths with straight contact links. "
              "Shared resistance and low-frequency mutual inductance are signed, separate quantities. "
              "Recheck plane continuity and high-frequency cost after native refill.")
    for other in checks["return_trials"]["permissions"]["request"]["loops"]:
        if other==name:
            continue
        row = checks["loops"][other]
        try:
            if row.get("error") or row.get("unverified_links"):
                raise ValueError("unresolved loop or external links")
            data = _signals(row,view,pitch)
        except _ERRORS as exc:
            data = dict(error=str(exc))
        forecast.setdefault("other_loops",{})[other] = data
    taps = checks.get("sense",{})
    if taps:
        forecast["input_sense_V"] = {k:q["sense_V"] for k,q in taps.items()}
        forecast["trial_sense_V"] = {k:offset(rows[q["net"]],q) for k,q in taps.items()}
    if studies:
        forecast["contact_studies"] = copper_taper._responses(view,checks,studies,rows,nets,pitch)
    trial["estimated_reflow"],_ = copper_reflow.predict(view,report)
    return trial


def _reciprocal(s, parent, row, loads, editable, compact, pitch):
    """Trim only proposed pours, using the signed DC transfer derivative.

    For source and receiver solutions a and b, weakening conductance by
    a positive element K changes transfer by aᵀ K b to first order.
    Preserve the inherited via lands and verify the new paths after
    clipping. This direction can increase magnetic transfer.
    """
    request = deepcopy(parent["request"])
    geom = request["geometry"]
    view,_ = copper_overlay.build(s,request,editable)
    voltage = parent["return_forecast"]["trial_shared_ohm"]
    cuts = {}
    for n,leg in copper_ports._ports(row).items():
        if n not in editable or n in compact:
            continue
        via = [sh.Point(v["at"]).buffer(v["size"]/2+distribute._ZONE_WEB)
               for v in geom.get("vias",()) if v["net"]==n]
        for key,mask in copper_ports._adverse(view,n,leg,loads,pitch,voltage):
            if via:
                mask = mask.difference(sh.union_all(via))
            if not mask.is_empty:
                cuts[key] = mask
    if cuts:
        copper_ports._subtract(geom,cuts)
        if geom["pours"] and geom!=parent["request"]["geometry"]:
            return request


def propose(s,report,loads,policy,pitch,*,variants,skipped,drive_rows=None):
    checks = report["checks"]
    spec = checks.get("return_trials",{}).get("permissions",{}).get("request")
    if not isinstance(spec,dict) or digest(spec)!=policy.get("return_trials_sha256"):
        raise ValueError("missing or altered return trial permission")
    compact = set(policy["compact_nets"])
    named = checks.get("loops",{})
    validate(spec,named,compact if policy.get("compact_declared") else set())
    envelope = set(spec.get("compact_envelopes",[]))
    editable = set(policy["editable_nets"])-set(policy["preserve_nets"])
    if not envelope<=editable:
        raise ValueError("cannot change a protected or unmodeled compact net")
    if (not s.board.outline or not _FACES<=s.z.keys() or s.saved.teardrops or s.board.rules.dru_rejected
            or any(not _clearance(s.board,n)>0 for n in editable)):
        raise ValueError("need a board outline, known clearances and two ordinary outer faces")
    edge = sh.union_all(s.board.outline).buffer(-s.board.rules.edge_clearance-s.board.rules.max_error)
    relief = commutate._relief_regions(s)
    parent = _parent(variants,editable)
    cases,switch = copper_hybrid._drives(s,report,loads,sorted(editable),pitch,drive_rows)
    ports, _ = copper_taper._probes({"checks":{"sense":checks.get("sense",{})}},loads)
    anchors = copper_taper._anchors(report["results"],ports)
    studies = copper_taper._boundaries(s,report)[0] if checks.get("sense") else {}
    context = report,editable,cases,switch,pitch,ports,anchors,studies,compact
    seen = set()
    for name in spec["loops"]:
        row = named[name]
        try:
            pairs = list(_pairings(s,row,editable-compact))
            if not pairs:
                raise ValueError("need a shared outer sheet and a free opposite face")
            clipped = _corridor(s,_route(row)).intersection(edge)
        except _ERRORS as exc:
            skipped[SOURCE+"/"+name] = str(exc)
            continue
        for net,layer in pairs:
            options = [("mirror",edge,envelope), ("local",clipped,envelope)]
            if envelope:
                options.append(("ordinary",edge,set()))
            choices = []
            for profile,shape,allow in options:
                try:
                    request = _request(s,parent,net,layer,shape,allow,compact,relief)
                    key = digest(request)
                    if key in seen:
                        continue
                    seen.add(key)
                    item = _score(s,request,parent,context,name,net,layer,profile,allow)
                    choices.append(item)
                    yield item
                except _ERRORS as exc:
                    skipped["/".join((SOURCE,name,net,profile))] = str(exc)
            if not choices:
                continue
            best = min(choices,key=lambda q:abs(q["return_forecast"]["trial_shared_ohm"]))
            if not best["return_forecast"]["trial_shared_ohm"]:
                continue
            try:
                req = _reciprocal(s,best,row,loads,editable,compact,pitch)
                if not req or digest(req) in seen:
                    continue
                seen.add(digest(req))
                allow = set(best["return_forecast"]["compact_envelopes"])
                yield _score(s,req,dict(edit=best["request"]),context,name,net,layer,"reciprocal",allow)
            except _ERRORS as exc:
                skipped["/".join((SOURCE,name,net,"reciprocal"))] = str(exc)
